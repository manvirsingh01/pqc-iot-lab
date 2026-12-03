#include <stdio.h>
#include <inttypes.h>
#include "esp_timer.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_app_desc.h"
#include "bootloader_random.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mbedtls/ecdsa.h"

static int random_bytes(void *ctx, unsigned char *out, size_t size) {
    esp_fill_random(out, size);
    return 0;
}

void app_main(void) {
    bootloader_random_enable();
    uint32_t run = esp_random();
    printf("{\"event\":\"boot\",\"run_id\":\"%08" PRIx32 "\",\"target\":\"esp32\",\"profile\":\"classical\",\"idf_version\":\"%s\",\"repetitions\":100}\n", run, esp_app_get_description()->idf_ver);
    char sha[65];
    const esp_app_desc_t *app = esp_app_get_description();
    for (int i = 0; i < 32; ++i) snprintf(sha + 2*i, 3, "%02x", app->app_elf_sha256[i]);
    printf("{\"event\":\"build\",\"elf_sha256\":\"%s\",\"warmup\":10,\"repetitions\":100}\n", sha);
    printf("{\"event\":\"classical_config\",\"cpu_mhz\":%d,\"hardware_mpi_enabled\":%s,\"hardware_sha_enabled\":%s}\n",
           CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
#ifdef CONFIG_MBEDTLS_HARDWARE_MPI
           "true",
#else
           "false",
#endif
#ifdef CONFIG_MBEDTLS_HARDWARE_SHA
           "true");
#else
           "false");
#endif
    mbedtls_ecdsa_context key;
    mbedtls_ecdsa_init(&key);
    unsigned char digest[32] = {0}, signature[MBEDTLS_ECDSA_MAX_LEN];
    size_t size = 0;
    const char *names[] = {"keygen", "sign", "verify"};
    for (int i = -10; i < 100; ++i) {
        for (int op = 0; op < 3; ++op) {
            int64_t start = esp_timer_get_time();
            int rc;
            if (op == 0)
                rc = mbedtls_ecdsa_genkey(&key, MBEDTLS_ECP_DP_SECP256R1, random_bytes, NULL);
            else if (op == 1)
                rc = mbedtls_ecdsa_write_signature(&key, MBEDTLS_MD_SHA256, digest, sizeof digest, signature, sizeof signature, &size, random_bytes, NULL);
            else
                rc = mbedtls_ecdsa_read_signature(&key, digest, sizeof digest, signature, size);
            int64_t elapsed = esp_timer_get_time() - start;
            if (i >= 0 || rc)
                printf("{\"run_id\":\"%08" PRIx32 "\",\"measurement_source\":\"hardware\",\"stage\":\"A\",\"algorithm\":\"ECDSA\",\"parameter_set\":\"P-256\",\"operation\":\"%s\",\"iteration\":%d,\"elapsed_us\":%" PRId64 ",\"heap_min_free_bytes\":%u,\"error_code\":%d,\"status\":\"%s\"}\n", run, names[op], i, elapsed, (unsigned)esp_get_minimum_free_heap_size(), rc, rc ? "FAIL" : "PASS");
            if (rc) goto done;
            vTaskDelay(1);
        }
    }
    puts("{\"event\":\"classical_complete\",\"status\":\"PASS\"}");
done:
    mbedtls_ecdsa_free(&key);
    bootloader_random_disable();
}
