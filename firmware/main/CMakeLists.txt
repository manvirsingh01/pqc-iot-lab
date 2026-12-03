idf_component_register(SRCS "main.c" "network.c" INCLUDE_DIRS "."
    REQUIRES esp_driver_gpio crypto_adapter firmware_verify protocol esp_timer esp_system esp_hw_support bootloader_support esp_wifi esp_event esp_netif nvs_flash esp_app_format)
