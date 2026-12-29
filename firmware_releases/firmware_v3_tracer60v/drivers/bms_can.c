/**
 * @file bms_can.c
 * @brief Smart LiFePO4 BMS CAN codec (little-endian payloads).
 */
#include "bms_can.h"

static uint16_t rd_u16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }
static int16_t  rd_i16(const uint8_t *p) { return (int16_t)rd_u16(p); }
static void     wr_u16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v & 0xFFU); p[1] = (uint8_t)(v >> 8); }

void bms_can_parse_frame(bms_data_t *bms, uint32_t can_id, const uint8_t data[8], uint32_t now_ms) {
    if (!bms || !data) return;
    if (can_id == CAN_ID_BMS_STATUS) {
        bms->pack_mv     = rd_u16(&data[0]);
        bms->soc_pct     = (data[2] <= 100U) ? data[2] : 100U;
        bms->pack_temp_c = rd_i16(&data[4]);
        bms->fault_flags = data[6];
        bms->last_rx_ms  = now_ms;
        bms->valid       = true;
    } else if (can_id == CAN_ID_BMS_CELLS) {
        bms->cell_min_mv = rd_u16(&data[0]);
        bms->cell_max_mv = rd_u16(&data[2]);
        bms->last_rx_ms  = now_ms;
    }
}

void bms_can_encode_pmb_telem1(uint8_t out[8], uint16_t vbat_mv, int16_t ibat_da, uint16_t vpv_mv, int16_t ipv_da) {
    wr_u16(&out[0], vbat_mv);
    wr_u16(&out[2], (uint16_t)ibat_da);
    wr_u16(&out[4], vpv_mv);
    wr_u16(&out[6], (uint16_t)ipv_da);
}

void bms_can_encode_pmb_telem2(uint8_t out[8], uint16_t ch1_ma, uint16_t ch2_ma, uint8_t ch_states, int8_t board_temp_c, uint8_t board_rev) {
    wr_u16(&out[0], ch1_ma);
    wr_u16(&out[2], ch2_ma);
    out[4] = ch_states;
    out[5] = (uint8_t)board_temp_c;
    out[6] = board_rev;
    out[7] = 0x5AU; /* frame tag */
}
