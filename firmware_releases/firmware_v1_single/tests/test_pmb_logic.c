#include "board_config.h"
#include "bq25756.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include "telemetry.h"
#include "status_leds.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { uint8_t regs[128][256]; } mock_i2c_t;
static int m_wr(void *c, uint8_t a, uint8_t r, const uint8_t *d, size_t n){ mock_i2c_t *m=c; for(size_t i=0;i<n;i++) m->regs[a][r+i]=d[i]; return 0; }
static int m_rd(void *c, uint8_t a, uint8_t r, uint8_t *d, size_t n){ mock_i2c_t *m=c; for(size_t i=0;i<n;i++) d[i]=m->regs[a][r+i]; return 0; }

int main(void) {
    assert(BOARD_LOAD_CHANNELS == 1U && BOARD_CELL_COUNT == 8U);
    assert(bq25756_vbat_mv_to_vfb_reg(28800U, 19.0f) == 758U);
    mock_i2c_t mock = {0}; mock.regs[0x40][INA228_REG_MFG_ID]=0x54; mock.regs[0x40][INA228_REG_MFG_ID+1]=0x49;
    pmb_i2c_bus_t bus = { &mock, m_wr, m_rd };
    bq25756_t chg; assert(bq25756_init(&chg, &bus, 0x6BU, 19.0f, 28800U, 10000U, 15000U) == PMB_OK);
    ina228_t ina;  assert(ina228_init(&ina, &bus, 0x40U, 0.002f, 20.0f, true) == PMB_OK);
    load_cfg_t cfg = { 22000U, 24000U, 5U, 10000U, 5000U, 3U };
    load_ch_t lc; load_ch_init(&lc, &cfg, true);
    assert(load_ch_update(&lc, 0, 25600U, 60U, false, 3000U) == true);
    assert(load_ch_update(&lc, 1000, 21500U, 4U, false, 0U) == false);
    led_inputs_t li = { .pv_present=true, .chg_mppt_bulk=true, .bat_ok=true, .load_lvd=true };
    led_bank_t lo = {0}; status_leds_eval(&li, &lo);
    assert(lo.chg == LED_PAT_SLOW_1HZ && lo.alarm == LED_PAT_SLOW_1HZ && lo.fault == LED_PAT_OFF);
    printf("v1.0 STANDALONE TESTS PASSED (%s)\n", BOARD_NAME);
    return 0;
}
