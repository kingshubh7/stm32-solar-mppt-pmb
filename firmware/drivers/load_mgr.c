/**
 * @file load_mgr.c
 * @brief Priority vs sheddable load-channel state machine w/ hysteresis & retry backoff.
 */
#include "load_mgr.h"

void load_ch_init(load_ch_t *ch, const load_cfg_t *cfg, bool start_enabled) {
    ch->cfg = *cfg;
    ch->user_enabled = start_enabled;
    ch->state = start_enabled ? LOAD_STATE_ON : LOAD_STATE_OFF;
    ch->retry_count = 0U;
    ch->trip_timestamp_ms = 0U;
}

void load_ch_set_user_enable(load_ch_t *ch, bool en) {
    ch->user_enabled = en;
    if (!en && ch->state == LOAD_STATE_ON) {
        ch->state = LOAD_STATE_OFF;
    } else if (en && ch->state == LOAD_STATE_OFF) {
        ch->state = LOAD_STATE_ON;
    }
}

void load_ch_clear_fault(load_ch_t *ch) {
    ch->retry_count = 0U;
    if (ch->state == LOAD_STATE_TRIPPED_OCP || ch->state == LOAD_STATE_LOCKED_OUT) {
        ch->state = ch->user_enabled ? LOAD_STATE_ON : LOAD_STATE_OFF;
    }
}

bool load_ch_update(load_ch_t *ch, uint32_t now_ms, uint32_t vbat_mv,
                    uint8_t soc_pct, bool hw_flt_asserted, uint32_t load_ma) {
    if (!ch->user_enabled) {
        if (ch->state != LOAD_STATE_LOCKED_OUT) ch->state = LOAD_STATE_OFF;
        return false;
    }

    if (ch->state == LOAD_STATE_LOCKED_OUT) {
        return false;
    }

    /* Hardware FLT_I or sustained SW overcurrent trips immediately */
    if (hw_flt_asserted || (ch->state == LOAD_STATE_ON && load_ma > ch->cfg.max_ma + 1500U)) {
        ch->retry_count++;
        ch->trip_timestamp_ms = now_ms;
        ch->state = (ch->retry_count > ch->cfg.max_auto_retries)
                        ? LOAD_STATE_LOCKED_OUT
                        : LOAD_STATE_TRIPPED_OCP;
        return false;
    }

    switch (ch->state) {
    case LOAD_STATE_ON:
        if (vbat_mv < ch->cfg.uvco_mv) {
            ch->state = LOAD_STATE_TRIPPED_UVCO;
            return false;
        }
        if (soc_pct < ch->cfg.shed_soc_pct) {
            ch->state = LOAD_STATE_SHED_SOC;
            return false;
        }
        return true;

    case LOAD_STATE_OFF:
        if (vbat_mv >= ch->cfg.uvco_mv && soc_pct >= ch->cfg.shed_soc_pct) {
            ch->state = LOAD_STATE_ON;
            return true;
        }
        return false;

    case LOAD_STATE_TRIPPED_UVCO:
        if (vbat_mv >= ch->cfg.reconnect_mv && soc_pct >= ch->cfg.shed_soc_pct + 5U) {
            ch->state = LOAD_STATE_ON;
            return true;
        }
        return false;

    case LOAD_STATE_SHED_SOC:
        if (soc_pct >= ch->cfg.shed_soc_pct + 10U && vbat_mv >= ch->cfg.reconnect_mv) {
            ch->state = LOAD_STATE_ON;
            return true;
        }
        return false;

    case LOAD_STATE_TRIPPED_OCP:
        if ((uint32_t)(now_ms - ch->trip_timestamp_ms) >= ch->cfg.retry_delay_ms) {
            ch->state = LOAD_STATE_ON;
            return true;
        }
        return false;

    default:
        return false;
    }
}

const char *load_state_name(load_state_t st) {
    switch (st) {
    case LOAD_STATE_OFF:          return "OFF";
    case LOAD_STATE_ON:           return "ON";
    case LOAD_STATE_TRIPPED_UVCO: return "TRIP_UVCO";
    case LOAD_STATE_SHED_SOC:     return "SHED_SOC";
    case LOAD_STATE_TRIPPED_OCP:  return "TRIP_OCP";
    case LOAD_STATE_LOCKED_OUT:   return "LOCKOUT";
    default:                      return "UNK";
    }
}
