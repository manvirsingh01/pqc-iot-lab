#include "pico/stdlib.h"
#include "platform.h"
unsigned long long pqc_time_us(void){return time_us_64();}
const char *pqc_environment(void){return PQC_ENVIRONMENT;}
int main(void){stdio_init_all();sleep_ms(2000);int rc=pqc_port_selftest();while(1){sleep_ms(rc?100:1000);}}
