/**
 * @file bq25756.h
 * @brief TI BQ25756 70 V Buck-Boost Solar MPPT Charger driver (I2C addr 0x6B).
 *
 * Register addresses verified against TI BQ25756 datasheet summary; before
 * energizing live hardware, double-check bit positions/LSB scaling against
 * your exact SLUS* datasheet revision.
 */
#ifndef BQ25756_H
#define BQ25756_H

#include "i2c_bus.h"
#include <stdbool.h>
#include <stdint.h>

/* Verified register addresses */
#define BQ_REG_VFB_LIMIT        0x00U  /* 16-bit Charge Voltage Limit (FB) */
#define BQ_REG_ICHG_LIMIT       0x02U  /* 16-bit Fast Charge Current Limit */
#define BQ_REG_IIN_LIMIT        0x06U  /* 16-bit Input Current Limit (IINDPM) */
#define BQ_REG_TIMER_CTRL       0x15U  /* 8-bit Safety/Watchdog Timer Control */
#define BQ_REG_3STAGE_CTRL      0x16U  /* 8-bit Three-Stage Charge Control */
#define BQ_REG_CHG_CTRL         0x17U  /* 8-bit Charger Control (EN_CHG, WD_RST) */
#define BQ_REG_PWRPATH_REV      0x19U  /* 8-bit Power Path / Reverse / REG_RST */
#define BQ_REG_MPPT_CTRL        0x1AU  /* 8-bit Solar MPPT Control (EN_MPPT) */
#define BQ_REG_STATUS_1         0x21U  /* 8-bit Charger Status 1 (PG_STAT, CHG_STAT) */
#define BQ_REG_STATUS_2         0x22U  /* 8-bit Charger Status 2 */
#define BQ_REG_ADC_CTRL         0x2BU  /* 8-bit ADC Control (EN_ADC) */
#define BQ_REG_IAC_ADC          0x2DU  /* 16-bit signed Input Current ADC */
#define BQ_REG_IBAT_ADC         0x2FU  /* 16-bit signed Battery Current ADC */
#define BQ_REG_VAC_ADC          0x31U  /* 16-bit Input Voltage ADC */
#define BQ_REG_VBAT_ADC         0x33U  /* 16-bit Battery Voltage ADC */
#define BQ_REG_TS_ADC           0x35U  /* 16-bit TS Thermistor Ratio ADC */

/* Control bit masks (verify exact rev bits during bring-up) */
#define BQ_CHG_CTRL_EN_CHG      (1U << 0)
#define BQ_CHG_CTRL_WD_RST      (1U << 5)
#define BQ_MPPT_CTRL_EN_MPPT    (1U << 0)
#define BQ_ADC_CTRL_EN_ADC      (1U << 7)

/* Reference divider ratio for FB = 1.536 V with 180k / 10k -> 19.0x */
#define BQ_VFB_DIV_RATIO_DEFAULT 19.0f

typedef struct {
    const pmb_i2c_bus_t *bus;
    uint8_t addr7;
    float fb_div_ratio;        /* 1 + R_top/R_bot (19.0 for 180k/10k) */
    uint16_t max_ichg_ma;
    uint16_t max_iin_ma;
} bq25756_t;

typedef struct {
    uint8_t status1;
    uint8_t status2;
    bool pg_ok;
    uint8_t chg_phase;         /* 0=Not charging .. 7=Top-off/Done */
    int32_t iac_ma;
    int32_t ibat_ma;
    uint32_t vac_mv;
    uint32_t vbat_mv;
    uint16_t ts_raw;
} bq25756_telem_t;

/* Pure math helpers (unit-testable without I2C) */
uint16_t bq25756_vbat_mv_to_vfb_reg(uint32_t target_mv, float fb_div_ratio);
uint16_t bq25756_ma_to_ichg_reg(uint32_t ma);
uint16_t bq25756_ma_to_iin_reg(uint32_t ma);

/* Driver API */
pmb_status_t bq25756_init(bq25756_t *dev, const pmb_i2c_bus_t *bus, uint8_t addr7,
                          float fb_div_ratio, uint32_t cv_mv, uint32_t ichg_ma, uint32_t iin_ma);
pmb_status_t bq25756_set_cv_mv(bq25756_t *dev, uint32_t target_mv);
pmb_status_t bq25756_set_ichg_ma(bq25756_t *dev, uint32_t target_ma);
pmb_status_t bq25756_set_iin_ma(bq25756_t *dev, uint32_t target_ma);
pmb_status_t bq25756_enable_charge(bq25756_t *dev, bool enable);
pmb_status_t bq25756_enable_mppt(bq25756_t *dev, bool enable);
pmb_status_t bq25756_pet_watchdog(bq25756_t *dev);
pmb_status_t bq25756_read_telemetry(bq25756_t *dev, bq25756_telem_t *out);

#endif /* BQ25756_H */
