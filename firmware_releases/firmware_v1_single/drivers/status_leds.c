/**
 * @file status_leds.c
 * @brief Deterministic Tracer2606BP-style status LED state & blink-pattern decoder.
 */
#include "status_leds.h"

void status_leds_eval(const led_inputs_t *in, led_bank_t *out) {
    /* Green: Charging Status */
    if (in->bms_wake_pulse) {
        out->chg = LED_PAT_FAST_4HZ;
    } else if (in->chg_cv_float) {
        out->chg = LED_PAT_SOLID;
    } else if (in->chg_mppt_bulk) {
        out->chg = LED_PAT_SLOW_1HZ;
    } else if (in->pv_present) {
        out->chg = LED_PAT_DOUBLE;
    } else {
        out->chg = LED_PAT_OFF;
    }

    /* Blue: Battery Status */
    if (in->load_lvd || !in->bat_ok) {
        out->bat = LED_PAT_OFF;
    } else if (in->bat_full) {
        out->bat = LED_PAT_SLOW_1HZ;
    } else {
        out->bat = LED_PAT_SOLID;
    }

    /* Amber / Cyan: Load Outputs */
    out->load1 = in->load1_on ? LED_PAT_SOLID : LED_PAT_OFF;
    out->load2 = in->load2_on ? LED_PAT_SOLID : (in->ch2_shed ? LED_PAT_SLOW_1HZ : LED_PAT_OFF);

    /* Yellow (PB5): ALERT — soft warnings, derating, shed, BMS timeout */
    if (in->temp_derate || in->ocp_warn || in->ch2_shed) {
        out->alert = LED_PAT_SLOW_1HZ;
    } else if (in->bms_timeout) {
        out->alert = LED_PAT_DOUBLE;
    } else {
        out->alert = LED_PAT_OFF;
    }

    /* Orange (PB8): ALARM — LVD cutoff, battery temp out-of-range, OV/UV alarm */
    if (in->bat_ov_warn) {
        out->alarm = LED_PAT_FAST_4HZ;
    } else if (in->load_lvd || in->bat_temp_cut || in->pv_uv_warn) {
        out->alarm = LED_PAT_SLOW_1HZ;
    } else {
        out->alarm = LED_PAT_OFF;
    }

    /* Red (PB9): FAULT — SCP, OCP lockout, thermal shutdown, I2C fault, PV OV danger */
    if (in->pv_ov_danger || in->scp_fault) {
        out->fault = LED_PAT_FAST_4HZ;
    } else if (in->overtemp_shutdown) {
        out->fault = LED_PAT_SOLID;
    } else if (in->ocp_lockout || in->i2c_fault) {
        out->fault = LED_PAT_DOUBLE;
    } else {
        out->fault = LED_PAT_OFF;
    }
}

bool status_led_active(led_pat_t pat, uint32_t now_ms) {
    switch (pat) {
        case LED_PAT_SOLID:    return true;
        case LED_PAT_SLOW_1HZ: return (now_ms % 1000U) < 500U;
        case LED_PAT_FAST_4HZ: return (now_ms % 250U)  < 125U;
        case LED_PAT_DOUBLE: {
            uint32_t t = now_ms % 1200U;
            return (t < 100U) || (t >= 220U && t < 320U);
        }
        case LED_PAT_OFF:
        default:               return false;
    }
}
