#pragma once
#include <stdint.h>
/* Connect, authenticate gateway, confirm keys, send one protected sensor record.
 * Public key is provisioned offline. Returns 0 only after authenticated ACK. */
int pqc_interrupt_session(const char *host, int port, const uint8_t *trusted_pk);
int pqc_sensor_exchange(const char *host, int port, const uint8_t *trusted_pk);
