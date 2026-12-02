#include "sdkconfig.h"
#include "network.h"
#ifdef CONFIG_PQC_NETWORK
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "esp_event.h"
#include "esp_wifi.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "bootloader_random.h"
static EventGroupHandle_t events;
static void event(void *arg,esp_event_base_t base,int32_t id,void *data) {
    (void)arg; (void)data;
    if(base==IP_EVENT && id==IP_EVENT_STA_GOT_IP) xEventGroupSetBits(events,1);
    if(base==WIFI_EVENT && id==WIFI_EVENT_STA_DISCONNECTED) xEventGroupSetBits(events,2);
}
int network_start(void) {
    bootloader_random_disable(); /* Wi-Fi supplies live entropy after start. */
    if(nvs_flash_init()!=ESP_OK || esp_netif_init()!=ESP_OK || esp_event_loop_create_default()!=ESP_OK) return -1;
    if(!esp_netif_create_default_wifi_sta()) return -1;
    events=xEventGroupCreate(); if(!events) return -1;
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();
    if(esp_wifi_init(&init)!=ESP_OK) return -1;
    if(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,event,NULL)!=ESP_OK ||
       esp_event_handler_register(WIFI_EVENT,WIFI_EVENT_STA_DISCONNECTED,event,NULL)!=ESP_OK) return -1;
    wifi_config_t config={0};
    if(strlen(CONFIG_PQC_WIFI_SSID)>sizeof(config.sta.ssid) || strlen(CONFIG_PQC_WIFI_PASSWORD)>=sizeof(config.sta.password)) return -1;
    memcpy(config.sta.ssid,CONFIG_PQC_WIFI_SSID,strlen(CONFIG_PQC_WIFI_SSID));
    memcpy(config.sta.password,CONFIG_PQC_WIFI_PASSWORD,strlen(CONFIG_PQC_WIFI_PASSWORD));
    if(esp_wifi_set_mode(WIFI_MODE_STA)!=ESP_OK || esp_wifi_set_config(WIFI_IF_STA,&config)!=ESP_OK ||
       esp_wifi_start()!=ESP_OK || esp_wifi_connect()!=ESP_OK) return -1;
    EventBits_t bits=xEventGroupWaitBits(events,3,pdFALSE,pdFALSE,pdMS_TO_TICKS(30000));
    return (bits&1) ? 0 : -1;
}
#else
int network_start(void) { return -1; }
#endif
