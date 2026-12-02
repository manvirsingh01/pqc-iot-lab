#include "crypto_adapter.h"
#include "mlkem_native.h"
#include "mldsa_native.h"
/* Fixed, distinct application context. This is pure ML-DSA, not HashML-DSA. */
static const uint8_t context[] = "pqc-iot-v1";
int pqc_kem_keypair(uint8_t *pk, uint8_t *sk) { return PQCP_MLKEM_NATIVE_MLKEM512_keypair(pk, sk); }
int pqc_kem_enc(uint8_t *ct, uint8_t *ss, const uint8_t *pk) { return PQCP_MLKEM_NATIVE_MLKEM512_enc(ct, ss, pk); }
int pqc_kem_dec(uint8_t *ss, const uint8_t *ct, const uint8_t *sk) { return PQCP_MLKEM_NATIVE_MLKEM512_dec(ss, ct, sk); }
int pqc_dsa_keypair(uint8_t *pk, uint8_t *sk) { return PQCP_MLDSA_NATIVE_MLDSA44_keypair(pk, sk); }
int pqc_sign(uint8_t *sig, const uint8_t *msg, size_t len, const uint8_t *sk) {
    return PQCP_MLDSA_NATIVE_MLDSA44_signature(sig, msg, len, context, sizeof(context)-1, sk);
}
int pqc_verify(const uint8_t *sig, const uint8_t *msg, size_t len, const uint8_t *pk) {
    return PQCP_MLDSA_NATIVE_MLDSA44_verify(sig, msg, len, context, sizeof(context)-1, pk);
}
void pqc_wipe(void *ptr, size_t len) { volatile uint8_t *p = ptr; while (len--) *p++ = 0; }
