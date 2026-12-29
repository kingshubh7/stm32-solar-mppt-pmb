/**
 * @file status_leds.h
 * @brief Tracer2606BP-style status LED blink-code engine (CHG, BAT, LOAD1/2, ALERT, ALARM, FAULT).
 *
 * Shared STM32G0B1CBT6 pinout across v1.0, v2.0, and v3.0 Tracer60V:
 *   - ALERT (Yellow) : PB5 (LQFP-48 pin 44)
 *   - ALARM (Orange) : PB8 (LQFP-48 pin 47)
 *   - FAULT (Red)    : PB9 (LQFP-48 pin 48)
 */
#ifndef STATUS_LEDS_H
#define STATUS_LEDS_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    LED_PAT_OFF = 0,
    LED_PAT_SOLID,
    LED_PAT_SLOW_1HZ,   /* 500 ms ON / 500 ms OFF */
    LED_PAT_FAST_4HZ,   /* 125 ms ON / 125 ms OFF */
    LED_PAT_DOUBLE      /* Two short flashes per 1.2 s */
} led_pat_t;

typedef struct {
    bool pv_present;
    bool chg_mppt_bulk;
    bool chg_cv_float;
    bool bms_wake_pulse;

    bool bat_ok;
    bool bat_full;
    bool load1_on;
    bool load2_on;

    /* ALERT (Yellow, PB5): recoverable/soft warnings & derating */
    bool temp_derate;
    bool ch2_shed;
    bool ocp_warn;
    bool bms_timeout;

    /* ALARM (Orange, PB8): active protection cutoff / out-of-range */
    bool load_lvd;
    bool bat_temp_cut;
    bool pv_uv_warn;
    bool bat_ov_warn;

    /* FAULT (Red, PB9): hard / latched fault or dangerous over-voltage */
    bool scp_fault;
    bool ocp_lockout;
    bool overtemp_shutdown;
    bool i2c_fault;
    bool pv_ov_danger;
} led_inputs_t;

typedef struct {
    led_pat_t chg;      /* Green  — Charging status */
    led_pat_t bat;      /* Blue   — Battery OK status */
    led_pat_t load1;    /* Amber  — Load CH1 status */
    led_pat_t load2;    /* Cyan   — Load CH2 status (v2.0) */
    led_pat_t alert;    /* Yellow — Alert / derate / warn (PB5) */
    led_pat_t alarm;    /* Orange — Alarm / LVD / temp cut (PB8) */
    led_pat_t fault;    /* Red    — Fault / SCP / OV / I2C (PB9) */
} led_bank_t;

void status_leds_eval(const led_inputs_t *in, led_bank_t *out);
bool status_led_active(led_pat_t pat, uint32_t now_ms);

#endif /* STATUS_LEDS_H */
