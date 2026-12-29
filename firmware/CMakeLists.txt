cmake_minimum_required(VERSION 3.16)
project(stm32_solar_pmb C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

# Choose board profile: BOARD_PMB_V1_8S | BOARD_PMB_V2_8S_DUAL | BOARD_PMB_CUSTOM_4S | BOARD_PMB_CUSTOM_16S
set(PMB_BOARD "BOARD_PMB_V2_8S_DUAL" CACHE STRING "Target PMB board profile")

add_library(pmb_drivers STATIC
    drivers/bq25756.c
    drivers/ina228.c
    drivers/load_mgr.c
    drivers/bms_can.c
    drivers/telemetry.c
    drivers/bat_profile.c
    drivers/mppt_ctrl.c
    drivers/modbus_rtu.c
    drivers/rs485_dma.c
    drivers/status_leds.c
    drivers/soc_pack.c
)
target_include_directories(pmb_drivers PUBLIC boards drivers)
target_compile_definitions(pmb_drivers PUBLIC ${PMB_BOARD})
target_compile_options(pmb_drivers PRIVATE -Wall -Wextra -Werror)

option(PMB_BUILD_HOST_TESTS "Build & run host unit tests" ON)
if(PMB_BUILD_HOST_TESTS)
    enable_testing()
    add_executable(test_pmb_logic tests/test_pmb_logic.c)
    target_link_libraries(test_pmb_logic PRIVATE pmb_drivers m)
    add_test(NAME pmb_logic COMMAND test_pmb_logic)
endif()
