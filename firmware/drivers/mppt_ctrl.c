/**
 * @file mppt_ctrl.c
 * @brief Perturb-and-Observe MPPT + CC/CV loop + Tracer-style lithium BMS wake pulse.
 */
#include "mppt_ctrl.h"

static float clampf(float v, float lo, float hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

void mppt_init(mppt_ctrl_t *m, float min_duty, float max_duty, float step) {
    m->duty = min_duty;
    m->step = step;
    m->min_duty = min_duty;
    m->max_duty = max_duty;
    m->dir = 1.0f;
    m->prev_power_w = 0.0f;
    m->mode = MPPT_MODE_OFF;
}

float mppt_step(mppt_ctrl_t *m, bool enabled, bool temp_ok, bool is_lithium,
                uint32_t vpv_mv, int32_t ipv_ma,
                uint32_t vbat_mv, int32_t ibat_ma,
                uint32_t target_cv_mv, uint32_t max_ichg_ma) {
    if (!enabled || vpv_mv < vbat_mv + 1500U) {
        m->mode = MPPT_MODE_OFF;
        m->duty = 0.0f;
        m->prev_power_w = 0.0f;
        return 0.0f;
    }
    if (!temp_ok) {
        m->mode = MPPT_MODE_TEMP_CUT;
        m->duty = 0.0f;
        return 0.0f;
    }

    /* Seed initial duty near theoretical buck ratio Vbat / Vpv when starting */
    if (m->duty < m->min_duty) {
        m->duty = clampf((float)vbat_mv / (float)vpv_mv, m->min_duty, m->max_duty);
    }

    /* Lithium BMS self-activation trickle pulse if battery port reads very low (<6 V) */
    if (is_lithium && vbat_mv < 6000U) {
        m->mode = MPPT_MODE_BMS_WAKE;
        m->duty = clampf(12000.0f / (float)vpv_mv, m->min_duty, 0.45f);
        return m->duty;
    }

    /* CV & CC protective clamps (back off duty smoothly) */
    if (vbat_mv > target_cv_mv) {
        m->mode = MPPT_MODE_CV_LIMIT;
        m->duty = clampf(m->duty - m->step * 2.0f, m->min_duty, m->max_duty);
        return m->duty;
    }
    if (ibat_ma > (int32_t)max_ichg_ma) {
        m->mode = MPPT_MODE_CC_LIMIT;
        m->duty = clampf(m->duty - m->step * 2.0f, m->min_duty, m->max_duty);
        return m->duty;
    }

    /* Standard Perturb-and-Observe MPPT */
    m->mode = MPPT_MODE_TRACK;
    float p_now = ((float)vpv_mv * (float)(ipv_ma > 0 ? ipv_ma : 0)) * 1e-6f;
    if (p_now < m->prev_power_w - 0.1f) {
        m->dir = -m->dir;
    }
    m->prev_power_w = p_now;
    m->duty = clampf(m->duty + m->dir * m->step, m->min_duty, m->max_duty);
    return m->duty;
}
