get_filename_component(PQC_ROOT "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
set(PQC_SOURCES "${PQC_ROOT}/shared/crypto_adapter.c"
 "${PQC_ROOT}/third_party/mlkem-native/mlkem/mlkem_native.c"
 "${PQC_ROOT}/third_party/mldsa-native/mldsa/mldsa_native.c"
 "${PQC_ROOT}/ports/common/selftest.c")
set(PQC_INCLUDES "${PQC_ROOT}/shared" "${PQC_ROOT}/ports/common" "${PQC_ROOT}/firmware/main"
 "${PQC_ROOT}/third_party/mlkem-native/mlkem" "${PQC_ROOT}/third_party/mldsa-native/mldsa")

set(PQC_ENVIRONMENT "unclassified" CACHE STRING "hardware, simulation, host, or unclassified")
if(NOT PQC_ENVIRONMENT MATCHES "^(hardware|simulation|host|unclassified)$")
 message(FATAL_ERROR "Invalid PQC_ENVIRONMENT")
endif()
option(PQC_BENCH_SIGNING "Include ML-DSA key generation and signing smoke tests" OFF)
