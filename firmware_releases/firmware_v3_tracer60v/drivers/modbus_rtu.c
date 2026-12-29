/**
 * @file modbus_rtu.c
 * @brief Lightweight zero-malloc Modbus RTU Slave (FC03/04/06) w/ standard CRC-16.
 */
#include "modbus_rtu.h"

uint16_t modbus_crc16(const uint8_t *buf, size_t len) {
    uint16_t crc = 0xFFFFU;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)buf[i];
        for (int b = 0; b < 8; b++) {
            if (crc & 0x0001U) crc = (crc >> 1) ^ 0xA001U;
            else               crc >>= 1;
        }
    }
    return crc;
}

static size_t append_crc(uint8_t *tx, size_t len) {
    uint16_t c = modbus_crc16(tx, len);
    tx[len]     = (uint8_t)(c & 0xFFU);        /* Modbus CRC low byte first */
    tx[len + 1] = (uint8_t)((c >> 8) & 0xFFU);
    return len + 2;
}

size_t modbus_handle_frame(modbus_slave_t *mb, const uint8_t *rx, size_t rx_len, uint8_t *tx, size_t tx_cap) {
    if (!mb || !rx || !tx || rx_len < 8 || tx_cap < 8) return 0;
    if (rx[0] != mb->slave_addr) return 0;

    uint16_t rx_crc = (uint16_t)rx[rx_len - 2] | ((uint16_t)rx[rx_len - 1] << 8);
    if (modbus_crc16(rx, rx_len - 2) != rx_crc) return 0;

    uint8_t  fc   = rx[1];
    uint16_t addr = ((uint16_t)rx[2] << 8) | rx[3];
    uint16_t val  = ((uint16_t)rx[4] << 8) | rx[5];

    if ((fc == 0x03U || fc == 0x04U) && val >= 1U && addr + val <= MB_REG_COUNT) {
        size_t out_len = 3 + (size_t)val * 2;
        if (out_len + 2 > tx_cap) return 0;
        tx[0] = mb->slave_addr;
        tx[1] = fc;
        tx[2] = (uint8_t)(val * 2);
        for (uint16_t i = 0; i < val; i++) {
            tx[3 + i * 2]     = (uint8_t)(mb->regs[addr + i] >> 8);
            tx[3 + i * 2 + 1] = (uint8_t)(mb->regs[addr + i] & 0xFFU);
        }
        return append_crc(tx, out_len);
    }

    if (fc == 0x06U && addr < MB_REG_COUNT) {
        mb->regs[addr] = val;
        for (int i = 0; i < 6; i++) tx[i] = rx[i];
        return append_crc(tx, 6);
    }

    /* Exception: Illegal Data Address (0x02) */
    tx[0] = mb->slave_addr;
    tx[1] = (uint8_t)(fc | 0x80U);
    tx[2] = 0x02U;
    return append_crc(tx, 3);
}
