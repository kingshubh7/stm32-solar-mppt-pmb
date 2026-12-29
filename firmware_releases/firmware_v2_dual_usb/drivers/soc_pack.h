/**
 * @file soc_pack.h
 * @brief Selectable 25.6V 8S LiFePO4 pack capacity (6 / 12 / 18 / 24 Ah),
 *        automatic 0.5C charge-current limiter, Coulomb-counting SoC estimator,
 *        and hysteresis SoC-based load control shared across v1.0, v2.0, and v3.0.
 */
#ifndef SOC_PACK_H
#define SOC_PACK_H

#include <stdbool.h>
#include <stdint.h>

#define SOC_PACK_MAX_BOARD_MA   10000U   /* Hardware ceiling across v1/v2/v3 */
#define SOC_PACK_NOM_MV         25600U   /* 8S LiFePO4 nominal */
#define SOC_PACK_OUT_NOM_MV     24800U   /* LM5145 regulated output */
#define SOC_PACK_OUT_MAX_MV     26000U   /* Strict output maximum */

typedef enum {
    PACK_CAP_6AH  = 6,
    PACK_CAP_12AH = 12,
    PACK_CAP_18AH = 18,
    PACK_CAP_24AH = 24
} pack_cap_ah_t;

typedef struct {
    uint16_t capacity_ah;     /* 6, 12, 18, 24 Ah (or custom 1..200) */
    uint32_t max_chg_ma;      /* Auto 0.5C capped at SOC_PACK_MAX_BOARD_MA */
    double   remaining_mas;   /* Coulomb bucket in mA*s */
    uint8_t  soc_pct;         /* 0..100% */
    uint8_t  load_off_soc;    /* Cutoff SoC % (default 15%) */
    uint8_t  load_on_soc;     /* Reconnect SoC % hysteresis (default 25%) */
    bool     load_allowed;    /* Hysteresis output enable state */
} soc_pack_t;

uint32_t soc_pack_calc_0p5c_ma(uint16_t cap_ah);
uint8_t  soc_pack_ocv_seed_8s_lfp(uint32_t vbat_mv);
void     soc_pack_init(soc_pack_t *p, uint16_t cap_ah, uint32_t vbat_mv_seed,
                       uint8_t load_off_soc, uint8_t load_on_soc);
void     soc_pack_set_capacity(soc_pack_t *p, uint16_t cap_ah);
void     soc_pack_set_thresholds(soc_pack_t *p, uint8_t load_off_soc, uint8_t load_on_soc);
bool     soc_pack_update(soc_pack_t *p, int32_t ibat_ma, uint32_t dt_ms, uint32_t vbat_mv);

#endif /* SOC_PACK_H */
