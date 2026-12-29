#include "board_config.h"
#include "mppt_ctrl.h"
#include "bat_profile.h"
#include "modbus_rtu.h"
#include "rs485_dma.h"
#include "ina228.h"
#include "load_mgr.h"
#include "status_leds.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { bool de; uint32_t rx_arm; uint32_t tx_cnt; uint16_t last_tx_len; } mock_rs_t;
static void m_rs_de(void *c, bool en){ ((mock_rs_t *)c)->de = en; }
static int  m_rs_rx(void *c, uint8_t *b, uint16_t n){ (void)b; (void)n; ((mock_rs_t *)c)->rx_arm++; return 0; }
static int  m_rs_tx(void *c, const uint8_t *b, uint16_t n){ (void)b; ((mock_rs_t *)c)->tx_cnt++; ((mock_rs_t *)c)->last_tx_len = n; return 0; }

int main(void) {
    assert(PV_VOC_MAX_MV == 60000U);
    bat_profile_t lfp = bat_profile_get(BAT_TYPE_LIFEPO4_8S, 24U);
    assert(!bat_charge_temp_allowed(&lfp, 0) && bat_charge_temp_allowed(&lfp, 25));
    mppt_ctrl_t mp; mppt_init(&mp, 0.1f, 0.92f, 0.01f);
    assert(mppt_step(&mp, true, true, true, 40000U, 3000, 25600U, 4500, 28800U, 10000U) > 0.1f);
    assert(mp.mode == MPPT_MODE_TRACK);
    modbus_slave_t mb = { .slave_addr = 1 };
    mb.regs[MB_REG_PV_VOLT_CV] = 4500U;
    uint8_t req[8] = {1, 0x03, 0, 0, 0, 1, 0, 0}, tx[32];
    uint16_t crc = modbus_crc16(req, 6); req[6]=crc&0xFF; req[7]=crc>>8;
    assert(modbus_handle_frame(&mb, req, 8, tx, sizeof(tx)) == 7);
    led_inputs_t li = { .pv_present=true, .chg_mppt_bulk=true, .pv_ov_danger=true };
    led_bank_t lo = {0}; status_leds_eval(&li, &lo);
    assert(lo.chg == LED_PAT_SLOW_1HZ && lo.fault == LED_PAT_FAST_4HZ);

    /* RS485 UART+DE DMA turnaround test */
    mock_rs_t mr = {0};
    mb.regs[MB_REG_PACK_AH] = 12U;
    rs485_hw_ops_t ops = { m_rs_de, m_rs_rx, m_rs_tx, &mr };
    rs485_dma_t rs;
    rs485_dma_init(&rs, &mb, &ops);
    assert(!mr.de && mr.rx_arm == 1U);
    uint8_t wreq[8] = { 1U, 0x06U, 0x00U, MB_REG_PACK_AH, 0x00U, 18U, 0U, 0U };
    uint16_t wcrc = modbus_crc16(wreq, 6U);
    wreq[6] = (uint8_t)(wcrc & 0xFFU); wreq[7] = (uint8_t)(wcrc >> 8);
    memcpy(rs.rx_buf, wreq, 8U);
    rs485_dma_on_rx_idle(&rs, 8U);
    assert(rs485_dma_poll(&rs) == true);
    assert(mr.de && mr.tx_cnt == 1U && mr.last_tx_len == 8U && mb.regs[MB_REG_PACK_AH] == 18U);
    rs485_dma_on_tx_cplt(&rs);
    assert(!mr.de && mr.rx_arm == 2U && rs.frames_ok == 1U);
    rs485_dma_on_error(&rs);
    assert(!mr.de && mr.rx_arm == 3U && rs.frames_err == 1U);

    printf("v3.0 STANDALONE TESTS PASSED (%s)\n", BOARD_NAME);
    return 0;
}
