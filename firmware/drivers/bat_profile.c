/**
 * @file bat_profile.c
 * @brief Tracer2606BP default voltage setpoints & temperature compensation.
 */
#include "bat_profile.h"

bat_profile_t bat_profile_get(bat_chem_t chem, uint8_t nom_v) {
    bat_profile_t p = {0};
    p.chem = chem;
    bool is24 = (nom_v >= 20U);
    p.nom_v = is24 ? 24U : 12U;
    uint32_t m = is24 ? 2U : 1U;

    switch (chem) {
    case BAT_TYPE_SEALED:
        p.boost_mv = 14400U * m; p.float_mv = 13800U * m;
        p.lvd_mv = 11100U * m;   p.lvr_mv = 12600U * m;
        p.temp_comp_mv_per_c = -18 * (int32_t)m; p.is_lithium = false;
        p.chg_min_temp_c = -20; p.chg_max_temp_c = 55;
        break;
    case BAT_TYPE_GEL:
        p.boost_mv = 14200U * m; p.float_mv = 13800U * m;
        p.lvd_mv = 11100U * m;   p.lvr_mv = 12600U * m;
        p.temp_comp_mv_per_c = -18 * (int32_t)m; p.is_lithium = false;
        p.chg_min_temp_c = -20; p.chg_max_temp_c = 55;
        break;
    case BAT_TYPE_FLOODED:
        p.boost_mv = 14600U * m; p.float_mv = 13800U * m;
        p.lvd_mv = 11100U * m;   p.lvr_mv = 12600U * m;
        p.temp_comp_mv_per_c = -18 * (int32_t)m; p.is_lithium = false;
        p.chg_min_temp_c = -20; p.chg_max_temp_c = 55;
        break;
    case BAT_TYPE_LIFEPO4_4S:
        p.nom_v = 12U; p.boost_mv = 14400U; p.float_mv = 13600U;
        p.lvd_mv = 11000U; p.lvr_mv = 12000U;
        p.temp_comp_mv_per_c = 0; p.is_lithium = true;
        p.chg_min_temp_c = 2; p.chg_max_temp_c = 45;
        break;
    case BAT_TYPE_LIFEPO4_8S:
        p.nom_v = 24U; p.boost_mv = 28800U; p.float_mv = 27200U;
        p.lvd_mv = 22000U; p.lvr_mv = 24000U;
        p.temp_comp_mv_per_c = 0; p.is_lithium = true;
        p.chg_min_temp_c = 2; p.chg_max_temp_c = 45;
        break;
    case BAT_TYPE_LIION_3S:
        p.nom_v = 12U; p.boost_mv = 12600U; p.float_mv = 12300U;
        p.lvd_mv = 9300U; p.lvr_mv = 10500U;
        p.temp_comp_mv_per_c = 0; p.is_lithium = true;
        p.chg_min_temp_c = 2; p.chg_max_temp_c = 45;
        break;
    case BAT_TYPE_LIION_7S:
        p.nom_v = 24U; p.boost_mv = 29400U; p.float_mv = 28700U;
        p.lvd_mv = 21700U; p.lvr_mv = 24500U;
        p.temp_comp_mv_per_c = 0; p.is_lithium = true;
        p.chg_min_temp_c = 2; p.chg_max_temp_c = 45;
        break;
    }
    return p;
}

uint8_t bat_auto_detect_nom_v(uint32_t vbat_mv) {
    /* Lead-acid auto 12V/24V threshold matching EPEVER Tracer series (~18V) */
    return (vbat_mv >= 18000U) ? 24U : 12U;
}

uint32_t bat_temp_compensated_mv(const bat_profile_t *p, uint32_t base_mv, int8_t temp_c) {
    if (!p || p->is_lithium || p->temp_comp_mv_per_c == 0) return base_mv;
    int32_t delta_c = (int32_t)temp_c - 25;
    int32_t adj = (int32_t)base_mv + delta_c * p->temp_comp_mv_per_c;
    if (adj < (int32_t)p->lvd_mv) return p->lvd_mv;
    return (uint32_t)adj;
}

bool bat_charge_temp_allowed(const bat_profile_t *p, int8_t temp_c) {
    if (!p) return false;
    return (temp_c >= p->chg_min_temp_c && temp_c <= p->chg_max_temp_c);
}
