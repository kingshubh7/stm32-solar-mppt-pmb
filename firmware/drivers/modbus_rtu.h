/**
 * @file modbus_rtu.h
 * @brief RS485 Modbus RTU Slave (CRC-16/MODBUS, FC 0x03/0x04 read, FC 0x06 write)
 *        for Tracer2606BP-style COM port.
 */
#ifndef MODBUS_RTU_H
#define MODBUS_RTU_H

#include <stddef.h>
#include <stdint.h>

/* Holding / Input Register map (16-bit big-endian Modbus registers) */
#define MB_REG_PV_VOLT_CV      0x0000U /* PV voltage in 10 mV (x100 V) */
#define MB_REG_PV_CURR_CA      0x0001U /* PV current in 10 mA (x100 A) */
#define MB_REG_BAT_VOLT_CV     0x0002U
#define MB_REG_BAT_CURR_CA     0x0003U
#define MB_REG_LOAD_VOLT_CV    0x0004U
#define MB_REG_LOAD_CURR_CA    0x0005U
#define MB_REG_BAT_SOC_PCT     0x0006U
#define MB_REG_BAT_TEMP_C      0x0007U /* signed int16 */
#define MB_REG_LED_STATUS      0x0008U /* bit0=CHG,1=BAT,2=LOAD,3=ALERT,4=ALARM,5=FAULT */
#define MB_REG_MODE_CODE       0x0009U /* mppt_mode_t enum */
#define MB_REG_CHG_LIM_MA      0x000AU /* active 0.5C charge limit in mA */
#define MB_REG_LOAD_EN         0x0010U /* RW: 0=OFF, 1=ON */
#define MB_REG_BAT_CHEM        0x0011U /* RW: bat_chem_t enum */
#define MB_REG_PACK_AH         0x0012U /* RW: 6 / 12 / 18 / 24 Ah (auto 0.5C) */
#define MB_REG_SOC_OFF_PCT     0x0013U /* RW: Load OFF SoC % (5..80) */
#define MB_REG_SOC_ON_PCT      0x0014U /* RW: Load ON SoC % hysteresis (10..95) */
#define MB_REG_COUNT           0x0020U

typedef struct {
    uint8_t  slave_addr;
    uint16_t regs[MB_REG_COUNT];
} modbus_slave_t;

uint16_t modbus_crc16(const uint8_t *buf, size_t len);
size_t   modbus_handle_frame(modbus_slave_t *mb, const uint8_t *rx, size_t rx_len, uint8_t *tx, size_t tx_cap);

#endif /* MODBUS_RTU_H */
