#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_timer.h"
#include "esp_cpu.h"
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "esp_random.h"
#include "esp_app_desc.h"
#include "bootloader_random.h"
#include "crypto_adapter.h"
#include "fixture.h"
#include "network.h"
#include "protocol.h"
#include "firmware_verify.h"
#ifdef CONFIG_PQC_NETWORK
#include "gateway_key.h"
#endif
#ifndef CONFIG_PQC_SIMULATION
#define CONFIG_PQC_SIMULATION 0
#endif

typedef struct { int iteration, rc; int64_t elapsed; const char *op; size_t heap, stack; unsigned misses; } result_t;
static QueueHandle_t results;
static portMUX_TYPE sensor_lock = portMUX_INITIALIZER_UNLOCKED;
static unsigned sensor_misses;
static char run_id[33];
static uint8_t pk[PQC_KEM_PK], sk[PQC_KEM_SK], ct[PQC_KEM_CT], ss[PQC_SS], recovered[PQC_SS];
#ifdef CONFIG_PQC_FULL_ROLE
static uint8_t signing_pk[PQC_DSA_PK], signing_sk[PQC_DSA_SK], signing_sig[PQC_DSA_SIG];
#endif
static uint8_t bad_sig[PQC_DSA_SIG];
typedef struct { size_t offset; int tamper; } image_reader;
static int read_image(void *ctx,uint8_t *out,size_t capacity) {
    image_reader *r=ctx;
    size_t n=sizeof(fixture_image)-r->offset;
    if(n>capacity) n=capacity;
    memcpy(out,fixture_image+r->offset,n);
    if(r->tamper && r->offset==0 && n) out[0]^=1;
    r->offset+=n; return (int)n;
}

static void sensor_task(void *arg) {
    (void)arg;
    TickType_t wake = xTaskGetTickCount();
    int64_t previous = esp_timer_get_time();
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(1000));
        int64_t now = esp_timer_get_time();
        portENTER_CRITICAL(&sensor_lock);
        if (now-previous > 1100000) sensor_misses += (unsigned)((now-previous)/1000000);
        portEXIT_CRITICAL(&sensor_lock);
        previous = now;
    }
}

static void output_task(void *arg) {
    (void)arg;
    result_t r;
    for (;;) if (xQueueReceive(results, &r, portMAX_DELAY)) {
        printf("{\"run_id\":\"%s\",\"boot_id\":\"%s\",\"measurement_source\":\"%s\","
               "\"algorithm\":\"%s\",\"parameter_set\":\"%s\",\"operation\":\"%s\","
               "\"iteration\":%d,\"status\":\"%s\",\"error_code\":%d,\"elapsed_us\":%" PRId64 ","
               "\"cycles\":null,\"heap_min_free_bytes\":%u,\"stack_observed_bytes\":%u,"
               "\"energy_uj\":null,\"energy_source\":null,\"tx_bytes\":null,\"rx_bytes\":null,"
               "\"sensor_deadline_misses\":%u,\"reset_reason\":%d}\n",
               run_id, run_id, CONFIG_PQC_SIMULATION ? "simulation" : "hardware",
               (strstr(r.op,"verify") || strstr(r.op,"dsa_")) ? "ML-DSA" : "ML-KEM",
               (strstr(r.op,"verify") || strstr(r.op,"dsa_")) ? "44" : "512", r.op, r.iteration,
               r.rc ? "FAIL_CORRECTNESS" : "PASS", r.rc, r.elapsed,
               (unsigned)r.heap, (unsigned)r.stack, r.misses, esp_reset_reason());
    }
}

static int operation(int index) {
    switch(index) {
    case 0: return pqc_kem_keypair(pk, sk);
    case 1: return pqc_kem_enc(ct, ss, pk);
    case 2: return pqc_kem_dec(recovered, ct, sk);
    case 3: return pqc_verify(fixture_sig, fixture_msg, sizeof(fixture_msg), fixture_pk);
#ifdef CONFIG_PQC_FULL_ROLE
    case 5: return pqc_dsa_keypair(signing_pk,signing_sk);
    case 6: return pqc_sign(signing_sig,fixture_msg,sizeof(fixture_msg),signing_sk);
#endif
    default: return pqc_verify(bad_sig, fixture_msg, sizeof(fixture_msg), fixture_pk) != 0 ? 0 : -1;
    }
}

static void crypto_task(void *arg) {
    (void)arg;
    const char *names[] = {"keygen", "encapsulate", "decapsulate", "verify", "verify_tampered", "dsa_keygen", "dsa_sign"};
    int operation_count=5;
#ifdef CONFIG_PQC_FULL_ROLE
    operation_count=7;
#endif
    memcpy(bad_sig, fixture_sig, sizeof(bad_sig)); bad_sig[0] ^= 1;
    for (int i=-CONFIG_PQC_WARMUP; i<CONFIG_PQC_REPETITIONS; i++) {
        for (int op=0; op<operation_count; op++) {
#ifdef CONFIG_PQC_INSTRUMENTED
            ESP_ERROR_CHECK(heap_caps_monitor_local_minimum_free_size_start());
            uint32_t cycle_start=esp_cpu_get_cycle_count();
#endif
            int64_t start=esp_timer_get_time();
            int rc=operation(op);
            int64_t elapsed=esp_timer_get_time()-start;
#ifdef CONFIG_PQC_INSTRUMENTED
            uint32_t cycles=esp_cpu_get_cycle_count()-cycle_start;
            size_t local_min=heap_caps_get_minimum_free_size(MALLOC_CAP_8BIT);
            ESP_ERROR_CHECK(heap_caps_monitor_local_minimum_free_size_stop());
            /* Global heap low during the operation includes concurrent tasks. */
            if(i>=0) printf("{\"event\":\"instrumentation\",\"run_id\":\"%s\",\"iteration\":%d,\"operation\":\"%s\",\"counter_ticks\":%" PRIu32 ",\"counter_valid\":%s,\"operation_heap_min_free_bytes\":%u,\"largest_free_block_bytes\":%u}\n",
                run_id,i,names[op],cycles,elapsed<10000000?"true":"false",(unsigned)local_min,
                (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_8BIT));
#endif
#ifdef CONFIG_PQC_FULL_ROLE
            if(op==6 && !rc) rc=pqc_verify(signing_sig,fixture_msg,sizeof(fixture_msg),signing_pk);
#endif
            if (op==2 && !rc && memcmp(ss, recovered, PQC_SS)) rc=-1;
            portENTER_CRITICAL(&sensor_lock);
            unsigned misses=sensor_misses;
            portEXIT_CRITICAL(&sensor_lock);
            result_t r={i,rc,elapsed,names[op],esp_get_minimum_free_heap_size(),
                CONFIG_PQC_STACK_BYTES-uxTaskGetStackHighWaterMark(NULL), misses};
            if (i>=0 || rc) xQueueSend(results,&r,portMAX_DELAY);
            if (rc) {
                pqc_wipe(sk,sizeof(sk));
#ifdef CONFIG_PQC_FULL_ROLE
                pqc_wipe(signing_sk,sizeof(signing_sk));
#endif
                vTaskDelete(NULL);
            }
            vTaskDelay(1); /* Keep watchdogs and background scheduling active. */
        }
    }
    pqc_wipe(sk,sizeof(sk)); pqc_wipe(ss,sizeof(ss)); pqc_wipe(recovered,sizeof(recovered));
#ifdef CONFIG_PQC_FULL_ROLE
    pqc_wipe(signing_sk,sizeof(signing_sk));
#endif
    for(int tamper=0;tamper<2;tamper++) {
        image_reader reader={0,tamper};
        int verification=pqc_firmware_verify(fixture_manifest,sizeof(fixture_manifest),
            fixture_manifest_sig,sizeof(fixture_manifest_sig),fixture_pk,"esp32",1,read_image,&reader);
        printf("{\"event\":\"firmware_validation\",\"tampered\":%s,\"accepted\":%s,\"status\":\"%s\"}\n",
            tamper ? "true" : "false",verification ? "false" : "true",
            ((!tamper && !verification) || (tamper && verification)) ? "PASS" : "FAIL_CORRECTNESS");
    }
#ifdef CONFIG_PQC_NETWORK
    int rc=network_start();
    if(!rc) rc=pqc_sensor_exchange(CONFIG_PQC_GATEWAY_HOST,CONFIG_PQC_GATEWAY_PORT,gateway_public_key);
    printf("{\"event\":\"gateway_session\",\"status\":\"%s\",\"error_code\":%d}\n",rc ? "FAIL_RELIABILITY" : "PASS",rc);
#endif
    vTaskDelete(NULL);
}

void app_main(void) {
    bootloader_random_enable();
    uint8_t id[16]; esp_fill_random(id,sizeof(id));
    for (int i=0;i<16;i++) snprintf(run_id+2*i,3,"%02x",id[i]);
    printf("{\"event\":\"boot\",\"run_id\":\"%s\",\"target\":\"%s\",\"stack_capacity_bytes\":%d,"
           "\"heap_semantics\":\"lifetime minimum, not operation-local peak\"}\n",
           run_id, CONFIG_IDF_TARGET, CONFIG_PQC_STACK_BYTES);
    const esp_app_desc_t *app=esp_app_get_description();
    char sha[65];
    for(int i=0;i<32;i++) snprintf(sha+2*i,3,"%02x",app->app_elf_sha256[i]);
    printf("{\"event\":\"build\",\"run_id\":\"%s\",\"elf_sha256\":\"%s\",\"idf_version\":\"%s\","
           "\"cpu_mhz\":%d,\"repetitions\":%d,\"warmup\":%d,\"rng\":\"ESP RNG\"}\n",
           run_id,sha,app->idf_ver,CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,CONFIG_PQC_REPETITIONS,CONFIG_PQC_WARMUP);
    results=xQueueCreate(16,sizeof(result_t));
    if (!results) { puts("{\"status\":\"FAIL_MEMORY\",\"event\":\"queue allocation\"}"); return; }
    if (xTaskCreate(output_task,"output",4096,NULL,1,NULL)!=pdPASS ||
        xTaskCreate(sensor_task,"sensor",2048,NULL,3,NULL)!=pdPASS ||
        xTaskCreatePinnedToCore(crypto_task,"crypto",CONFIG_PQC_STACK_BYTES,NULL,2,NULL,0)!=pdPASS) {
        puts("{\"status\":\"FAIL_MEMORY\",\"event\":\"task allocation\"}");
    }
}
