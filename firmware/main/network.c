#include "sdkconfig.h"
#include "network.h"
#ifdef CONFIG_PQC_NETWORK
#include <string.h>
#include <stdio.h>
#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "esp_event.h"
#include "esp_wifi.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "bootloader_random.h"
static EventGroupHandle_t events;
enum { GOT_IP = BIT0, DISCONNECTED = BIT1 };

static void event(void *arg, esp_event_base_t base, int32_t id, void *data) {
    (void)arg;
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        puts("{\"event\":\"network\",\"stage\":\"got_ip\"}");
        xEventGroupSetBits(events, GOT_IP);
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_CONNECTED) {
        puts("{\"event\":\"network\",\"stage\":\"associated\"}");
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *info = data;
        printf("{\"event\":\"network\",\"stage\":\"disconnected\",\"reason\":%u}\n", (unsigned)info->reason);
        xEventGroupClearBits(events, GOT_IP);
        xEventGroupSetBits(events, DISCONNECTED);
    }
}

int network_start(void) {
    bootloader_random_disable(); /* Wi-Fi supplies live entropy after start. */
    ESP_RETURN_ON_ERROR(nvs_flash_init(), "network", "NVS init");
    ESP_RETURN_ON_ERROR(esp_netif_init(), "network", "netif init");
    ESP_RETURN_ON_ERROR(esp_event_loop_create_default(), "network", "event loop");
    if (!esp_netif_create_default_wifi_sta()) return ESP_ERR_NO_MEM;
    events = xEventGroupCreate();
    if (!events) return ESP_ERR_NO_MEM;
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_RETURN_ON_ERROR(esp_wifi_init(&init), "network", "Wi-Fi init");
    ESP_RETURN_ON_ERROR(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, event, NULL), "network", "IP handler");
    ESP_RETURN_ON_ERROR(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event, NULL), "network", "Wi-Fi handler");
    wifi_config_t config={0};
    if(strlen(CONFIG_PQC_WIFI_SSID)>sizeof(config.sta.ssid) || strlen(CONFIG_PQC_WIFI_PASSWORD)>=sizeof(config.sta.password)) return -1;
    memcpy(config.sta.ssid,CONFIG_PQC_WIFI_SSID,strlen(CONFIG_PQC_WIFI_SSID));
    memcpy(config.sta.password,CONFIG_PQC_WIFI_PASSWORD,strlen(CONFIG_PQC_WIFI_PASSWORD));
    ESP_RETURN_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), "network", "station mode");
    ESP_RETURN_ON_ERROR(esp_wifi_set_config(WIFI_IF_STA, &config), "network", "station config");
    ESP_RETURN_ON_ERROR(esp_wifi_start(), "network", "Wi-Fi start");
    for (int attempt = 0; attempt < 3; ++attempt) {
        ESP_RETURN_ON_ERROR(esp_wifi_connect(), "network", "connect");
        EventBits_t bits = xEventGroupWaitBits(events, GOT_IP | DISCONNECTED, pdTRUE,
                                               pdFALSE, pdMS_TO_TICKS(30000));
        if (bits & GOT_IP) return ESP_OK;
        if (!(bits & DISCONNECTED)) return ESP_ERR_TIMEOUT;
        vTaskDelay(pdMS_TO_TICKS(500));
    }
    return ESP_ERR_WIFI_NOT_CONNECT;
}
#else
int network_start(void) { return -1; }
#endif
