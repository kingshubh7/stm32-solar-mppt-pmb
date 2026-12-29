/**
 * @file ina228.c
 * @brief TI INA228 20-bit I2C power, energy & Coulomb counter driver (big-endian regs).
 */
#include "ina228.h"

static pmb_status_t wr16_be(const ina228_t *d, uint8_t reg, uint16_t v) {
    uint8_t b[2] = { (uint8_t)(v >> 8), (uint8_t)(v & 0xFFU) };
    return (d->bus->write_reg(d->bus->ctx, d->addr7, reg, b, 2) == 0) ? PMB_OK : PMB_ERR_IO;
}

static pmb_status_t rd16_be(const ina228_t *d, uint8_t reg, uint16_t *v) {
    uint8_t b[2] = {0, 0};
    if (d->bus->read_reg(d->bus->ctx, d->addr7, reg, b, 2) != 0) return PMB_ERR_IO;
    *v = ((uint16_t)b[0] << 8) | b[1];
    return PMB_OK;
}

static pmb_status_t rd24_be(const ina228_t *d, uint8_t reg, uint32_t *v) {
    uint8_t b[3] = {0, 0, 0};
    if (d->bus->read_reg(d->bus->ctx, d->addr7, reg, b, 3) != 0) return PMB_ERR_IO;
    *v = ((uint32_t)b[0] << 16) | ((uint32_t)b[1] << 8) | b[2];
    return PMB_OK;
}

static pmb_status_t rd40_be(const ina228_t *d, uint8_t reg, uint64_t *v) {
    uint8_t b[5] = {0, 0, 0, 0, 0};
    if (d->bus->read_reg(d->bus->ctx, d->addr7, reg, b, 5) != 0) return PMB_ERR_IO;
    *v = ((uint64_t)b[0] << 32) | ((uint64_t)b[1] << 24) |
         ((uint64_t)b[2] << 16) | ((uint64_t)b[3] << 8) | b[4];
    return PMB_OK;
}

uint16_t ina228_calc_shunt_cal(float r_shunt_ohm, float current_lsb_a, bool adc_range_40mv) {
    double cal = 13107.2e6 * (double)current_lsb_a * (double)r_shunt_ohm;
    if (adc_range_40mv) cal *= 4.0;
    if (cal > 32767.0) cal = 32767.0;
    if (cal < 1.0) cal = 1.0;
    return (uint16_t)(cal + 0.5);
}

int32_t ina228_sign_extend_20(uint32_t raw24) {
    int32_t s = (int32_t)(raw24 >> 4);
    if (s & 0x80000) s |= (int32_t)0xFFF00000;
    return s;
}

int64_t ina228_sign_extend_40(uint64_t raw40) {
    if (raw40 & (1ULL << 39)) raw40 |= 0xFFFFFF0000000000ULL;
    return (int64_t)raw40;
}

pmb_status_t ina228_init(ina228_t *dev, const pmb_i2c_bus_t *bus, uint8_t addr7,
                         float r_shunt_ohm, float max_current_a, bool adc_range_40mv) {
    if (!dev || !bus || !bus->write_reg || !bus->read_reg || r_shunt_ohm <= 0.0f) return PMB_ERR_PARAM;
    dev->bus = bus;
    dev->addr7 = addr7;
    dev->r_shunt_ohm = r_shunt_ohm;
    dev->current_lsb_a = max_current_a / 524288.0f; /* 2^19 */
    dev->adc_range_40mv = adc_range_40mv;

    uint16_t mfg = 0;
    if (rd16_be(dev, INA228_REG_MFG_ID, &mfg) != PMB_OK) return PMB_ERR_IO;
    if (mfg != INA228_MFG_ID_TI) return PMB_ERR_DEVICE;

    uint16_t cfg = adc_range_40mv ? INA228_CFG_ADCRANGE_40 : 0U;
    if (wr16_be(dev, INA228_REG_CONFIG, cfg) != PMB_OK) return PMB_ERR_IO;

    /* Continuous mode: temp + shunt + bus, 1052 us conv, AVG=16 (0xFB6A approx; standard 0xFB68+avg=2) */
    if (wr16_be(dev, INA228_REG_ADC_CONFIG, 0xFB6AU) != PMB_OK) return PMB_ERR_IO;

    uint16_t cal = ina228_calc_shunt_cal(r_shunt_ohm, dev->current_lsb_a, adc_range_40mv);
    return wr16_be(dev, INA228_REG_SHUNT_CAL, cal);
}

pmb_status_t ina228_read(ina228_t *dev, ina228_reading_t *out) {
    if (!dev || !out) return PMB_ERR_PARAM;
    uint32_t r24 = 0;
    uint16_t r16 = 0;
    uint64_t r40 = 0;

    if (rd24_be(dev, INA228_REG_VBUS, &r24) != PMB_OK) return PMB_ERR_IO;
    out->vbus_v = (float)ina228_sign_extend_20(r24) * 195.3125e-6f;

    if (rd24_be(dev, INA228_REG_CURRENT, &r24) != PMB_OK) return PMB_ERR_IO;
    out->current_a = (float)ina228_sign_extend_20(r24) * dev->current_lsb_a;

    if (rd24_be(dev, INA228_REG_POWER, &r24) != PMB_OK) return PMB_ERR_IO;
    out->power_w = (float)r24 * 3.2f * dev->current_lsb_a;

    if (rd40_be(dev, INA228_REG_ENERGY, &r40) != PMB_OK) return PMB_ERR_IO;
    double joules = (double)r40 * 16.0 * 3.2 * (double)dev->current_lsb_a;
    out->energy_wh = joules / 3600.0;

    if (rd40_be(dev, INA228_REG_CHARGE, &r40) != PMB_OK) return PMB_ERR_IO;
    double coulombs = (double)ina228_sign_extend_40(r40) * (double)dev->current_lsb_a;
    out->charge_ah = coulombs / 3600.0;

    if (rd16_be(dev, INA228_REG_DIETEMP, &r16) != PMB_OK) return PMB_ERR_IO;
    out->die_temp_c = (float)(int16_t)r16 * 7.8125e-3f;
    return PMB_OK;
}

pmb_status_t ina228_reset_accum(ina228_t *dev) {
    if (!dev) return PMB_ERR_PARAM;
    uint16_t cfg = (dev->adc_range_40mv ? INA228_CFG_ADCRANGE_40 : 0U) | INA228_CFG_RSTACC;
    return wr16_be(dev, INA228_REG_CONFIG, cfg);
}
