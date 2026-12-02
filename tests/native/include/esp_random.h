#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
int randombytes(uint8_t *out, size_t len);
static inline void esp_fill_random(void *out,size_t len) {
    if(randombytes(out,len)) abort();
}
