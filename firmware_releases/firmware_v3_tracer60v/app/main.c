/**
 * @file main.c
 * @brief Full STM32G0B1CBT6 bring-up application for v3.0 Tracer2606BP-class MPPT:
 *          - PV:       24-60 V cold Voc (SMDJ60A + LM5050-1 + INA228 @ 0x40)
 *          - SyncBuck: TIM1_CH1 (PA8, pin 28) / TIM1_CH1N (PB13, pin 25) -> UCC27211DDAR
 *          - Battery:  25.6 V 8S LiFePO4 (selectable 6/12/18/24 Ah, auto 0.5C, Coulomb SoC)
 *          - Output:   LM5145RGYR 24.80 V regulated (<=26.0 V max) -> TPS48110-Q1 (PF1)
 *          - RS485:    USART2 (PA2/PA3 AF1) + PF0 DE + Idle-Line RX DMA + TX DMA (Modbus RTU)
 *          - FDCAN1:   PD0/PD1 AF3 @ 500 kbps (BMS 0x351/0x352 RX, PMB 0x410 TX)
 *          - LEDs:     CHG(PC13), BAT(PC14), LOAD(PC15), ALERT(PB5), ALARM(PB8), FAULT(PB9)
 *          - Pre-pot:  USART1 debug (PA9/PA10), SWD (PA13/PA14), optional USB CDC (PA11/PA12)
 */
#include "board_config.h"
#include "mppt_ctrl.h"
#include "bat_profile.h"
#include "modbus_rtu.h"
#include "rs485_dma.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include "soc_pack.h"
#include "status_leds.h"

#ifdef USE_HAL_DRIVER
#include "stm32g0xx_hal.h"

#define PWM_TIM1_ARR   639U  /* 64 MHz / (639 + 1) = 100 kHz sync buck */
#define RS485_BAUD     9600U /* Standard EPEVER Tracer Modbus default (change to 115200 if preferred) */

static I2C_HandleTypeDef   hi2c1;
static UART_HandleTypeDef  huart1; /* Internal debug PA9/PA10 */
static UART_HandleTypeDef  huart2; /* RS485 Modbus PA2/PA3 + PF0 DE */
static DMA_HandleTypeDef   hdma_usart2_rx;
static DMA_HandleTypeDef   hdma_usart2_tx;
static TIM_HandleTypeDef   htim1;  /* PA8 / PB13 complementary PWM w/ dead-time */
static FDCAN_HandleTypeDef hfdcan1;/* PD0 / PD1 500 kbps BMS CAN */
static IWDG_HandleTypeDef  hiwdg;

static rs485_dma_t g_rs485;

static void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_DMA_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART1_Init(void);
static void MX_USART2_RS485_Init(void);
static void MX_TIM1_Init(void);
static void MX_FDCAN1_Init(void);
static void MX_IWDG_Init(void);

/* ---- I2C1 HAL callbacks for dual INA228 (PV 0x40, BAT 0x41) ---- */
static int hal_i2c_write(void *ctx, uint8_t addr7, uint8_t reg, const uint8_t *data, size_t len) {
    return (HAL_I2C_Mem_Write((I2C_HandleTypeDef *)ctx, (uint16_t)(addr7 << 1), reg,
                              I2C_MEMADD_SIZE_8BIT, (uint8_t *)data, (uint16_t)len, 50) == HAL_OK) ? 0 : -1;
}
static int hal_i2c_read(void *ctx, uint8_t addr7, uint8_t reg, uint8_t *data, size_t len) {
    return (HAL_I2C_Mem_Read((I2C_HandleTypeDef *)ctx, (uint16_t)(addr7 << 1), reg,
                             I2C_MEMADD_SIZE_8BIT, data, (uint16_t)len, 50) == HAL_OK) ? 0 : -1;
}

/* ---- RS485 DE + DMA HAL callbacks ---- */
static void hal_rs485_set_de(void *ctx, bool tx_en) {
    (void)ctx;
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_0, tx_en ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
static int hal_rs485_rx_dma(void *ctx, uint8_t *buf, uint16_t max_len) {
    UART_HandleTypeDef *hu = (UART_HandleTypeDef *)ctx;
    if (HAL_UARTEx_ReceiveToIdle_DMA(hu, buf, max_len) != HAL_OK) {
        return -1;
    }
    if (hu->hdmarx != NULL) {
        __HAL_DMA_DISABLE_IT(hu->hdmarx, DMA_IT_HT); /* Only trigger on IDLE or TC, not half-buffer */
    }
    return 0;
}
static int hal_rs485_tx_dma(void *ctx, const uint8_t *buf, uint16_t len) {
    return (HAL_UART_Transmit_DMA((UART_HandleTypeDef *)ctx, (uint8_t *)buf, len) == HAL_OK) ? 0 : -1;
}

/* ---- Global STM32 HAL UART / DMA Event Hooks ---- */
void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size) {
    if (huart == &huart2) {
        rs485_dma_on_rx_idle(&g_rs485, Size);
    }
}
void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart) {
    if (huart == &huart2) {
        /* HAL invokes TxCplt after TC flag on UART, ensuring stop-bit completes before DE=0 */
        rs485_dma_on_tx_cplt(&g_rs485);
    }
}
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart) {
    if (huart == &huart2) {
        rs485_dma_on_error(&g_rs485);
    }
}
void DMA1_Channel1_IRQHandler(void) { HAL_DMA_IRQHandler(&hdma_usart2_rx); }
void DMA1_Channel2_3_IRQHandler(void) { HAL_DMA_IRQHandler(&hdma_usart2_tx); }
void USART2_LPUART2_IRQHandler(void) { HAL_UART_IRQHandler(&huart2); }
void SysTick_Handler(void) { HAL_IncTick(); }

static void set_load_en(bool enable) {
    /* PF1 drives open-drain N-FET Q5 inverting TPS48110 EN: HIGH = OFF, LOW = ON */
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_1, enable ? GPIO_PIN_RESET : GPIO_PIN_SET);
}
static void set_tim1_duty(float duty) {
    if (duty <= 0.01f) {
        __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, 0U);
        return;
    }
    if (duty > 0.92f) duty = 0.92f;
    uint32_t ccr = (uint32_t)(duty * (float)(PWM_TIM1_ARR + 1U));
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, ccr);
}
static void apply_leds(const led_bank_t *l, uint32_t now_ms) {
    /* PC13/14/15 (CHG/BAT/LOAD) + PB5/PB8/PB9 (ALERT/ALARM/FAULT) — all 1k series protected! */
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, status_led_active(l->chg,   now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_14, status_led_active(l->bat,   now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_15, status_led_active(l->load1, now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5,  status_led_active(l->alert, now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_8,  status_led_active(l->alarm, now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_9,  status_led_active(l->fault, now_ms) ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

int main(void) {
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_DMA_Init();
    MX_I2C1_Init();
    MX_USART1_Init();
    MX_USART2_RS485_Init();
    MX_TIM1_Init();
    MX_FDCAN1_Init();
    MX_IWDG_Init();

    set_load_en(false);
    set_tim1_duty(0.0f);

    pmb_i2c_bus_t i2c = { .ctx = &hi2c1, .write_reg = hal_i2c_write, .read_reg = hal_i2c_read };
    ina228_t ina_pv, ina_bat;
    bool i2c_ok = (ina228_init(&ina_pv, &i2c, INA228_CH1_I2C_ADDR_7BIT, BOARD_SHUNT_MOHM * 1e-3f, 20.0f, true) == PMB_OK) &&
                  (ina228_init(&ina_bat, &i2c, INA228_CH2_I2C_ADDR_7BIT, BOARD_SHUNT_MOHM * 1e-3f, 20.0f, true) == PMB_OK);

    mppt_ctrl_t mppt;
    mppt_init(&mppt, 0.10f, 0.92f, 0.01f);
    bat_profile_t prof = bat_profile_get(BAT_TYPE_LIFEPO4_8S, 24U);
    soc_pack_t pack;
    soc_pack_init(&pack, BAT_CAP_AH_DEFAULT, BAT_NOM_MV, LOAD_SOC_OFF_DEFAULT_PCT, LOAD_SOC_ON_DEFAULT_PCT);
    load_cfg_t lcfg = { LOAD_CH1_UVCO_MV, LOAD_CH1_RECONNECT_MV, LOAD_SOC_OFF_DEFAULT_PCT,
                        LOAD_CH1_MAX_MA, LOAD_RETRY_DELAY_MS, LOAD_MAX_AUTO_RETRIES };
    load_ch_t load_sm;
    load_ch_init(&load_sm, &lcfg, true);

    bms_data_t bms = {0};
    modbus_slave_t mb = { .slave_addr = MODBUS_SLAVE_ADDR_DEFAULT };
    mb.regs[MB_REG_LOAD_EN]     = 1U;
    mb.regs[MB_REG_BAT_CHEM]    = (uint16_t)BAT_TYPE_LIFEPO4_8S;
    mb.regs[MB_REG_PACK_AH]     = pack.capacity_ah;
    mb.regs[MB_REG_SOC_OFF_PCT] = pack.load_off_soc;
    mb.regs[MB_REG_SOC_ON_PCT]  = pack.load_on_soc;

    rs485_hw_ops_t rs_ops = {
        .set_de = hal_rs485_set_de,
        .start_rx_dma = hal_rs485_rx_dma,
        .start_tx_dma = hal_rs485_tx_dma,
        .ctx = &huart2,
    };
    rs485_dma_init(&g_rs485, &mb, &rs_ops);

    (void)HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1);
    (void)HAL_TIMEx_PWMN_Start(&htim1, TIM_CHANNEL_1);
    (void)HAL_FDCAN_Start(&hfdcan1);

    uint32_t t_ctrl = 0U, t_can = 0U;
    led_bank_t leds = {0};
    ina228_reading_t r_pv = {0}, r_bat = {0};

    while (1) {
        uint32_t now = HAL_GetTick();
        HAL_IWDG_Refresh(&hiwdg);

        /* Service incoming RS485 Modbus RTU DMA frames immediately */
        if (rs485_dma_poll(&g_rs485)) {
            if (mb.regs[MB_REG_PACK_AH] != pack.capacity_ah && mb.regs[MB_REG_PACK_AH] >= 1U) {
                soc_pack_set_capacity(&pack, mb.regs[MB_REG_PACK_AH]);
            }
            soc_pack_set_thresholds(&pack, (uint8_t)mb.regs[MB_REG_SOC_OFF_PCT],
                                           (uint8_t)mb.regs[MB_REG_SOC_ON_PCT]);
            load_sm.user_enabled = (mb.regs[MB_REG_LOAD_EN] != 0U);
        }

        /* Service FDCAN1 smart BMS frames (0x351 / 0x352) */
        FDCAN_RxHeaderTypeDef rxh;
        uint8_t rxdata[8];
        if (HAL_FDCAN_GetRxFifoFillLevel(&hfdcan1, FDCAN_RX_FIFO0) > 0U &&
            HAL_FDCAN_GetRxMessage(&hfdcan1, FDCAN_RX_FIFO0, &rxh, rxdata) == HAL_OK) {
            bms_can_parse_frame(&bms, rxh.Identifier, rxdata, now);
        }

        /* 20 Hz (50 ms) MPPT + Coulomb SoC + Load + LED control loop */
        if ((uint32_t)(now - t_ctrl) >= 50U) {
            uint32_t dt_ms = now - t_ctrl;
            t_ctrl = now;

            (void)ina228_read(&ina_pv, &r_pv);
            (void)ina228_read(&ina_bat, &r_bat);
            uint32_t vpv_mv  = (uint32_t)(r_pv.vbus_v * 1000.0f);
            int32_t  ipv_ma  = (int32_t)(r_pv.current_a * 1000.0f);
            uint32_t vbat_mv = (uint32_t)(r_bat.vbus_v * 1000.0f);
            int32_t  ibat_ma = (int32_t)(r_bat.current_a * 1000.0f);

            bool soc_ok = soc_pack_update(&pack, ibat_ma, dt_ms, vbat_mv);
            uint8_t soc_pct = (bms.valid && (uint32_t)(now - bms.last_rx_ms) < 10000U)
                              ? bms.soc_pct : pack.soc_pct;
            bool pv_ov = (vpv_mv > PV_VOC_MAX_MV);
            bool temp_ok = bat_charge_temp_allowed(&prof, bms.valid ? (int)bms.pack_temp_c : 25);
            float duty = pv_ov ? 0.0f : mppt_step(&mppt, true, temp_ok, prof.is_lithium,
                                                  vpv_mv, ipv_ma, vbat_mv, ibat_ma,
                                                  prof.boost_mv, pack.max_chg_ma);
            set_tim1_duty(duty);

            bool hw_flt = (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_7) == GPIO_PIN_RESET); /* PA7 (pin 18): TPS48110 LOAD_FLT_I */
            bool load_en = load_ch_update(&load_sm, now, vbat_mv, soc_pct, hw_flt, 0U) && soc_ok;
            set_load_en(load_en);

            led_inputs_t li = {
                .pv_present     = (vpv_mv >= PV_VOC_MIN_MV),
                .chg_mppt_bulk  = (mppt.mode == MPPT_MODE_TRACK),
                .chg_cv_float   = (mppt.mode == MPPT_MODE_CV_LIMIT),
                .bms_wake_pulse = (mppt.mode == MPPT_MODE_BMS_WAKE),
                .bat_ok         = (vbat_mv >= LOAD_CH1_UVCO_MV),
                .bat_full       = (soc_pct >= 98U),
                .load1_on       = load_en,
                .bat_temp_cut   = !temp_ok,
                .load_lvd       = !soc_ok || (load_sm.state == LOAD_STATE_TRIPPED_UVCO),
                .ocp_lockout    = (load_sm.state == LOAD_STATE_LOCKED_OUT),
                .i2c_fault      = !i2c_ok,
                .pv_ov_danger   = pv_ov,
            };
            status_leds_eval(&li, &leds);

            /* Refresh Modbus holding registers (10 mV / 10 mA scaling) */
            mb.regs[MB_REG_PV_VOLT_CV]   = (uint16_t)(vpv_mv / 10U);
            mb.regs[MB_REG_PV_CURR_CA]   = (uint16_t)(ipv_ma > 0 ? ipv_ma / 10 : 0);
            mb.regs[MB_REG_BAT_VOLT_CV]  = (uint16_t)(vbat_mv / 10U);
            mb.regs[MB_REG_BAT_CURR_CA]  = (uint16_t)((int16_t)(ibat_ma / 10));
            mb.regs[MB_REG_LOAD_VOLT_CV] = (uint16_t)((vbat_mv < LOAD_OUT_NOM_MV ? vbat_mv : LOAD_OUT_NOM_MV) / 10U);
            mb.regs[MB_REG_LOAD_CURR_CA] = 0U;
            mb.regs[MB_REG_BAT_SOC_PCT]  = soc_pct;
            mb.regs[MB_REG_BAT_TEMP_C]   = (uint16_t)(bms.valid ? bms.pack_temp_c : 25);
            mb.regs[MB_REG_MODE_CODE]    = (uint16_t)mppt.mode;
            mb.regs[MB_REG_CHG_LIM_MA]   = (uint16_t)pack.max_chg_ma;
            mb.regs[MB_REG_LED_STATUS]   = (uint16_t)(
                ((leds.chg   != LED_PAT_OFF) ? 1U  : 0U) |
                ((leds.bat   != LED_PAT_OFF) ? 2U  : 0U) |
                ((leds.load1 != LED_PAT_OFF) ? 4U  : 0U) |
                ((leds.alert != LED_PAT_OFF) ? 8U  : 0U) |
                ((leds.alarm != LED_PAT_OFF) ? 16U : 0U) |
                ((leds.fault != LED_PAT_OFF) ? 32U : 0U));
        }

        /* 1 Hz FDCAN1 telemetry frame 0x410 */
        if ((uint32_t)(now - t_can) >= 1000U) {
            t_can = now;
            uint8_t tx1[8];
            FDCAN_TxHeaderTypeDef txh = {
                .Identifier = CAN_ID_PMB_TELEM_1, .IdType = FDCAN_STANDARD_ID,
                .TxFrameType = FDCAN_DATA_FRAME, .DataLength = FDCAN_DLC_BYTES_8,
                .ErrorStateIndicator = FDCAN_ESI_ACTIVE, .BitRateSwitch = FDCAN_BRS_OFF,
                .FDFormat = FDCAN_CLASSIC_CAN, .TxEventFifoControl = FDCAN_NO_TX_EVENTS,
            };
            bms_can_encode_pmb_telem1(tx1, mb.regs[MB_REG_BAT_VOLT_CV] * 10U,
                                      (int16_t)((int16_t)mb.regs[MB_REG_BAT_CURR_CA] / 10),
                                      mb.regs[MB_REG_PV_VOLT_CV] * 10U,
                                      (int16_t)(mb.regs[MB_REG_PV_CURR_CA] / 10));
            (void)HAL_FDCAN_AddMessageToTxFifoQ(&hfdcan1, &txh, tx1);
        }

        apply_leds(&leds, now);
    }
}

/* ---- Peripheral Init (STM32G0B1CBT6 @ 64 MHz HSI PLL) ---- */
static void SystemClock_Config(void) {
    RCC_OscInitTypeDef osc = { .OscillatorType = RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_LSI,
                               .HSIState = RCC_HSI_ON, .LSIState = RCC_LSI_ON,
                               .PLL = { .PLLState = RCC_PLL_ON, .PLLSource = RCC_PLLSOURCE_HSI,
                                        .PLLM = RCC_PLLM_DIV1, .PLLN = 8, .PLLP = RCC_PLLP_DIV2, .PLLR = RCC_PLLR_DIV2 } };
    RCC_ClkInitTypeDef clk = { .ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1,
                               .SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK,
                               .AHBCLKDivider = RCC_SYSCLK_DIV1, .APB1CLKDivider = RCC_HCLK_DIV1 };
    (void)HAL_RCC_OscConfig(&osc);
    (void)HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_2);
}

static void MX_GPIO_Init(void) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Mode = GPIO_MODE_OUTPUT_PP, .Pull = GPIO_NOPULL, .Speed = GPIO_SPEED_FREQ_LOW };
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1; HAL_GPIO_Init(GPIOF, &g); /* RS485_DE, LOAD_EN_INV */
    g.Pin = GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9; HAL_GPIO_Init(GPIOB, &g); /* ALERT, ALARM, FAULT */
    g.Pin = GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15; HAL_GPIO_Init(GPIOC, &g); /* CHG, BAT, LOAD */
    GPIO_InitTypeDef gi = { .Pin = GPIO_PIN_7, .Mode = GPIO_MODE_INPUT, .Pull = GPIO_PULLUP, .Speed = GPIO_SPEED_FREQ_LOW };
    HAL_GPIO_Init(GPIOA, &gi); /* PA7 (pin 18): TPS48110 LOAD_FLT_I open-drain active-LOW */
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_0, GPIO_PIN_RESET); /* RX mode default */
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_1, GPIO_PIN_SET);   /* Load OFF default */
}

static void MX_DMA_Init(void) {
    __HAL_RCC_DMA1_CLK_ENABLE();
    HAL_NVIC_SetPriority(DMA1_Channel1_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    HAL_NVIC_SetPriority(DMA1_Channel2_3_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(DMA1_Channel2_3_IRQn);
}

static void MX_I2C1_Init(void) {
    __HAL_RCC_I2C1_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_6 | GPIO_PIN_7, .Mode = GPIO_MODE_AF_OD, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF6_I2C1 };
    HAL_GPIO_Init(GPIOB, &g);
    hi2c1.Instance = I2C1;
    hi2c1.Init.Timing = 0x10B17DB5U; /* ~400 kHz @ 64 MHz (verify in CubeMX) */
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    (void)HAL_I2C_Init(&hi2c1);
}

static void MX_USART1_Init(void) {
    __HAL_RCC_USART1_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_9 | GPIO_PIN_10, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF1_USART1 };
    HAL_GPIO_Init(GPIOA, &g);
    huart1.Instance = USART1;
    huart1.Init.BaudRate = 115200U;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    (void)HAL_UART_Init(&huart1);
}

static void MX_USART2_RS485_Init(void) {
    __HAL_RCC_USART2_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_2 | GPIO_PIN_3, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_PULLUP,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF1_USART2 };
    HAL_GPIO_Init(GPIOA, &g);

    hdma_usart2_rx.Instance = DMA1_Channel1;
    hdma_usart2_rx.Init.Request = DMA_REQUEST_USART2_RX;
    hdma_usart2_rx.Init.Direction = DMA_PERIPH_TO_MEMORY;
    hdma_usart2_rx.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_usart2_rx.Init.MemInc = DMA_MINC_ENABLE;
    hdma_usart2_rx.Init.PeriphDataAlignment = DMA_PDATAALIGN_BYTE;
    hdma_usart2_rx.Init.MemDataAlignment = DMA_MDATAALIGN_BYTE;
    hdma_usart2_rx.Init.Mode = DMA_NORMAL;
    hdma_usart2_rx.Init.Priority = DMA_PRIORITY_HIGH;
    (void)HAL_DMA_Init(&hdma_usart2_rx);
    __HAL_LINKDMA(&huart2, hdmarx, hdma_usart2_rx);

    hdma_usart2_tx.Instance = DMA1_Channel2;
    hdma_usart2_tx.Init.Request = DMA_REQUEST_USART2_TX;
    hdma_usart2_tx.Init.Direction = DMA_MEMORY_TO_PERIPH;
    hdma_usart2_tx.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_usart2_tx.Init.MemInc = DMA_MINC_ENABLE;
    hdma_usart2_tx.Init.PeriphDataAlignment = DMA_PDATAALIGN_BYTE;
    hdma_usart2_tx.Init.MemDataAlignment = DMA_MDATAALIGN_BYTE;
    hdma_usart2_tx.Init.Mode = DMA_NORMAL;
    hdma_usart2_tx.Init.Priority = DMA_PRIORITY_MEDIUM;
    (void)HAL_DMA_Init(&hdma_usart2_tx);
    __HAL_LINKDMA(&huart2, hdmatx, hdma_usart2_tx);

    huart2.Instance = USART2;
    huart2.Init.BaudRate = RS485_BAUD;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    (void)HAL_UART_Init(&huart2);
    HAL_NVIC_SetPriority(USART2_LPUART2_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(USART2_LPUART2_IRQn);
}

static void MX_TIM1_Init(void) {
    __HAL_RCC_TIM1_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_8, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_NOPULL,
                           .Speed = GPIO_SPEED_FREQ_VERY_HIGH, .Alternate = GPIO_AF2_TIM1 };
    HAL_GPIO_Init(GPIOA, &g); /* TIM1_CH1 -> PWM_HI */
    g.Pin = GPIO_PIN_13;
    HAL_GPIO_Init(GPIOB, &g); /* TIM1_CH1N -> PWM_LI */

    htim1.Instance = TIM1;
    htim1.Init.Prescaler = 0U;
    htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim1.Init.Period = PWM_TIM1_ARR;
    htim1.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    (void)HAL_TIM_PWM_Init(&htim1);

    TIM_OC_InitTypeDef oc = { .OCMode = TIM_OCMODE_PWM1, .Pulse = 0U,
                              .OCPolarity = TIM_OCPOLARITY_HIGH, .OCNPolarity = TIM_OCNPOLARITY_HIGH,
                              .OCIdleState = TIM_OCIDLESTATE_RESET, .OCNIdleState = TIM_OCNIDLESTATE_RESET };
    (void)HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_1);

    /* ~312 ns hardware shoot-through dead-time (20 ticks @ 64 MHz) */
    TIM_BreakDeadTimeConfigTypeDef bd = { .DeadTime = 20U, .BreakState = TIM_BREAK_DISABLE,
                                          .AutomaticOutput = TIM_AUTOMATICOUTPUT_ENABLE };
    (void)HAL_TIMEx_ConfigBreakDeadTime(&htim1, &bd);
}

static void MX_FDCAN1_Init(void) {
    __HAL_RCC_FDCAN_CLK_ENABLE();
    GPIO_InitTypeDef g = { .Pin = GPIO_PIN_0 | GPIO_PIN_1, .Mode = GPIO_MODE_AF_PP, .Pull = GPIO_NOPULL,
                           .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF3_FDCAN1 };
    HAL_GPIO_Init(GPIOD, &g);

    hfdcan1.Instance = FDCAN1;
    hfdcan1.Init.FrameFormat = FDCAN_FRAME_CLASSIC;
    hfdcan1.Init.Mode = FDCAN_MODE_NORMAL;
    hfdcan1.Init.AutoRetransmission = ENABLE;
    /* 64 MHz / 8 / (1 + 13 + 2) = 500 kbps */
    hfdcan1.Init.NominalPrescaler = 8U;
    hfdcan1.Init.NominalSyncJumpWidth = 1U;
    hfdcan1.Init.NominalTimeSeg1 = 13U;
    hfdcan1.Init.NominalTimeSeg2 = 2U;
    hfdcan1.Init.StdFiltersNbr = 1U;
    (void)HAL_FDCAN_Init(&hfdcan1);

    FDCAN_FilterTypeDef flt = { .IdType = FDCAN_STANDARD_ID, .FilterIndex = 0U,
                                .FilterType = FDCAN_FILTER_RANGE, .FilterConfig = FDCAN_FILTER_TO_RXFIFO0,
                                .FilterID1 = CAN_ID_BMS_STATUS, .FilterID2 = CAN_ID_BMS_CELLS };
    (void)HAL_FDCAN_ConfigFilter(&hfdcan1, &flt);
}

static void MX_IWDG_Init(void) {
    hiwdg.Instance = IWDG;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_64;
    hiwdg.Init.Reload = 1500U; /* ~3 s timeout @ ~32 kHz LSI */
    (void)HAL_IWDG_Init(&hiwdg);
}
#endif /* USE_HAL_DRIVER */
