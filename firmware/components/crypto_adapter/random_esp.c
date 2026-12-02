#include <stddef.h>
#include <stdint.h>
#include "esp_random.h"
/* The application enables the internal entropy source before crypto starts.
 * Disable it before using ADC or enabling Wi-Fi/Bluetooth; see README. */
int randombytes(uint8_t *out, size_t len) { esp_fill_random(out, len); return 0; }
