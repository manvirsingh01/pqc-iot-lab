#pragma once
#include <stddef.h>
#include <stdint.h>
/* Callback returns bytes read, 0 at EOF, or -1 on error. */
typedef int (*pqc_image_read)(void *ctx, uint8_t *out, size_t capacity);
int pqc_firmware_verify(const uint8_t *manifest, size_t manifest_len,
    const uint8_t *sig, size_t sig_len, const uint8_t *trusted_pk,
    const char *target, uint64_t current_version, pqc_image_read read, void *ctx);
