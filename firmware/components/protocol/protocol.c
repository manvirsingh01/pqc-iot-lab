#include "protocol.h"
#include "crypto_adapter.h"
#include "esp_random.h"
#include "mbedtls/sha256.h"
#include "mbedtls/md.h"
#include "mbedtls/hkdf.h"
#include "mbedtls/gcm.h"
#include "lwip/sockets.h"
#include "lwip/netdb.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define LIMIT 4096
static const uint8_t domain[]="PQC-IOT-v1\0device\0gateway\0";
static int transfer(int fd, void *data, size_t n, int writing) {
    uint8_t *p=data;
    while(n) {
        int rc=writing ? send(fd,p,n,0) : recv(fd,p,n,0);
        if(rc<=0) return -1;
        p+=rc; n-=(size_t)rc;
    }
    return 0;
}
static int send_frame(int fd,uint8_t kind,const uint8_t sid[16],const uint8_t *payload,size_t n) {
    if(n>LIMIT) return -1;
    uint8_t h[22]={1,kind}; memcpy(h+2,sid,16);
    h[18]=(n>>24)&255; h[19]=(n>>16)&255; h[20]=(n>>8)&255; h[21]=n&255;
    return transfer(fd,h,sizeof(h),1) || transfer(fd,(void *)payload,n,1) ? -1 : 0;
}
static int recv_frame(int fd,uint8_t kind,uint8_t sid[16],uint8_t *payload,size_t expected) {
    uint8_t h[22]; if(transfer(fd,h,sizeof(h),0)) return -1;
    uint32_t n=((uint32_t)h[18]<<24)|((uint32_t)h[19]<<16)|((uint32_t)h[20]<<8)|h[21];
    if(h[0]!=1 || h[1]!=kind || n!=expected || n>LIMIT) return -1;
    memcpy(sid,h+2,16); return transfer(fd,payload,n,0);
}
static int equal(const uint8_t *a,const uint8_t *b,size_t n) {
    unsigned diff=0; for(size_t i=0;i<n;i++) diff|=a[i]^b[i]; return diff==0;
}
static int proof(const uint8_t key[32],const uint8_t digest[32],const char *role,uint8_t out[32]) {
    uint8_t msg[80]; const char *label="pqc-iot-v1/confirm/";
    size_t n=strlen(label), r=strlen(role);
    memcpy(msg,label,n); memcpy(msg+n,role,r); memcpy(msg+n+r,digest,32);
    return mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),key,32,msg,n+r+32,out);
}
typedef struct {
    uint8_t pk[PQC_KEM_PK],sk[PQC_KEM_SK],ss[32],hello[834],reply[3222];
    uint8_t transcript[sizeof(domain)-1+834+802],keys[3][32];
} workspace;

static int exchange(const char *host,int port,const uint8_t *trusted_pk,int interrupt_after_hello) {
    int rc=-1,fd=-1; workspace *w=calloc(1,sizeof(*w));
    struct addrinfo hints={0},*addr=NULL; char service[8];
    uint8_t sid[16]={0},other[16],digest[32],mac[32],received[32];
    if(!w) return -2;
    hints.ai_family=AF_INET; hints.ai_socktype=SOCK_STREAM;
    snprintf(service,sizeof(service),"%d",port);
    if(getaddrinfo(host,service,&hints,&addr)) goto done;
    fd=socket(addr->ai_family,addr->ai_socktype,0); if(fd<0) goto done;
    struct timeval timeout={10,0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    if(connect(fd,addr->ai_addr,addr->ai_addrlen)) goto done;
    if(pqc_kem_keypair(w->pk,w->sk)) goto done;
    w->hello[1]=1; esp_fill_random(w->hello+2,32); memcpy(w->hello+34,w->pk,PQC_KEM_PK);
    if(send_frame(fd,1,sid,w->hello,sizeof(w->hello))) goto done;
    if(interrupt_after_hello) { rc=0; goto done; }
    if(recv_frame(fd,2,sid,w->reply,sizeof(w->reply)) || w->reply[0]!=0 || w->reply[1]!=1) goto done;
    size_t d=sizeof(domain)-1;
    memcpy(w->transcript,domain,d); memcpy(w->transcript+d,w->hello,834);
    memcpy(w->transcript+d+834,w->reply,802);
    if(pqc_verify(w->reply+802,w->transcript,sizeof(w->transcript),trusted_pk)) goto done;
    if(pqc_kem_dec(w->ss,w->reply+34,w->sk)) goto done;
    if(mbedtls_sha256(w->transcript,sizeof(w->transcript),digest,0) || !equal(sid,digest,16)) goto done;
    const char *labels[]={"pqc-iot-v1/device-to-gateway","pqc-iot-v1/gateway-to-device","pqc-iot-v1/confirmation"};
    for(int i=0;i<3;i++) if(mbedtls_hkdf(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
        digest,32,w->ss,32,(const uint8_t *)labels[i],strlen(labels[i]),w->keys[i],32)) goto done;
    if(proof(w->keys[2],digest,"device",mac) || send_frame(fd,3,sid,mac,32)) goto done;
    if(recv_frame(fd,4,other,received,32) || !equal(sid,other,16)) goto done;
    if(proof(w->keys[2],digest,"gateway",mac) || !equal(mac,received,32)) goto done;
    /* One record per direction per fresh session; sequence is exactly zero.
     * This deliberately avoids persistence of nonces across reconnect/reboot. */
    const uint8_t sample[]="{\"temperature_c\":23,\"source\":\"synthetic\"}";
    uint8_t record[8+sizeof(sample)-1+16]={0},nonce[12]={0},aad[26]={0};
    memcpy(aad,sid,16); aad[16]=0; aad[17]=5;
    mbedtls_gcm_context gcm; mbedtls_gcm_init(&gcm);
    int grc=mbedtls_gcm_setkey(&gcm,MBEDTLS_CIPHER_ID_AES,w->keys[0],256);
    if(!grc) grc=mbedtls_gcm_crypt_and_tag(&gcm,MBEDTLS_GCM_ENCRYPT,sizeof(sample)-1,
        nonce,12,aad,26,sample,record+8,16,record+8+sizeof(sample)-1);
    mbedtls_gcm_free(&gcm); if(grc || send_frame(fd,5,sid,record,sizeof(record))) goto done;
    uint8_t ack[27],plain[3];
    if(recv_frame(fd,5,other,ack,sizeof(ack)) || !equal(sid,other,16) || !equal(ack,nonce,8)) goto done;
    aad[16]=1; mbedtls_gcm_init(&gcm);
    grc=mbedtls_gcm_setkey(&gcm,MBEDTLS_CIPHER_ID_AES,w->keys[1],256);
    if(!grc) grc=mbedtls_gcm_auth_decrypt(&gcm,3,nonce,12,aad,26,ack+11,16,ack+8,plain);
    mbedtls_gcm_free(&gcm);
    if(grc || memcmp(plain,"ack",3)) goto done;
    rc=0;
done:
    if(fd>=0) close(fd);
    if(addr) freeaddrinfo(addr);
    pqc_wipe(w,sizeof(*w)); free(w);
    return rc;
}


int pqc_sensor_exchange(const char *host,int port,const uint8_t *trusted_pk) {
    return exchange(host,port,trusted_pk,0);
}

int pqc_interrupt_session(const char *host,int port,const uint8_t *trusted_pk) {
    return exchange(host,port,trusted_pk,1);
}
