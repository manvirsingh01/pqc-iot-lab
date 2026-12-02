#include "firmware_verify.h"
#include "crypto_adapter.h"
#include "mbedtls/sha256.h"
#include <string.h>

static uint64_t be64(const uint8_t *p) {
    uint64_t value=0; for(int i=0;i<8;i++) value=(value<<8)|p[i]; return value;
}
int pqc_firmware_verify(const uint8_t *m, size_t len,
    const uint8_t *sig, size_t sig_len, const uint8_t *pk,
    const char *target, uint64_t current, pqc_image_read read, void *ctx) {
    if (len!=116 || sig_len!=PQC_DSA_SIG || strlen(target)>31 || !strlen(target)) return -1;
    uint8_t board[32]={0}, digest[32], buffer[1024];
    memcpy(board,target,strlen(target));
    if(memcmp(m,"PQF1",4) || memcmp(m+4,board,32) || be64(m+36)<=current) return -2;
    if(mbedtls_sha256(pk,PQC_DSA_PK,digest,0) || memcmp(digest,m+84,32)) return -3;
    if(pqc_verify(sig,m,len,pk)) return -4;
    uint64_t size=be64(m+44), total=0;
    mbedtls_sha256_context hash; mbedtls_sha256_init(&hash);
    int rc=mbedtls_sha256_starts(&hash,0);
    while(!rc) {
        int n=read(ctx,buffer,sizeof(buffer));
        if(n<0 || n>(int)sizeof(buffer)) { rc=-5; break; }
        if(!n) break;
        if((uint64_t)n>size-total) { rc=-6; break; }
        total+=(unsigned)n;
        rc=mbedtls_sha256_update(&hash,buffer,(size_t)n);
    }
    if(!rc) rc=mbedtls_sha256_finish(&hash,digest);
    mbedtls_sha256_free(&hash);
    if(rc || total!=size || memcmp(digest,m+52,32)) return -7;
    return 0;
}
