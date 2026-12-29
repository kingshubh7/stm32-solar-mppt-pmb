/**
 * @file load_mgr.h
 * @brief Multi-channel smart high-side load switch state machine (TPS48110-Q1).
 */
#ifndef LOAD_MGR_H
#define LOAD_MGR_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    LOAD_STATE_OFF = 0,
    LOAD_STATE_ON,
    LOAD_STATE_TRIPPED_UVCO,
    LOAD_STATE_SHED_SOC,
    LOAD_STATE_TRIPPED_OCP,
    LOAD_STATE_LOCKED_OUT,
} load_state_t;

typedef struct {
    uint32_t uvco_mv;
    uint32_t reconnect_mv;
    uint8_t  shed_soc_pct;
    uint32_t max_ma;
    uint32_t retry_delay_ms;
    uint8_t  max_auto_retries;
} load_cfg_t;

typedef struct {
    load_cfg_t   cfg;
    load_state_t state;
    bool         user_enabled;
    uint8_t      retry_count;
    uint32_t     trip_timestamp_ms;
} load_ch_t;

void load_ch_init(load_ch_t *ch, const load_cfg_t *cfg, bool start_enabled);
void load_ch_set_user_enable(load_ch_t *ch, bool en);
void load_ch_clear_fault(load_ch_t *ch);
bool load_ch_update(load_ch_t *ch, uint32_t now_ms, uint32_t vbat_mv,
                    uint8_t soc_pct, bool hw_flt_asserted, uint32_t load_ma);
const char *load_state_name(load_state_t st);

#endif /* LOAD_MGR_H */
