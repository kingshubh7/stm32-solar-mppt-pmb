/**
 * @file mppt_ctrl.h
 * @brief Direct synchronous-buck P&O MPPT + CC/CV + BMS wake-up pulse controller
 *        for v3.0 Tracer2606BP-class STM32 TIM1 PWM stage.
 */
#ifndef MPPT_CTRL_H
#define MPPT_CTRL_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    MPPT_MODE_OFF = 0,
    MPPT_MODE_BMS_WAKE,   /* Low-current trickle pulse when lithium BMS tripped open */
    MPPT_MODE_TRACK,      /* Perturb-and-Observe maximum power point tracking */
    MPPT_MODE_CC_LIMIT,   /* Output current capped at max_ichg_ma */
    MPPT_MODE_CV_LIMIT,   /* Output voltage capped at target_cv_mv */
    MPPT_MODE_TEMP_CUT,   /* Charge inhibited by battery temp limit */
} mppt_mode_t;

typedef struct {
    float       duty;           /* [0.0 .. max_duty] */
    float       step;           /* Duty perturb step (e.g., 0.005) */
    float       min_duty;
    float       max_duty;
    float       dir;            /* +1 or -1 */
    float       prev_power_w;
    mppt_mode_t mode;
} mppt_ctrl_t;

void  mppt_init(mppt_ctrl_t *m, float min_duty, float max_duty, float step);
float mppt_step(mppt_ctrl_t *m, bool enabled, bool temp_ok, bool is_lithium,
                uint32_t vpv_mv, int32_t ipv_ma,
                uint32_t vbat_mv, int32_t ibat_ma,
                uint32_t target_cv_mv, uint32_t max_ichg_ma);

#endif /* MPPT_CTRL_H */
