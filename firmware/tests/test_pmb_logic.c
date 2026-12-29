/**
 * @file test_pmb_logic.c
 * @brief Host-runnable unit tests for BQ25756, INA228, load_mgr, bms_can, and telemetry.
 */
#include "board_config.h"
#include "bq25756.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include "telemetry.h"
#include "bat_profile.h"
#include "mppt_ctrl.h"
#include "modbus_rtu.h"
#include "status_leds.h"
#include "soc_pack.h"
#include "rs485_dma.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

/* Simple 256-byte mock I2C register bank per 7-bit address */
typedef struct {
    uint8_t regs[128][256];
} mock_i2c_t;

static int mock_wr(void *ctx, uint8_t addr7, uint8_t reg, const uint8_t *data, size_t len) {
    mock_i2c_t *m = (mock_i2c_t *)ctx;
    for (size_t i = 0; i < len; i++) m->regs[addr7][reg + i] = data[i];
    return 0;
}

static int mock_rd(void *ctx, uint8_t addr7, uint8_t reg, uint8_t *data, size_t len) {
    mock_i2c_t *m = (mock_i2c_t *)ctx;
    for (size_t i = 0; i < len; i++) data[i] = m->regs[addr7][reg + i];
    return 0;
}

static void test_bq25756(void) {
    /* 180k/10k divider -> ratio 19.0x: 28800 mV -> 1515.8 mV FB -> reg 758 */
    uint16_t vfb = bq25756_vbat_mv_to_vfb_reg(28800U, 19.0f);
    assert(vfb == 758U);
    assert(bq25756_vbat_mv_to_vfb_reg(1000U, 19.0f) == 752U);   /* clamp low 1504 mV */
    assert(bq25756_vbat_mv_to_vfb_reg(40000U, 19.0f) == 783U);  /* clamp high 1566 mV */
    assert(bq25756_ma_to_ichg_reg(10000U) == (200U << 2));
    assert(bq25756_ma_to_iin_reg(15000U) == (300U << 2));

    mock_i2c_t mock = {0};
    pmb_i2c_bus_t bus = { .ctx = &mock, .write_reg = mock_wr, .read_reg = mock_rd };
    bq25756_t dev;
    assert(bq25756_init(&dev, &bus, BQ25756_I2C_ADDR_7BIT, 19.0f, 28800U, 10000U, 15000U) == PMB_OK);
    assert((mock.regs[0x6B][BQ_REG_ADC_CTRL] & BQ_ADC_CTRL_EN_ADC) != 0);
    assert((mock.regs[0x6B][BQ_REG_MPPT_CTRL] & BQ_MPPT_CTRL_EN_MPPT) != 0);
    assert(bq25756_enable_charge(&dev, true) == PMB_OK);
    assert((mock.regs[0x6B][BQ_REG_CHG_CTRL] & BQ_CHG_CTRL_EN_CHG) != 0);

    /* Simulate 26.0 V battery (13000 * 2 mV), 34.0 V PV (17000 * 2 mV), PG=1 */
    mock.regs[0x6B][BQ_REG_STATUS_1] = (1U << 3) | 0x03U;
    mock.regs[0x6B][BQ_REG_VAC_ADC]  = 17000 & 0xFF; mock.regs[0x6B][BQ_REG_VAC_ADC + 1] = 17000 >> 8;
    mock.regs[0x6B][BQ_REG_VBAT_ADC] = 13000 & 0xFF; mock.regs[0x6B][BQ_REG_VBAT_ADC + 1] = 13000 >> 8;
    bq25756_telem_t t;
    assert(bq25756_read_telemetry(&dev, &t) == PMB_OK);
    assert(t.pg_ok && t.chg_phase == 3 && t.vac_mv == 34000U && t.vbat_mv == 26000U);
}

static void test_ina228(void) {
    assert(ina228_sign_extend_20(0xFFFFFFU) == -1);
    assert(ina228_sign_extend_20(0x800000U) == -524288);
    assert(ina228_sign_extend_40(0xFFFFFFFFFFULL) == -1);

    mock_i2c_t mock = {0};
    mock.regs[0x40][INA228_REG_MFG_ID] = 0x54;
    mock.regs[0x40][INA228_REG_MFG_ID + 1] = 0x49;
    pmb_i2c_bus_t bus = { .ctx = &mock, .write_reg = mock_wr, .read_reg = mock_rd };
    ina228_t dev;
    assert(ina228_init(&dev, &bus, 0x40U, 0.002f, 20.0f, true) == PMB_OK);

    /* Inject 25.600 V bus = 25.6 / 195.3125e-6 = 131072 (<< 4 for 24-bit frame) */
    uint32_t vraw24 = (131072U << 4);
    mock.regs[0x40][INA228_REG_VBUS]     = (uint8_t)(vraw24 >> 16);
    mock.regs[0x40][INA228_REG_VBUS + 1] = (uint8_t)(vraw24 >> 8);
    mock.regs[0x40][INA228_REG_VBUS + 2] = (uint8_t)(vraw24);
    /* Inject 5.0 A current = 5.0 / (20/524288) = 131072 (<< 4) */
    mock.regs[0x40][INA228_REG_CURRENT]     = (uint8_t)(vraw24 >> 16);
    mock.regs[0x40][INA228_REG_CURRENT + 1] = (uint8_t)(vraw24 >> 8);
    mock.regs[0x40][INA228_REG_CURRENT + 2] = (uint8_t)(vraw24);
    ina228_reading_t r;
    assert(ina228_read(&dev, &r) == PMB_OK);
    assert(fabsf(r.vbus_v - 25.6f) < 0.01f);
    assert(fabsf(r.current_a - 5.0f) < 0.01f);

    /* Bad Mfg ID must return PMB_ERR_DEVICE */
    ina228_t bad;
    assert(ina228_init(&bad, &bus, 0x41U, 0.002f, 20.0f, true) == PMB_ERR_DEVICE);
}

static void test_load_mgr(void) {
    load_cfg_t aux_cfg = { 24000U, 25600U, 25U, 10000U, 5000U, 2U };
    load_ch_t ch;
    load_ch_init(&ch, &aux_cfg, true);

    assert(load_ch_update(&ch, 0, 26000U, 60U, false, 4000U) == true);
    /* SoC drops below 25% -> sheds aux load */
    assert(load_ch_update(&ch, 1000, 25200U, 20U, false, 4000U) == false);
    assert(ch.state == LOAD_STATE_SHED_SOC);
    /* Needs +10% hysteresis (35%) AND reconnect_mv (25600) */
    assert(load_ch_update(&ch, 2000, 25800U, 30U, false, 0U) == false);
    assert(load_ch_update(&ch, 3000, 25800U, 36U, false, 0U) == true);
    assert(ch.state == LOAD_STATE_ON);

    /* 3 OCP faults -> retry, retry, LOCKOUT */
    assert(load_ch_update(&ch, 4000, 26000U, 60U, true, 12000U) == false);
    assert(ch.state == LOAD_STATE_TRIPPED_OCP);
    assert(load_ch_update(&ch, 9500, 26000U, 60U, false, 0U) == true);
    assert(load_ch_update(&ch, 10000, 26000U, 60U, true, 12000U) == false);
    assert(load_ch_update(&ch, 16000, 26000U, 60U, false, 0U) == true);
    assert(load_ch_update(&ch, 17000, 26000U, 60U, true, 12000U) == false);
    assert(ch.state == LOAD_STATE_LOCKED_OUT);
    assert(load_ch_update(&ch, 99999, 28000U, 99U, false, 0U) == false);
    load_ch_clear_fault(&ch);
    assert(ch.state == LOAD_STATE_ON);
}

static void test_can_and_cli(void) {
    uint8_t f1[8];
    bms_can_encode_pmb_telem1(f1, 25600U, -45, 32400U, 72);
    assert(((uint16_t)f1[0] | ((uint16_t)f1[1] << 8)) == 25600U);

    bms_data_t bms = {0};
    uint8_t rx[8] = { 0x00, 0x64, 78, 0, 28, 0, 0x00, 0 }; /* 25600 mV, 78% SoC, 28 C */
    bms_can_parse_frame(&bms, CAN_ID_BMS_STATUS, rx, 1234U);
    assert(bms.valid && bms.pack_mv == 25600U && bms.soc_pct == 78U && bms.pack_temp_c == 28);

    cli_cmd_t c1 = telemetry_parse_cmd("load 2 off\r\n");
    assert(c1.type == CLI_CMD_LOAD_SET && c1.arg0 == 2 && c1.arg1 == 0);
    cli_cmd_t c2 = telemetry_parse_cmd("cv 28800");
    assert(c2.type == CLI_CMD_SET_CV_MV && c2.arg0 == 28800);

    pmb_snapshot_t snap = {0};
    snap.board_name = BOARD_NAME;
    snap.num_loads = BOARD_LOAD_CHANNELS;
    snap.chg.vac_mv = 34000U; snap.chg.vbat_mv = 25600U;
    snap.bms = bms; snap.load_state[0] = LOAD_STATE_ON; snap.load_state[1] = LOAD_STATE_SHED_SOC;
    char out[320];
    int len = telemetry_format_json(out, sizeof(out), &snap);
    assert(len > 20 && strstr(out, BOARD_NAME) != NULL);
}

static void test_tracer_modules(void) {
    /* Battery profiles & temp comp */
    assert(bat_auto_detect_nom_v(12800U) == 12U);
    assert(bat_auto_detect_nom_v(25600U) == 24U);
    bat_profile_t sla24 = bat_profile_get(BAT_TYPE_SEALED, 24U);
    assert(sla24.boost_mv == 28800U && sla24.float_mv == 27600U && sla24.lvd_mv == 22200U);
    assert(bat_temp_compensated_mv(&sla24, 28800U, 15) == 29160U); /* -10 C -> +360 mV */
    bat_profile_t lfp8 = bat_profile_get(BAT_TYPE_LIFEPO4_8S, 24U);
    assert(!bat_charge_temp_allowed(&lfp8, 0));   /* 0 C cutout! */
    assert(bat_charge_temp_allowed(&lfp8, 25));
    assert(bat_temp_compensated_mv(&lfp8, 28800U, 10) == 28800U); /* no temp comp for Li */

    /* Direct buck MPPT + BMS wake + temp cut */
    mppt_ctrl_t mp;
    mppt_init(&mp, 0.1f, 0.92f, 0.01f);
    float d_cut = mppt_step(&mp, true, false, true, 40000U, 3000, 25600U, 4000, 28800U, 10000U);
    assert(d_cut == 0.0f && mp.mode == MPPT_MODE_TEMP_CUT);
    float d_wake = mppt_step(&mp, true, true, true, 40000U, 100, 1000U, 0, 28800U, 10000U);
    assert(d_wake > 0.0f && mp.mode == MPPT_MODE_BMS_WAKE);
    float d_trk1 = mppt_step(&mp, true, true, true, 40000U, 3000, 25600U, 4500, 28800U, 10000U);
    assert(mp.mode == MPPT_MODE_TRACK && d_trk1 > 0.1f);
    (void)mppt_step(&mp, true, true, true, 40000U, 3000, 29100U, 4500, 28800U, 10000U);
    assert(mp.mode == MPPT_MODE_CV_LIMIT);

    /* Modbus RTU CRC-16 + FC03 read + FC06 write */
    modbus_slave_t mb = {0};
    mb.slave_addr = 1;
    mb.regs[MB_REG_PV_VOLT_CV] = 3650U; /* 36.50 V */
    mb.regs[MB_REG_BAT_VOLT_CV] = 2560U; /* 25.60 V */
    uint8_t req[8] = { 1, 0x03, 0x00, 0x00, 0x00, 0x03, 0, 0 };
    uint16_t crc = modbus_crc16(req, 6);
    req[6] = (uint8_t)(crc & 0xFFU); req[7] = (uint8_t)(crc >> 8);
    uint8_t tx[32];
    size_t n = modbus_handle_frame(&mb, req, 8, tx, sizeof(tx));
    assert(n == 11 && tx[0] == 1 && tx[1] == 0x03 && tx[2] == 6);
    assert((((uint16_t)tx[3] << 8) | tx[4]) == 3650U);
    uint8_t wreq[8] = { 1, 0x06, 0x00, MB_REG_LOAD_EN, 0x00, 0x01, 0, 0 };
    crc = modbus_crc16(wreq, 6);
    wreq[6] = (uint8_t)(crc & 0xFFU); wreq[7] = (uint8_t)(crc >> 8);
    assert(modbus_handle_frame(&mb, wreq, 8, tx, sizeof(tx)) == 8);
    assert(mb.regs[MB_REG_LOAD_EN] == 1U);
}

static void test_status_leds(void) {
    led_inputs_t in = {0};
    led_bank_t out = {0};

    /* Normal MPPT bulk charge */
    in.pv_present = true; in.chg_mppt_bulk = true; in.bat_ok = true; in.load1_on = true;
    status_leds_eval(&in, &out);
    assert(out.chg == LED_PAT_SLOW_1HZ && out.bat == LED_PAT_SOLID && out.load1 == LED_PAT_SOLID);
    assert(out.alert == LED_PAT_OFF && out.alarm == LED_PAT_OFF && out.fault == LED_PAT_OFF);
    assert(status_led_active(LED_PAT_SLOW_1HZ, 100U) && !status_led_active(LED_PAT_SLOW_1HZ, 700U));

    /* CV/Float + CH2 shed alert */
    in.chg_mppt_bulk = false; in.chg_cv_float = true; in.ch2_shed = true;
    status_leds_eval(&in, &out);
    assert(out.chg == LED_PAT_SOLID && out.alert == LED_PAT_SLOW_1HZ && out.load2 == LED_PAT_SLOW_1HZ);

    /* LVD alarm + double-flash I2C fault */
    in.load_lvd = true; in.i2c_fault = true;
    status_leds_eval(&in, &out);
    assert(out.bat == LED_PAT_OFF && out.alarm == LED_PAT_SLOW_1HZ && out.fault == LED_PAT_DOUBLE);
    assert(status_led_active(LED_PAT_DOUBLE, 50U) && !status_led_active(LED_PAT_DOUBLE, 150U) && status_led_active(LED_PAT_DOUBLE, 260U));

    /* PV cold over-voltage danger -> red fast 4 Hz */
    in.pv_ov_danger = true;
    status_leds_eval(&in, &out);
    assert(out.fault == LED_PAT_FAST_4HZ);
    assert(status_led_active(LED_PAT_FAST_4HZ, 20U) && !status_led_active(LED_PAT_FAST_4HZ, 200U));
}

static void test_soc_pack(void) {
    /* Auto 0.5C charge limits capped at 10A hardware max */
    assert(soc_pack_calc_0p5c_ma(PACK_CAP_6AH)  == 3000U);
    assert(soc_pack_calc_0p5c_ma(PACK_CAP_12AH) == 6000U);
    assert(soc_pack_calc_0p5c_ma(PACK_CAP_18AH) == 9000U);
    assert(soc_pack_calc_0p5c_ma(PACK_CAP_24AH) == 10000U);

    soc_pack_t sp;
    soc_pack_init(&sp, PACK_CAP_12AH, 25600U, 15U, 25U); /* ~25% OCV seed at 3.20V/cell */
    assert(sp.max_chg_ma == 6000U && sp.capacity_ah == 12U);
    /* Discharge 6A for 1 hour -> -50% -> clamps to 0% & turns load OFF */
    assert(soc_pack_update(&sp, -6000, 3600000U, 22400U) == false && sp.soc_pct == 0U);
    /* Switch pack to 6Ah (3A 0.5C) and charge 3A for 1 hour -> +50% -> load ON */
    soc_pack_set_capacity(&sp, PACK_CAP_6AH);
    assert(sp.max_chg_ma == 3000U);
    assert(soc_pack_update(&sp, 3000, 3600000U, 26000U) == true && sp.soc_pct == 50U);
}

typedef struct { bool de; uint32_t rx_arm; uint32_t tx_cnt; uint16_t last_tx_len; } mock_rs_t;
static void m_rs_de(void *c, bool en){ ((mock_rs_t *)c)->de = en; }
static int  m_rs_rx(void *c, uint8_t *b, uint16_t n){ (void)b; (void)n; ((mock_rs_t *)c)->rx_arm++; return 0; }
static int  m_rs_tx(void *c, const uint8_t *b, uint16_t n){ (void)b; ((mock_rs_t *)c)->tx_cnt++; ((mock_rs_t *)c)->last_tx_len = n; return 0; }

static void test_rs485_dma(void) {
    mock_rs_t mr = {0};
    modbus_slave_t mb = { .slave_addr = 1U };
    mb.regs[MB_REG_PACK_AH] = 12U;
    rs485_hw_ops_t ops = { m_rs_de, m_rs_rx, m_rs_tx, &mr };
    rs485_dma_t rs;
    rs485_dma_init(&rs, &mb, &ops);
    assert(!mr.de && mr.rx_arm == 1U);

    /* Inject FC06 write MB_REG_PACK_AH = 18 Ah */
    uint8_t wreq[8] = { 1U, 0x06U, 0x00U, MB_REG_PACK_AH, 0x00U, 18U, 0U, 0U };
    uint16_t crc = modbus_crc16(wreq, 6U);
    wreq[6] = (uint8_t)(crc & 0xFFU); wreq[7] = (uint8_t)(crc >> 8);
    memcpy(rs.rx_buf, wreq, 8U);
    rs485_dma_on_rx_idle(&rs, 8U);
    assert(rs485_dma_poll(&rs) == true);
    assert(mr.de && mr.tx_cnt == 1U && mr.last_tx_len == 8U && mb.regs[MB_REG_PACK_AH] == 18U);
    rs485_dma_on_tx_cplt(&rs);
    assert(!mr.de && mr.rx_arm == 2U && rs.frames_ok == 1U);
    /* Error recovery returns cleanly to RX */
    rs485_dma_on_error(&rs);
    assert(!mr.de && mr.rx_arm == 3U && rs.frames_err == 1U);
}

int main(void) {
    test_bq25756();
    test_ina228();
    test_load_mgr();
    test_can_and_cli();
    test_tracer_modules();
    test_status_leds();
    test_soc_pack();
    test_rs485_dma();
    printf("ALL UNIT TESTS PASSED for %s (%uS, %u load ch)\n",
           BOARD_NAME, (unsigned)BOARD_CELL_COUNT, (unsigned)BOARD_LOAD_CHANNELS);
    return 0;
}
