#include <stdio.h>
#include <string.h>
#include "crypto_adapter.h"
#include "fixture.h"
#include "platform.h"
#ifndef PQC_BENCH_SIGNING
#define PQC_BENCH_SIGNING 0
#endif
static unsigned char pk[PQC_KEM_PK], sk[PQC_KEM_SK], ct[PQC_KEM_CT], a[32], b[32];
#if PQC_BENCH_SIGNING
static unsigned char dpk[PQC_DSA_PK], dsk[PQC_DSA_SK], sig[PQC_DSA_SIG];
#endif
static void record(const char *algorithm, const char *parameter, const char *operation,
                   unsigned long long start, int rc) {
    unsigned long long elapsed = pqc_time_us() - start;
    printf("{\"schema_version\":2,\"environment\":\"%s\",\"algorithm\":\"%s\","
           "\"parameter_set\":\"%s\",\"operation\":\"%s\",\"iteration\":0,"
           "\"elapsed_us\":%llu,\"cpu_cycles\":null,\"status\":\"%s\"}\n",
           pqc_environment(), algorithm, parameter, operation, elapsed,
           rc ? "FAIL_CORRECTNESS" : "PASS");
}
int pqc_port_selftest(void) {
    unsigned long long start = pqc_time_us();
    int rc = pqc_kem_keypair(pk, sk);
    record("ML-KEM", "512", "keygen", start, rc);
    if (rc) goto done;
    start = pqc_time_us();
    rc = pqc_kem_enc(ct, a, pk);
    record("ML-KEM", "512", "encapsulate", start, rc);
    if (rc) goto done;
    start = pqc_time_us();
    rc = pqc_kem_dec(b, ct, sk);
    record("ML-KEM", "512", "decapsulate", start, rc);
    if (!rc && memcmp(a, b, sizeof(a))) rc = -1;
    if (rc) goto done;
    start = pqc_time_us();
    rc = pqc_verify(fixture_sig, fixture_msg, sizeof(fixture_msg), fixture_pk);
    record("ML-DSA", "44", "verify", start, rc);
    if (rc) goto done;
    start = pqc_time_us();
    rc = pqc_verify(fixture_sig, (const unsigned char *)"changed", 7, fixture_pk) == 0 ? -1 : 0;
    record("ML-DSA", "44", "verify_tampered", start, rc);
    if (rc) goto done;
#if PQC_BENCH_SIGNING
    start = pqc_time_us();
    rc = pqc_dsa_keypair(dpk, dsk);
    record("ML-DSA", "44", "keygen", start, rc);
    if (rc) goto done;
    start = pqc_time_us();
    rc = pqc_sign(sig, fixture_msg, sizeof(fixture_msg), dsk);
    record("ML-DSA", "44", "sign", start, rc);
    if (!rc) rc = pqc_verify(sig, fixture_msg, sizeof(fixture_msg), dpk);
#endif
done:
    pqc_wipe(sk, sizeof(sk)); pqc_wipe(a, sizeof(a)); pqc_wipe(b, sizeof(b));
#if PQC_BENCH_SIGNING
    pqc_wipe(dsk, sizeof(dsk));
#endif
    printf("{\"event\":\"port_selftest_complete\",\"environment\":\"%s\",\"status\":\"%s\"}\n",
           pqc_environment(), rc ? "FAIL_CORRECTNESS" : "PASS");
    return rc;
}
