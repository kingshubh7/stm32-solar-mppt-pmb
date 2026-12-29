/**
 * @file ina228.h
 * @brief TI INA228 85 V, 20-bit I2C Power, Energy (Wh) & Charge (Ah) Monitor.
 */
#ifndef INA228_H
#define INA228_H

#include "i2c_bus.h"
#include <stdbool.h>
#include <stdint.h>

/* Verified INA228 register addresses */
#define INA228_REG_CONFIG       0x00U  /* 16-bit */
#define INA228_REG_ADC_CONFIG   0x01U  /* 16-bit */
#define INA228_REG_SHUNT_CAL    0x02U  /* 16-bit */
#define INA228_REG_VSHUNT       0x04U  /* 24-bit (top 20 bits signed) */
#define INA228_REG_VBUS         0x05U  /* 24-bit (top 20 bits signed, 195.3125 uV/LSB) */
#define INA228_REG_DIETEMP      0x06U  /* 16-bit signed (7.8125 mC/LSB) */
#define INA228_REG_CURRENT      0x07U  /* 24-bit (top 20 bits signed) */
#define INA228_REG_POWER        0x08U  /* 24-bit unsigned (3.2 * CURRENT_LSB W/LSB) */
#define INA228_REG_ENERGY       0x09U  /* 40-bit unsigned (16 * 3.2 * CURRENT_LSB J/LSB) */
#define INA228_REG_CHARGE       0x0AU  /* 40-bit signed (CURRENT_LSB C/LSB) */
#define INA228_REG_DIAG_ALRT    0x0BU  /* 16-bit */
#define INA228_REG_MFG_ID       0x3EU  /* Expect 0x5449 ("TI") */

#define INA228_MFG_ID_TI        0x5449U
#define INA228_CFG_RST          (1U << 15)
#define INA228_CFG_RSTACC       (1U << 14)
#define INA228_CFG_ADCRANGE_40  (1U << 4)  /* 1 = +-40.96 mV, 0 = +-163.84 mV */

typedef struct {
    const pmb_i2c_bus_t *bus;
    uint8_t addr7;
    float r_shunt_ohm;
    float current_lsb_a;
    bool adc_range_40mv;
} ina228_t;

typedef struct {
    float vbus_v;
    float current_a;
    float power_w;
    double energy_wh;
    double charge_ah;
    float die_temp_c;
} ina228_reading_t;

/* Pure math helpers */
uint16_t ina228_calc_shunt_cal(float r_shunt_ohm, float current_lsb_a, bool adc_range_40mv);
int32_t  ina228_sign_extend_20(uint32_t raw24);
int64_t  ina228_sign_extend_40(uint64_t raw40);

pmb_status_t ina228_init(ina228_t *dev, const pmb_i2c_bus_t *bus, uint8_t addr7,
                         float r_shunt_ohm, float max_current_a, bool adc_range_40mv);
pmb_status_t ina228_read(ina228_t *dev, ina228_reading_t *out);
pmb_status_t ina228_reset_accum(ina228_t *dev);

#endif /* INA228_H */
