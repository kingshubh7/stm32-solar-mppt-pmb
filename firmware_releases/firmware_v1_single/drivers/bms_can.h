/**
 * @file bms_can.h
 * @brief Smart LiFePO4 BMS FDCAN1 (500 kbps) frame codec.
 */
#ifndef BMS_CAN_H
#define BMS_CAN_H

#include <stdbool.h>
#include <stdint.h>

/* Standard 11-bit CAN IDs (configurable to match JBD/JK/Daly/Victron-style BMS bridges) */
#define CAN_ID_BMS_STATUS       0x351U
#define CAN_ID_BMS_CELLS        0x352U
#define CAN_ID_PMB_TELEM_1      0x410U  /* VBAT, IBAT, VPV, IPV */
#define CAN_ID_PMB_TELEM_2      0x411U  /* CH1/CH2 mA, states, temp, board rev */

typedef struct {
    bool     valid;
    uint32_t last_rx_ms;
    uint8_t  soc_pct;
    uint16_t pack_mv;
    int16_t  pack_temp_c;
    uint16_t cell_min_mv;
    uint16_t cell_max_mv;
    uint8_t  fault_flags;
} bms_data_t;

void bms_can_parse_frame(bms_data_t *bms, uint32_t can_id, const uint8_t data[8], uint32_t now_ms);
void bms_can_encode_pmb_telem1(uint8_t out[8], uint16_t vbat_mv, int16_t ibat_da, uint16_t vpv_mv, int16_t ipv_da);
void bms_can_encode_pmb_telem2(uint8_t out[8], uint16_t ch1_ma, uint16_t ch2_ma, uint8_t ch_states, int8_t board_temp_c, uint8_t board_rev);

#endif /* BMS_CAN_H */
