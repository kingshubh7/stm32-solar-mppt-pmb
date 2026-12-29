/**
 * @file soc_pack.c
 * @brief Coulomb-counting 8S LiFePO4 (25.6V) SoC tracker & 0.5C charge limiter.
 */
#include "soc_pack.h"

static uint16_t clamp_ah(uint16_t ah) {
    if (ah < 1U)   return 6U;
    if (ah > 200U) return 200U;
    return ah;
}

uint32_t soc_pack_calc_0p5c_ma(uint16_t cap_ah) {
    uint32_t ma = (uint32_t)clamp_ah(cap_ah) * 500U; /* 0.5C */
    return (ma > SOC_PACK_MAX_BOARD_MA) ? SOC_PACK_MAX_BOARD_MA : ma;
}

uint8_t soc_pack_ocv_seed_8s_lfp(uint32_t vbat_mv) {
    /* Conservative 8S LiFePO4 resting OCV lookup */
    uint32_t cell = vbat_mv / 8U;
    if (cell >= 3400U) return 100U;
    if (cell >= 3340U) return 90U;
    if (cell >= 3300U) return 70U;
    if (cell >= 3260U) return 45U;
    if (cell >= 3200U) return 25U;
    if (cell >= 3050U) return 12U;
    if (cell >= 2800U) return 5U;
    return 0U;
}

void soc_pack_init(soc_pack_t *p, uint16_t cap_ah, uint32_t vbat_mv_seed,
                   uint8_t load_off_soc, uint8_t load_on_soc) {
    p->capacity_ah = clamp_ah(cap_ah);
    p->max_chg_ma = soc_pack_calc_0p5c_ma(p->capacity_ah);
    p->soc_pct = soc_pack_ocv_seed_8s_lfp(vbat_mv_seed);
    double full_mas = (double)p->capacity_ah * 3600000.0;
    p->remaining_mas = full_mas * ((double)p->soc_pct / 100.0);
    p->load_off_soc = load_off_soc;
    p->load_on_soc = (load_on_soc > load_off_soc) ? load_on_soc : (uint8_t)(load_off_soc + 5U);
    p->load_allowed = (p->soc_pct > p->load_off_soc);
}

void soc_pack_set_capacity(soc_pack_t *p, uint16_t cap_ah) {
    uint16_t new_ah = clamp_ah(cap_ah);
    p->capacity_ah = new_ah;
    p->max_chg_ma = soc_pack_calc_0p5c_ma(new_ah);
    double full_mas = (double)new_ah * 3600000.0;
    p->remaining_mas = full_mas * ((double)p->soc_pct / 100.0);
}

void soc_pack_set_thresholds(soc_pack_t *p, uint8_t load_off_soc, uint8_t load_on_soc) {
    if (load_off_soc > 90U) load_off_soc = 90U;
    if (load_on_soc <= load_off_soc) load_on_soc = (uint8_t)(load_off_soc + 5U);
    if (load_on_soc > 98U) load_on_soc = 98U;
    p->load_off_soc = load_off_soc;
    p->load_on_soc = load_on_soc;
}

bool soc_pack_update(soc_pack_t *p, int32_t ibat_ma, uint32_t dt_ms, uint32_t vbat_mv) {
    double full_mas = (double)p->capacity_ah * 3600000.0;
    double delta_mas = (double)ibat_ma * ((double)dt_ms / 1000.0);
    p->remaining_mas += delta_mas;
    if (p->remaining_mas < 0.0)       p->remaining_mas = 0.0;
    if (p->remaining_mas > full_mas)  p->remaining_mas = full_mas;

    /* Top-of-charge anchor when CV reached with low taper current */
    if (vbat_mv >= 28600U && ibat_ma >= 0 && ibat_ma < (int32_t)(p->capacity_ah * 50U)) {
        p->remaining_mas = full_mas;
    }

    int pct = (int)((p->remaining_mas * 100.0) / full_mas + 0.5);
    if (pct < 0) pct = 0;
    if (pct > 100) pct = 100;
    p->soc_pct = (uint8_t)pct;

    /* Hard UVCO safeguard OR SoC hysteresis load control */
    if (vbat_mv < 21600U || p->soc_pct <= p->load_off_soc) {
        p->load_allowed = false;
    } else if (vbat_mv >= 23200U && p->soc_pct >= p->load_on_soc) {
        p->load_allowed = true;
    }
    return p->load_allowed;
}
