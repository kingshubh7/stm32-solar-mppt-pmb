/**
 * @file bat_profile.h
 * @brief Tracer2606BP-class multi-chemistry battery profiles (12/24 V SLA + 4S/8S LiFePO4 + Li-ion).
 */
#ifndef BAT_PROFILE_H
#define BAT_PROFILE_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    BAT_TYPE_SEALED = 0,
    BAT_TYPE_GEL,
    BAT_TYPE_FLOODED,
    BAT_TYPE_LIFEPO4_4S,
    BAT_TYPE_LIFEPO4_8S,
    BAT_TYPE_LIION_3S,
    BAT_TYPE_LIION_7S,
} bat_chem_t;

typedef struct {
    bat_chem_t chem;
    uint8_t    nom_v;              /* 12 or 24 */
    uint32_t   boost_mv;           /* Absorption / CV target */
    uint32_t   float_mv;           /* Float target */
    uint32_t   lvd_mv;             /* Low-voltage load disconnect */
    uint32_t   lvr_mv;             /* Low-voltage reconnect */
    int32_t    temp_comp_mv_per_c; /* -3 mV/C/2V = -18 mV/C (12V) or -36 mV/C (24V); 0 for Lithium */
    bool       is_lithium;
    int8_t     chg_min_temp_c;
    int8_t     chg_max_temp_c;
} bat_profile_t;

bat_profile_t bat_profile_get(bat_chem_t chem, uint8_t nom_v);
uint8_t       bat_auto_detect_nom_v(uint32_t vbat_mv); /* Lead-acid only per EPEVER spec */
uint32_t      bat_temp_compensated_mv(const bat_profile_t *p, uint32_t base_mv, int8_t temp_c);
bool          bat_charge_temp_allowed(const bat_profile_t *p, int8_t temp_c);

#endif /* BAT_PROFILE_H */
