get_filename_component(ROOT "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
idf_component_register(
    SRCS "${ROOT}/shared/crypto_adapter.c" "random_esp.c"
         "${ROOT}/third_party/mlkem-native/mlkem/mlkem_native.c"
         "${ROOT}/third_party/mldsa-native/mldsa/mldsa_native.c"
    INCLUDE_DIRS "${ROOT}/shared"
    PRIV_INCLUDE_DIRS "${ROOT}/third_party/mlkem-native/mlkem" "${ROOT}/third_party/mldsa-native/mldsa"
    REQUIRES esp_hw_support)
target_compile_definitions(${COMPONENT_LIB} PRIVATE MLK_CONFIG_PARAMETER_SET=512 MLD_CONFIG_PARAMETER_SET=44)

if(CONFIG_PQC_LOW_RAM)
 target_compile_definitions(${COMPONENT_LIB} PRIVATE MLD_CONFIG_REDUCE_RAM)
endif()
