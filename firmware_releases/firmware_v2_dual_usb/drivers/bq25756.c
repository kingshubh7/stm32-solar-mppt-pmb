/**
 * @file bq25756.c
 * @brief TI BQ25756 buck-boost solar MPPT charge controller driver.
 */
#include "bq25756.h"

static pmb_status_t wr8(const bq25756_t *d, uint8_t reg, uint8_t val) {
    return (d->bus->write_reg(d->bus->ctx, d->addr7, reg, &val, 1) == 0) ? PMB_OK : PMB_ERR_IO;
}

static pmb_status_t rd8(const bq25756_t *d, uint8_t reg, uint8_t *val) {
    return (d->bus->read_reg(d->bus->ctx, d->addr7, reg, val, 1) == 0) ? PMB_OK : PMB_ERR_IO;
}

/* BQ25756 multi-byte registers are little-endian (LSB at lower address) */
static pmb_status_t wr16_le(const bq25756_t *d, uint8_t reg, uint16_t val) {
    uint8_t b[2] = { (uint8_t)(val & 0xFFU), (uint8_t)((val >> 8) & 0xFFU) };
    return (d->bus->write_reg(d->bus->ctx, d->addr7, reg, b, 2) == 0) ? PMB_OK : PMB_ERR_IO;
}

static pmb_status_t rd16_le(const bq25756_t *d, uint8_t reg, uint16_t *val) {
    uint8_t b[2] = {0, 0};
    if (d->bus->read_reg(d->bus->ctx, d->addr7, reg, b, 2) != 0) return PMB_ERR_IO;
    *val = (uint16_t)b[0] | ((uint16_t)b[1] << 8);
    return PMB_OK;
}

/*
 * VFB_REG: 2 mV/step at the FB pin (clamp to [1504 mV, 1566 mV] safe LiFePO4 band).
 * For 180k/10k divider (19.0x): 28800 mV -> 1515.8 mV at FB -> 1516 mV -> reg 758.
 */
uint16_t bq25756_vbat_mv_to_vfb_reg(uint32_t target_mv, float fb_div_ratio) {
    if (fb_div_ratio <= 0.0f) return 0U;
    float vfb_mv = (float)target_mv / fb_div_ratio;
    if (vfb_mv < 1504.0f) vfb_mv = 1504.0f;
    if (vfb_mv > 1566.0f) vfb_mv = 1566.0f;
    return (uint16_t)((vfb_mv / 2.0f) + 0.5f);
}

/* ICHG_REG: 50 mA/step with 2-5 mOhm sense resistor (left-aligned bits [10:2] typical; raw code stored here) */
uint16_t bq25756_ma_to_ichg_reg(uint32_t ma) {
    if (ma > 20000U) ma = 20000U;
    uint16_t steps = (uint16_t)(ma / 50U);
    return (uint16_t)(steps << 2);
}

/* IAC_DPM / IIN_LIMIT: 50 mA/step (verify exact bit alignment for 2 mOhm RAC_SNS in SLUS* rev) */
uint16_t bq25756_ma_to_iin_reg(uint32_t ma) {
    if (ma < 400U) ma = 400U;
    if (ma > 20000U) ma = 20000U;
    uint16_t steps = (uint16_t)(ma / 50U);
    return (uint16_t)(steps << 2);
}

pmb_status_t bq25756_init(bq25756_t *dev, const pmb_i2c_bus_t *bus, uint8_t addr7,
                          float fb_div_ratio, uint32_t cv_mv, uint32_t ichg_ma, uint32_t iin_ma) {
    if (!dev || !bus || !bus->write_reg || !bus->read_reg) return PMB_ERR_PARAM;
    dev->bus = bus;
    dev->addr7 = addr7;
    dev->fb_div_ratio = fb_div_ratio;
    dev->max_ichg_ma = (uint16_t)ichg_ma;
    dev->max_iin_ma = (uint16_t)iin_ma;

    pmb_status_t st = bq25756_set_cv_mv(dev, cv_mv);
    if (st != PMB_OK) return st;
    st = bq25756_set_ichg_ma(dev, ichg_ma);
    if (st != PMB_OK) return st;
    st = bq25756_set_iin_ma(dev, iin_ma);
    if (st != PMB_OK) return st;

    /* Enable integrated 16-bit ADC (continuous mode) */
    st = wr8(dev, BQ_REG_ADC_CTRL, BQ_ADC_CTRL_EN_ADC);
    if (st != PMB_OK) return st;

    /* Enable automatic solar MPPT */
    return bq25756_enable_mppt(dev, true);
}

pmb_status_t bq25756_set_cv_mv(bq25756_t *dev, uint32_t target_mv) {
    if (!dev) return PMB_ERR_PARAM;
    return wr16_le(dev, BQ_REG_VFB_LIMIT, bq25756_vbat_mv_to_vfb_reg(target_mv, dev->fb_div_ratio));
}

pmb_status_t bq25756_set_ichg_ma(bq25756_t *dev, uint32_t target_ma) {
    if (!dev) return PMB_ERR_PARAM;
    if (target_ma > dev->max_ichg_ma) target_ma = dev->max_ichg_ma;
    return wr16_le(dev, BQ_REG_ICHG_LIMIT, bq25756_ma_to_ichg_reg(target_ma));
}

pmb_status_t bq25756_set_iin_ma(bq25756_t *dev, uint32_t target_ma) {
    if (!dev) return PMB_ERR_PARAM;
    if (target_ma > dev->max_iin_ma) target_ma = dev->max_iin_ma;
    return wr16_le(dev, BQ_REG_IIN_LIMIT, bq25756_ma_to_iin_reg(target_ma));
}

pmb_status_t bq25756_enable_charge(bq25756_t *dev, bool enable) {
    if (!dev) return PMB_ERR_PARAM;
    uint8_t v = 0;
    if (rd8(dev, BQ_REG_CHG_CTRL, &v) != PMB_OK) return PMB_ERR_IO;
    if (enable) v |= BQ_CHG_CTRL_EN_CHG;
    else        v &= (uint8_t)~BQ_CHG_CTRL_EN_CHG;
    return wr8(dev, BQ_REG_CHG_CTRL, v);
}

pmb_status_t bq25756_enable_mppt(bq25756_t *dev, bool enable) {
    if (!dev) return PMB_ERR_PARAM;
    uint8_t v = 0;
    if (rd8(dev, BQ_REG_MPPT_CTRL, &v) != PMB_OK) return PMB_ERR_IO;
    if (enable) v |= BQ_MPPT_CTRL_EN_MPPT;
    else        v &= (uint8_t)~BQ_MPPT_CTRL_EN_MPPT;
    return wr8(dev, BQ_REG_MPPT_CTRL, v);
}

pmb_status_t bq25756_pet_watchdog(bq25756_t *dev) {
    if (!dev) return PMB_ERR_PARAM;
    uint8_t v = 0;
    if (rd8(dev, BQ_REG_CHG_CTRL, &v) != PMB_OK) return PMB_ERR_IO;
    v |= BQ_CHG_CTRL_WD_RST;
    return wr8(dev, BQ_REG_CHG_CTRL, v);
}

pmb_status_t bq25756_read_telemetry(bq25756_t *dev, bq25756_telem_t *out) {
    if (!dev || !out) return PMB_ERR_PARAM;
    uint16_t raw = 0;
    if (rd8(dev, BQ_REG_STATUS_1, &out->status1) != PMB_OK) return PMB_ERR_IO;
    if (rd8(dev, BQ_REG_STATUS_2, &out->status2) != PMB_OK) return PMB_ERR_IO;
    out->pg_ok = (out->status1 & (1U << 3)) != 0U;
    out->chg_phase = (uint8_t)(out->status1 & 0x07U);

    if (rd16_le(dev, BQ_REG_IAC_ADC, &raw) != PMB_OK) return PMB_ERR_IO;
    out->iac_ma = (int32_t)(int16_t)raw;     /* 1 mA/LSB (scaled for 2 mOhm; verify SLUS*) */
    if (rd16_le(dev, BQ_REG_IBAT_ADC, &raw) != PMB_OK) return PMB_ERR_IO;
    out->ibat_ma = (int32_t)(int16_t)raw * 2; /* 2 mA/LSB nominal */
    if (rd16_le(dev, BQ_REG_VAC_ADC, &raw) != PMB_OK) return PMB_ERR_IO;
    out->vac_mv = (uint32_t)raw * 2U;        /* 2 mV/LSB */
    if (rd16_le(dev, BQ_REG_VBAT_ADC, &raw) != PMB_OK) return PMB_ERR_IO;
    out->vbat_mv = (uint32_t)raw * 2U;       /* 2 mV/LSB */
    if (rd16_le(dev, BQ_REG_TS_ADC, &out->ts_raw) != PMB_OK) return PMB_ERR_IO;
    return PMB_OK;
}
