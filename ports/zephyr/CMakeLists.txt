cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pqc_iot_zephyr)
include(../common/crypto.cmake)
target_sources(app PRIVATE src/main.c ${PQC_SOURCES})
target_include_directories(app PRIVATE ${PQC_INCLUDES})
target_compile_definitions(app PRIVATE MLK_CONFIG_PARAMETER_SET=512 MLD_CONFIG_PARAMETER_SET=44 MLD_CONFIG_REDUCE_RAM)

target_compile_definitions(app PRIVATE PQC_ENVIRONMENT="${PQC_ENVIRONMENT}" PQC_BENCH_SIGNING=$<BOOL:${PQC_BENCH_SIGNING}>)
