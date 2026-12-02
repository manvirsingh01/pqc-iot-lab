cmake_minimum_required(VERSION 3.16)
project(pqc_native_interop C)
get_filename_component(ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
set(ENABLE_TESTING OFF CACHE BOOL "" FORCE)
set(ENABLE_PROGRAMS OFF CACHE BOOL "" FORCE)
set(MBEDTLS_FATAL_WARNINGS OFF CACHE BOOL "" FORCE)
add_subdirectory("${ROOT}/.toolchains/esp-idf/components/mbedtls/mbedtls" mbedtls)
add_executable(pqc_interop main.c
    "${ROOT}/firmware/components/protocol/protocol.c"
    "${ROOT}/firmware/components/firmware_verify/firmware_verify.c"
    "${ROOT}/shared/crypto_adapter.c" "${ROOT}/shared/random_host.c"
    "${ROOT}/third_party/mlkem-native/mlkem/mlkem_native.c"
    "${ROOT}/third_party/mldsa-native/mldsa/mldsa_native.c")
target_include_directories(pqc_interop PRIVATE include "${ROOT}/shared"
    "${ROOT}/firmware/components/protocol" "${ROOT}/firmware/components/firmware_verify"
    "${ROOT}/firmware/main" "${ROOT}/third_party/mlkem-native/mlkem" "${ROOT}/third_party/mldsa-native/mldsa")
target_compile_definitions(pqc_interop PRIVATE MLK_CONFIG_PARAMETER_SET=512 MLD_CONFIG_PARAMETER_SET=44)
target_compile_options(pqc_interop PRIVATE -O2 -Wall -Wextra)
target_link_libraries(pqc_interop PRIVATE mbedcrypto)
