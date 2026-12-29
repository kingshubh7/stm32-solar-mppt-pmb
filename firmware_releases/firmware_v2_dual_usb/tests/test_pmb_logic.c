#include "board_config.h"
#include "bq25756.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include "telemetry.h"
#include "status_leds.h"
#include <assert.h>
#include <stdio.h>

typedef struct { uint8_t regs[128][256]; } mock_i2c_t;
static int m_wr(void *c, uint8_t a, uint8_t r, const uint8_t *d, size_t n){ mock_i2c_t *m=c; for(size_t i=0;i<n;i++) m->regs[a][r+i]=d[i]; return 0; }
static int m_rd(void *c, uint8_t a, uint8_t r, uint8_t *d, size_t n){ mock_i2c_t *m=c; for(size_t i=0;i<n;i++) d[i]=m->regs[a][r+i]; return 0; }

int main(void) {
    assert(BOARD_LOAD_CHANNELS == 2U && BOARD_HAS_USB_FS == 1 && BOARD_HAS_ESP32_UART2 == 1);
    mock_i2c_t mock = {0};
    mock.regs[0x40][INA228_REG_MFG_ID]=0x54; mock.regs[0x40][INA228_REG_MFG_ID+1]=0x49;
    mock.regs[0x41][INA228_REG_MFG_ID]=0x54; mock.regs[0x41][INA228_REG_MFG_ID+1]=0x49;
    pmb_i2c_bus_t bus = { &mock, m_wr, m_rd };
    ina228_t ch1, ch2;
    assert(ina228_init(&ch1, &bus, 0x40U, 0.002f, 20.0f, true) == PMB_OK);
    assert(ina228_init(&ch2, &bus, 0x41U, 0.002f, 20.0f, true) == PMB_OK);
    load_cfg_t c2 = { LOAD_CH2_UVCO_MV, LOAD_CH2_RECONNECT_MV, LOAD_CH2_SHED_SOC_PCT, 10000U, 5000U, 3U };
    load_ch_t l2; load_ch_init(&l2, &c2, true);
    assert(load_ch_update(&l2, 0, 26000U, 55U, false, 2000U) == true);
    assert(load_ch_update(&l2, 500, 25000U, 20U, false, 2000U) == false && l2.state == LOAD_STATE_SHED_SOC);
    led_inputs_t li = { .pv_present=true, .chg_cv_float=true, .bat_ok=true, .ch2_shed=true };
    led_bank_t lo = {0}; status_leds_eval(&li, &lo);
    assert(lo.chg == LED_PAT_SOLID && lo.alert == LED_PAT_SLOW_1HZ && lo.load2 == LED_PAT_SLOW_1HZ);
    printf("v2.0 STANDALONE TESTS PASSED (%s)\n", BOARD_NAME);
    return 0;
}
