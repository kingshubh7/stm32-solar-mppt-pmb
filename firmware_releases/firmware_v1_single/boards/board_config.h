/**
 * @file board_config.h
 * @brief Multi-board compile-time hardware & battery chemistry profiles.
 *
 * Select one profile via compiler flag:
 *   -DBOARD_PMB_V1_8S        (v1.0: 8S LiFePO4, single 10 A load)
 *   -DBOARD_PMB_V2_8S_DUAL   (v2.0: 8S LiFePO4, dual 10 A load + USB-C + ESP32-S3)
 *   -DBOARD_PMB_V3_TRACER60V (v3.0: Tracer2606BP-class 60V PV sync buck + RS485 Modbus)
 *   -DBOARD_PMB_CUSTOM_4S    (template: 4S LiFePO4 12.8 V system)
 *   -DBOARD_PMB_CUSTOM_16S   (template: 16S LiFePO4 51.2 V system)
 */
#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

#include <stdint.h>

/* Default profile if none passed on the command line */
#if !defined(BOARD_PMB_V1_8S) && !defined(BOARD_PMB_V2_8S_DUAL) && \
    !defined(BOARD_PMB_V3_TRACER60V) && \
    !defined(BOARD_PMB_CUSTOM_4S) && !defined(BOARD_PMB_CUSTOM_16S)
#define BOARD_PMB_V3_TRACER60V 1
#endif

/* Common IC addresses & shunt specs */
#define BQ25756_I2C_ADDR_7BIT      0x6BU
#define INA228_CH1_I2C_ADDR_7BIT   0x40U  /* A1=GND, A0=GND */
#define INA228_CH2_I2C_ADDR_7BIT   0x41U  /* A1=GND, A0=3V3 */
#define BOARD_SHUNT_MOHM           2.0f   /* 2 mOhm 3W 2512 metal-strip */

/* Unified v5.0 power targets across v1.0, v2.0 & v3.0 */
#define PV_VOC_MIN_MV              24000U /* 24 V PV min operating */
#define PV_VOC_MAX_MV              60000U /* 60 V PV cold max (SMDJ60A + LM5050-1 + 100V FETs) */
#define BAT_NOM_MV                 25600U /* 8S LiFePO4 nominal */
#define LOAD_OUT_NOM_MV            24800U /* LM5145RGYR regulated output (300k/10k) */
#define LOAD_OUT_MAX_MV            26000U /* Strict output max even during 28.8V CV charge */
#define BAT_CAP_AH_DEFAULT         12U    /* Selectable: 6 / 12 / 18 / 24 Ah (auto 0.5C) */
#define LOAD_SOC_OFF_DEFAULT_PCT   15U    /* Auto cutoff SoC % */
#define LOAD_SOC_ON_DEFAULT_PCT    25U    /* Auto reconnect SoC % hysteresis */

/* Thermal derating limits (board NTC, degC) */
#define BOARD_TEMP_DERATE_START_C  70
#define BOARD_TEMP_DERATE_STOP_C   85
#define BAT_TEMP_CHG_MIN_C         2      /* LiFePO4: never fast-charge <0 C */
#define BAT_TEMP_CHG_MAX_C         45

/* ---- Profile 1: v1.0 8S LiFePO4 (Single 10 A Load) ---- */
#if defined(BOARD_PMB_V1_8S)
#define BOARD_NAME                 "STM32G0B1_PMB_v1.0_8S"
#define BOARD_CELL_COUNT           8U
#define BOARD_LOAD_CHANNELS        1U
#define BOARD_HAS_USB_FS           0
#define BOARD_HAS_ESP32_UART2      0
#define BOARD_HAS_FDCAN            1

#define BAT_CV_NORMAL_MV           28800U /* 3.60 V/cell (longevity) */
#define BAT_CV_MAX_MV              29200U /* 3.65 V/cell (hw FB ceiling) */
#define BAT_CHG_MAX_MA             10000U
#define BAT_INPUT_ILIM_MA          15000U
#define LOAD_CH1_UVCO_MV           22000U /* 2.75 V/cell cutoff */
#define LOAD_CH1_RECONNECT_MV      24000U /* 3.00 V/cell hysteresis */
#define LOAD_CH1_MAX_MA            10000U
#define LOAD_CH1_SHED_SOC_PCT      5U     /* Critical load kept until UVCO */

/* v1.0 Pinout (STM32G0B1CBT6 non-N LQFP48) */
#define PMB_PIN_CHG_CE             "PA4"
#define PMB_PIN_CHG_INT            "PA5"
#define PMB_PIN_LOAD1_EN_INV       "PF1"
#define PMB_PIN_DRV_EN             "PF0"
#define PMB_PIN_I2C1_SCL           "PB6"
#define PMB_PIN_I2C1_SDA           "PB7"
#define PMB_PIN_CAN_RX             "PD0"
#define PMB_PIN_CAN_TX             "PD1"

/* ---- Profile 2: v2.0 8S LiFePO4 (Dual 10 A Load + USB-C + ESP32-S3) ---- */
#elif defined(BOARD_PMB_V2_8S_DUAL)
#define BOARD_NAME                 "STM32G0B1_PMB_v2.0_8S_DUAL"
#define BOARD_CELL_COUNT           8U
#define BOARD_LOAD_CHANNELS        2U
#define BOARD_HAS_USB_FS           1
#define BOARD_HAS_ESP32_UART2      1
#define BOARD_HAS_FDCAN            1

#define BAT_CV_NORMAL_MV           28800U
#define BAT_CV_MAX_MV              29200U
#define BAT_CHG_MAX_MA             10000U
#define BAT_INPUT_ILIM_MA          15000U

/* CH1 = Critical/Priority Load */
#define LOAD_CH1_UVCO_MV           21600U /* 2.70 V/cell */
#define LOAD_CH1_RECONNECT_MV      23600U /* 2.95 V/cell */
#define LOAD_CH1_MAX_MA            10000U
#define LOAD_CH1_SHED_SOC_PCT      5U

/* CH2 = Sheddable Aux Load (turns off early to reserve battery for CH1) */
#define LOAD_CH2_UVCO_MV           24000U /* 3.00 V/cell */
#define LOAD_CH2_RECONNECT_MV      25600U /* 3.20 V/cell */
#define LOAD_CH2_MAX_MA            10000U
#define LOAD_CH2_SHED_SOC_PCT      25U

/* v2.0 Pinout deltas (keeps I2C1, FDCAN1, SWD, USART1 identical to v1.0) */
#define PMB_PIN_CHG_CE             "PB12"
#define PMB_PIN_CHG_INT            "PB13"
#define PMB_PIN_LOAD1_EN_INV       "PF1"
#define PMB_PIN_LOAD2_EN_INV       "PA7"
#define PMB_PIN_DRV_EN             "PF0"
#define PMB_PIN_USB_DM             "PA11"
#define PMB_PIN_USB_DP             "PA12"
#define PMB_PIN_ESP_UART2_TX       "PA2"
#define PMB_PIN_ESP_UART2_RX       "PA3"
#define PMB_PIN_ESP_WAKE           "PB10"
#define PMB_PIN_ESP_RST            "PB11"
#define PMB_PIN_I2C1_SCL           "PB6"
#define PMB_PIN_I2C1_SDA           "PB7"
#define PMB_PIN_CAN_RX             "PD0"
#define PMB_PIN_CAN_TX             "PD1"

/* ---- Profile 3: v3.0 Tracer2606BP-Class (60V PV Sync Buck + RS485 Modbus) ---- */
#elif defined(BOARD_PMB_V3_TRACER60V)
#define BOARD_NAME                 "STM32G0B1_PMB_v3.0_TRACER60V"
#define BOARD_CELL_COUNT           8U
#define BOARD_LOAD_CHANNELS        1U
#define BOARD_HAS_USB_FS           1
#define BOARD_HAS_ESP32_UART2      0
#define BOARD_HAS_RS485_MODBUS     1
#define BOARD_HAS_FDCAN            1
#define BOARD_HAS_DIRECT_TIM1_MPPT 1

#define BAT_CV_NORMAL_MV           28800U
#define BAT_CV_MAX_MV              29200U
#define BAT_CHG_MAX_MA             10000U
#define BAT_INPUT_ILIM_MA          10000U
#define LOAD_CH1_UVCO_MV           22000U
#define LOAD_CH1_RECONNECT_MV      24000U
#define LOAD_CH1_MAX_MA            10000U
#define LOAD_CH1_SHED_SOC_PCT      5U
#define MODBUS_SLAVE_ADDR_DEFAULT  1U
#define PMB_PIN_PWM_HI             "PA8"   /* LQFP-48 pin 28: TIM1_CH1 */
#define PMB_PIN_PWM_LI             "PB13"  /* LQFP-48 pin 25: TIM1_CH1N */

/* ---- Profile 4: Custom 4S LiFePO4 Template (12.8 V) ---- */
#elif defined(BOARD_PMB_CUSTOM_4S)
#define BOARD_NAME                 "STM32G0B1_PMB_4S_TEMPLATE"
#define BOARD_CELL_COUNT           4U
#define BOARD_LOAD_CHANNELS        1U
#define BOARD_HAS_USB_FS           1
#define BOARD_HAS_ESP32_UART2      0
#define BOARD_HAS_FDCAN            1

#define BAT_CV_NORMAL_MV           14400U /* 3.60 V/cell */
#define BAT_CV_MAX_MV              14600U /* 3.65 V/cell */
#define BAT_CHG_MAX_MA             10000U
#define BAT_INPUT_ILIM_MA          12000U
#define LOAD_CH1_UVCO_MV           11000U /* 2.75 V/cell */
#define LOAD_CH1_RECONNECT_MV      12000U /* 3.00 V/cell */
#define LOAD_CH1_MAX_MA            10000U
#define LOAD_CH1_SHED_SOC_PCT      5U

/* ---- Profile 4: Custom 16S LiFePO4 Template (51.2 V) ---- */
#elif defined(BOARD_PMB_CUSTOM_16S)
#define BOARD_NAME                 "STM32G0B1_PMB_16S_TEMPLATE"
#define BOARD_CELL_COUNT           16U
#define BOARD_LOAD_CHANNELS        2U
#define BOARD_HAS_USB_FS           1
#define BOARD_HAS_ESP32_UART2      1
#define BOARD_HAS_FDCAN            1

#define BAT_CV_NORMAL_MV           57600U /* 3.60 V/cell */
#define BAT_CV_MAX_MV              58400U /* 3.65 V/cell */
#define BAT_CHG_MAX_MA             10000U
#define BAT_INPUT_ILIM_MA          15000U
#define LOAD_CH1_UVCO_MV           44000U
#define LOAD_CH1_RECONNECT_MV      48000U
#define LOAD_CH1_MAX_MA            10000U
#define LOAD_CH1_SHED_SOC_PCT      5U
#define LOAD_CH2_UVCO_MV           48000U
#define LOAD_CH2_RECONNECT_MV      51200U
#define LOAD_CH2_MAX_MA            10000U
#define LOAD_CH2_SHED_SOC_PCT      25U
#endif

/* Derived retry & watchdog timings (ms) */
#define LOAD_RETRY_DELAY_MS        5000U
#define LOAD_MAX_AUTO_RETRIES      3U
#define BQ_WATCHDOG_PET_MS         10000U
#define TELEMETRY_PERIOD_MS        1000U

/* Common Tracer-style status LED pins across v1.0, v2.0, and v3.0 (LQFP-48) */
#define PMB_PIN_LED_ALERT          "PB5"   /* Pin 44: Yellow — derate / shed / OCP warn / BMS timeout */
#define PMB_PIN_LED_ALARM          "PB8"   /* Pin 47: Orange — LVD / temp cut / UV / bat OV warn */
#define PMB_PIN_LED_FAULT          "PB9"   /* Pin 48: Red    — SCP / OCP lockout / overtemp / I2C / PV OV */

#endif /* BOARD_CONFIG_H */
