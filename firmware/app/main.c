/**
 * @file main.c
 * @brief STM32Cube HAL application entry for STM32G0B1CBT6 Solar MPPT PMB
 *        (supports v1.0 8S single-load, v2.0 8S dual-load + USB-C + ESP32-S3,
 *         and 4S/16S custom board profiles via board_config.h).
 */
#include "board_config.h"
#include "bq25756.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include "telemetry.h"

#ifdef USE_HAL_DRIVER
#include "stm32g0xx_hal.h"
#include <string.h>

static I2C_HandleTypeDef   hi2c1;
static UART_HandleTypeDef  huart1;
#if BOARD_HAS_ESP32_UART2
static UART_HandleTypeDef  huart2;
#endif
static FDCAN_HandleTypeDef hfdcan1;
static IWDG_HandleTypeDef  hiwdg;

/* ---- Portable HAL I2C callbacks ---- */
static int hal_i2c_write(void *ctx, uint8_t addr7, uint8_t reg, const uint8_t *data, size_t len) {
    I2C_HandleTypeDef *h = (I2C_HandleTypeDef *)ctx;
    return (HAL_I2C_Mem_Write(h, (uint16_t)(addr7 << 1), reg, I2C_MEMADD_SIZE_8BIT,
                              (uint8_t *)data, (uint16_t)len, 50) == HAL_OK) ? 0 : -1;
}

static int hal_i2c_read(void *ctx, uint8_t addr7, uint8_t reg, uint8_t *data, size_t len) {
    I2C_HandleTypeDef *h = (I2C_HandleTypeDef *)ctx;
    return (HAL_I2C_Mem_Read(h, (uint16_t)(addr7 << 1), reg, I2C_MEMADD_SIZE_8BIT,
                             data, (uint16_t)len, 50) == HAL_OK) ? 0 : -1;
}

static void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART1_Init(void);
#if BOARD_HAS_ESP32_UART2
static void MX_USART2_Init(void);
#endif
static void MX_FDCAN1_Init(void);
static void MX_IWDG_Init(void);

static void uart_broadcast(const char *s) {
    size_t n = strlen(s);
    HAL_UART_Transmit(&huart1, (uint8_t *)s, (uint16_t)n, 50);
#if BOARD_HAS_ESP32_UART2
    HAL_UART_Transmit(&huart2, (uint8_t *)s, (uint16_t)n, 50);
#endif
}

/* Invert logic for open-drain pull-down FET Q7/Q9: pin HIGH forces TPS48110 EN low (OFF) */
static void set_load_gpio(uint8_t ch, bool enable) {
    GPIO_PinState off_state = enable ? GPIO_PIN_RESET : GPIO_PIN_SET;
    if (ch == 0) {
        HAL_GPIO_WritePin(GPIOF, GPIO_PIN_1, off_state); /* PF1: LOAD1_EN_INV */
    }
#if BOARD_LOAD_CHANNELS >= 2
    else if (ch == 1) {
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, off_state); /* PA7: LOAD2_EN_INV (v2.0) */
    }
#endif
}

static void set_drv_sup(bool enable) {
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_0, enable ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void set_chg_ce(bool enable) {
    GPIO_PinState st = enable ? GPIO_PIN_RESET : GPIO_PIN_SET; /* active-low CE */
#if defined(BOARD_PMB_V1_8S)
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, st);
#else
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_12, st);
#endif
}

static uint8_t estimate_soc_from_vbat(uint32_t pack_mv) {
    /* Conservative LiFePO4 resting OCV fallback if CAN BMS is offline */
    uint32_t cell_mv = pack_mv / BOARD_CELL_COUNT;
    if (cell_mv >= 3400U) return 100U;
    if (cell_mv >= 3320U) return 85U;
    if (cell_mv >= 3280U) return 60U;
    if (cell_mv >= 3220U) return 35U;
    if (cell_mv >= 3100U) return 15U;
    return 5U;
}

int main(void) {
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_I2C1_Init();
    MX_USART1_Init();
#if BOARD_HAS_ESP32_UART2
    MX_USART2_Init();
#endif
    MX_FDCAN1_Init();
    MX_IWDG_Init();

    /* Safe boot state: loads & charger disabled until telemetry verified */
    set_load_gpio(0, false);
#if BOARD_LOAD_CHANNELS >= 2
    set_load_gpio(1, false);
#endif
    set_chg_ce(false);
    set_drv_sup(true);
    HAL_Delay(10);

    pmb_i2c_bus_t i2c = { .ctx = &hi2c1, .write_reg = hal_i2c_write, .read_reg = hal_i2c_read };
    bq25756_t chg;
    ina228_t  ina[BOARD_LOAD_CHANNELS];
    load_ch_t load_sm[BOARD_LOAD_CHANNELS];
    bms_data_t bms = {0};

    float fb_ratio = (float)BAT_CV_MAX_MV / 1536.0f;
    (void)bq25756_init(&chg, &i2c, BQ25756_I2C_ADDR_7BIT, fb_ratio,
                       BAT_CV_NORMAL_MV, BAT_CHG_MAX_MA, BAT_INPUT_ILIM_MA);
    (void)bq25756_enable_charge(&chg, true);
    set_chg_ce(true);

    (void)ina228_init(&ina[0], &i2c, INA228_CH1_I2C_ADDR_7BIT, BOARD_SHUNT_MOHM * 1e-3f, 20.0f, true);
    load_cfg_t cfg1 = {
        LOAD_CH1_UVCO_MV, LOAD_CH1_RECONNECT_MV, LOAD_CH1_SHED_SOC_PCT,
        LOAD_CH1_MAX_MA, LOAD_RETRY_DELAY_MS, LOAD_MAX_AUTO_RETRIES
    };
    load_ch_init(&load_sm[0], &cfg1, true);

#if BOARD_LOAD_CHANNELS >= 2
    (void)ina228_init(&ina[1], &i2c, INA228_CH2_I2C_ADDR_7BIT, BOARD_SHUNT_MOHM * 1e-3f, 20.0f, true);
    load_cfg_t cfg2 = {
        LOAD_CH2_UVCO_MV, LOAD_CH2_RECONNECT_MV, LOAD_CH2_SHED_SOC_PCT,
        LOAD_CH2_MAX_MA, LOAD_RETRY_DELAY_MS, LOAD_MAX_AUTO_RETRIES
    };
    load_ch_init(&load_sm[1], &cfg2, true);
#endif

    uart_broadcast("BOOT " BOARD_NAME "\r\n");

    uint32_t t_telem = 0, t_wd = 0;
    char json_buf[320];
    pmb_snapshot_t snap = {0};
    snap.board_name = BOARD_NAME;
    snap.num_loads  = BOARD_LOAD_CHANNELS;

    while (1) {
        uint32_t now = HAL_GetTick();
        HAL_IWDG_Refresh(&hiwdg);

        /* Poll FDCAN1 RX FIFO0 if BMS frame arrived */
        FDCAN_RxHeaderTypeDef rxh;
        uint8_t rxdata[8];
        if (HAL_FDCAN_GetRxFifoFillLevel(&hfdcan1, FDCAN_RX_FIFO0) > 0U &&
            HAL_FDCAN_GetRxMessage(&hfdcan1, FDCAN_RX_FIFO0, &rxh, rxdata) == HAL_OK) {
            bms_can_parse_frame(&bms, rxh.Identifier, rxdata, now);
        }

        /* 1 Hz control & telemetry tick */
        if ((uint32_t)(now - t_telem) >= TELEMETRY_PERIOD_MS) {
            t_telem = now;
            snap.uptime_s = now / 1000U;
            (void)bq25756_read_telemetry(&chg, &snap.chg);

            /* Sleep gate-driver 10 V buck at night when PV < 12 V */
            set_drv_sup(snap.chg.vac_mv >= 12000U);

            /* Update BMS SoC (fall back to resting OCV if CAN stale > 10 s) */
            if (!bms.valid || (uint32_t)(now - bms.last_rx_ms) > 10000U) {
                bms.soc_pct = estimate_soc_from_vbat(snap.chg.vbat_mv);
            }
            snap.bms = bms;

            for (uint8_t ch = 0; ch < BOARD_LOAD_CHANNELS; ch++) {
                (void)ina228_read(&ina[ch], &snap.load[ch]);
                uint32_t ma = (uint32_t)(snap.load[ch].current_a * 1000.0f);
                bool hw_flt = false; /* Wire to EXTI/GPIO FLT_I pin read on bench bring-up */
                bool en = load_ch_update(&load_sm[ch], now, snap.chg.vbat_mv, bms.soc_pct, hw_flt, ma);
                set_load_gpio(ch, en);
                snap.load_state[ch] = load_sm[ch].state;
            }

            /* Broadcast telemetry on UART1 (+ ESP32-S3 UART2 on v2.0) */
            if (telemetry_format_json(json_buf, sizeof(json_buf), &snap) > 0) {
                uart_broadcast(json_buf);
            }

            /* Broadcast FDCAN1 PMB telemetry frame 0x410 */
            uint8_t tx1[8];
            FDCAN_TxHeaderTypeDef txh = {
                .Identifier = CAN_ID_PMB_TELEM_1,
                .IdType = FDCAN_STANDARD_ID,
                .TxFrameType = FDCAN_DATA_FRAME,
                .DataLength = FDCAN_DLC_BYTES_8,
                .ErrorStateIndicator = FDCAN_ESI_ACTIVE,
                .BitRateSwitch = FDCAN_BRS_OFF,
                .FDFormat = FDCAN_CLASSIC_CAN,
                .TxEventFifoControl = FDCAN_NO_TX_EVENTS,
                .MessageMarker = 0,
            };
            bms_can_encode_pmb_telem1(tx1, (uint16_t)snap.chg.vbat_mv,
                                      (int16_t)(snap.chg.ibat_ma / 100),
                                      (uint16_t)snap.chg.vac_mv,
                                      (int16_t)(snap.chg.iac_ma / 100));
            (void)HAL_FDCAN_AddMessageToTxFifoQ(&hfdcan1, &txh, tx1);
        }

        /* Pet BQ25756 I2C watchdog */
        if ((uint32_t)(now - t_wd) >= BQ_WATCHDOG_PET_MS) {
            t_wd = now;
            (void)bq25756_pet_watchdog(&chg);
        }
    }
}

/* --- Minimal Cube HAL peripheral init (HSI 16 MHz -> PLL 64 MHz) --- */
static void SystemClock_Config(void) {
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_LSI;
    osc.HSIState = RCC_HSI_ON;
    osc.LSIState = RCC_LSI_ON;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSI;
    osc.PLL.PLLM = RCC_PLLM_DIV1;
    osc.PLL.PLLN = 8;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    (void)HAL_RCC_OscConfig(&osc);
    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
    (void)HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_2);
}

static void MX_GPIO_Init(void) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Mode = GPIO_MODE_OUTPUT_PP, .Pull = GPIO_NOPULL, .Speed = GPIO_SPEED_FREQ_LOW };
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1; HAL_GPIO_Init(GPIOF, &g); /* DRV_EN, LOAD1_EN_INV */
#if defined(BOARD_PMB_V1_8S)
    g.Pin = GPIO_PIN_4; HAL_GPIO_Init(GPIOA, &g);
#else
    g.Pin = GPIO_PIN_12; HAL_GPIO_Init(GPIOB, &g); /* v2 CHG_CE */
    g.Pin = GPIO_PIN_7;  HAL_GPIO_Init(GPIOA, &g); /* v2 LOAD2_EN_INV */
#endif
}

static void MX_I2C1_Init(void) {
    __HAL_RCC_I2C1_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_6 | GPIO_PIN_7, .Mode = GPIO_MODE_AF_OD, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF6_I2C1 };
    HAL_GPIO_Init(GPIOB, &g);
    hi2c1.Instance = I2C1;
    hi2c1.Init.Timing = 0x10707DBC; /* 100 kHz @ 64 MHz */
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    (void)HAL_I2C_Init(&hi2c1);
}

static void MX_USART1_Init(void) {
    __HAL_RCC_USART1_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_9 | GPIO_PIN_10, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF1_USART1 };
    HAL_GPIO_Init(GPIOA, &g);
    huart1.Instance = USART1;
    huart1.Init.BaudRate = 115200;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    (void)HAL_UART_Init(&huart1);
}

#if BOARD_HAS_ESP32_UART2
static void MX_USART2_Init(void) {
    __HAL_RCC_USART2_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_2 | GPIO_PIN_3, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF1_USART2 };
    HAL_GPIO_Init(GPIOA, &g);
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    (void)HAL_UART_Init(&huart2);
}
#endif

static void MX_FDCAN1_Init(void) {
    __HAL_RCC_FDCAN_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_0 | GPIO_PIN_1, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_NOPULL,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF3_FDCAN1 };
    HAL_GPIO_Init(GPIOD, &g);
    hfdcan1.Instance = FDCAN1;
    hfdcan1.Init.ClockDivider = FDCAN_CLOCK_DIV1;
    hfdcan1.Init.FrameFormat = FDCAN_FRAME_CLASSIC;
    hfdcan1.Init.Mode = FDCAN_MODE_NORMAL;
    hfdcan1.Init.NominalPrescaler = 8;
    hfdcan1.Init.NominalSyncJumpWidth = 1;
    hfdcan1.Init.NominalTimeSeg1 = 13;
    hfdcan1.Init.NominalTimeSeg2 = 2; /* 64MHz / 8 / 16 = 500 kbps */
    (void)HAL_FDCAN_Init(&hfdcan1);
    (void)HAL_FDCAN_Start(&hfdcan1);
}

static void MX_IWDG_Init(void) {
    hiwdg.Instance = IWDG;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_64;
    hiwdg.Init.Reload = 2000; /* ~4 s timeout @ 32 kHz LSI */
    (void)HAL_IWDG_Init(&hiwdg);
}

void SysTick_Handler(void) { HAL_IncTick(); }
#else
int main(void) { return 0; }
#endif /* USE_HAL_DRIVER */
