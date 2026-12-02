#ifndef PQC_ADAPTER_H
#define PQC_ADAPTER_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
#define PQC_KEM_PK 800
#define PQC_KEM_SK 1632
#define PQC_KEM_CT 768
#define PQC_SS 32
#define PQC_DSA_PK 1312
#define PQC_DSA_SK 2560
#define PQC_DSA_SIG 2420
int pqc_kem_keypair(uint8_t *pk, uint8_t *sk);
int pqc_kem_enc(uint8_t *ct, uint8_t *ss, const uint8_t *pk);
int pqc_kem_dec(uint8_t *ss, const uint8_t *ct, const uint8_t *sk);
int pqc_dsa_keypair(uint8_t *pk, uint8_t *sk);
int pqc_sign(uint8_t *sig, const uint8_t *msg, size_t len, const uint8_t *sk);
int pqc_verify(const uint8_t *sig, const uint8_t *msg, size_t len, const uint8_t *pk);
void pqc_wipe(void *ptr, size_t len);
#ifdef __cplusplus
}
#endif
#endif
