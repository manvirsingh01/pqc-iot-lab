#include <zephyr/kernel.h>
#include <zephyr/random/random.h>
#include <stdint.h>
#include <stddef.h>
#include "platform.h"
int randombytes(uint8_t *out,size_t len){return sys_csrand_get(out,len);}
unsigned long long pqc_time_us(void){return k_ticks_to_us_floor64(k_uptime_ticks());}
const char *pqc_environment(void){return PQC_ENVIRONMENT;}
int main(void){return pqc_port_selftest();}
