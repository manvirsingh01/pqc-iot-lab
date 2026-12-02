#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "protocol.h"
#include "firmware_verify.h"
#include "fixture.h"
typedef struct {size_t offset; int tamper;} reader;
static int read_image(void *ctx,uint8_t *out,size_t max) {
    reader *r=ctx; size_t n=sizeof(fixture_image)-r->offset;
    if(n>max)n=max;
    memcpy(out,fixture_image+r->offset,n);
    if(r->offset==0 && n && r->tamper)out[0]^=1;
    r->offset+=n;return (int)n;
}
int main(int argc,char **argv) {
    if(argc==1) {
        for(int tamper=0;tamper<2;tamper++) {
            reader r={0,tamper};
            int rc=pqc_firmware_verify(fixture_manifest,sizeof(fixture_manifest),fixture_manifest_sig,
                sizeof(fixture_manifest_sig),fixture_pk,"esp32",1,read_image,&r);
            if((!tamper && rc) || (tamper && !rc))return 1;
        }
        reader r={0,0};
        if(!pqc_firmware_verify(fixture_manifest,sizeof(fixture_manifest),fixture_manifest_sig,
            sizeof(fixture_manifest_sig),fixture_pk,"esp32",2,read_image,&r))return 2;
        puts("C streaming verifier: valid, tampered and rollback checks passed");return 0;
    }
    if(argc!=4)return 3;
    FILE *f=fopen(argv[3],"rb");if(!f)return 4;
    uint8_t pk[1312]; size_t n=fread(pk,1,sizeof(pk),f);fclose(f);
    if(n!=sizeof(pk))return 5;
    return pqc_sensor_exchange(argv[1],atoi(argv[2]),pk) ? 6 : 0;
}
