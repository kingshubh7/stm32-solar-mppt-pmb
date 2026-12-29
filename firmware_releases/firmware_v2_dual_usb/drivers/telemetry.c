/**
 * @file telemetry.c
 * @brief Lightweight zero-malloc JSON formatter & CLI parser.
 */
#include "telemetry.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int telemetry_format_json(char *buf, size_t cap, const pmb_snapshot_t *s) {
    if (!buf || cap == 0 || !s) return -1;
    if (s->num_loads >= 2U) {
        return snprintf(
            buf, cap,
            "{\"board\":\"%s\",\"up\":%lu,\"pv_mv\":%lu,\"pv_ma\":%ld,"
            "\"bat_mv\":%lu,\"bat_ma\":%ld,\"soc\":%u,\"t_pcb\":%d,"
            "\"ch1\":{\"st\":\"%s\",\"a\":%.2f,\"w\":%.1f,\"wh\":%.2f,\"ah\":%.2f},"
            "\"ch2\":{\"st\":\"%s\",\"a\":%.2f,\"w\":%.1f,\"wh\":%.2f,\"ah\":%.2f}}\r\n",
            s->board_name, (unsigned long)s->uptime_s,
            (unsigned long)s->chg.vac_mv, (long)s->chg.iac_ma,
            (unsigned long)s->chg.vbat_mv, (long)s->chg.ibat_ma,
            (unsigned)s->bms.soc_pct, (int)s->board_temp_c,
            load_state_name(s->load_state[0]), (double)s->load[0].current_a,
            (double)s->load[0].power_w, s->load[0].energy_wh, s->load[0].charge_ah,
            load_state_name(s->load_state[1]), (double)s->load[1].current_a,
            (double)s->load[1].power_w, s->load[1].energy_wh, s->load[1].charge_ah);
    }
    return snprintf(
        buf, cap,
        "{\"board\":\"%s\",\"up\":%lu,\"pv_mv\":%lu,\"pv_ma\":%ld,"
        "\"bat_mv\":%lu,\"bat_ma\":%ld,\"soc\":%u,\"t_pcb\":%d,"
        "\"ch1\":{\"st\":\"%s\",\"a\":%.2f,\"w\":%.1f,\"wh\":%.2f,\"ah\":%.2f}}\r\n",
        s->board_name, (unsigned long)s->uptime_s,
        (unsigned long)s->chg.vac_mv, (long)s->chg.iac_ma,
        (unsigned long)s->chg.vbat_mv, (long)s->chg.ibat_ma,
        (unsigned)s->bms.soc_pct, (int)s->board_temp_c,
        load_state_name(s->load_state[0]), (double)s->load[0].current_a,
        (double)s->load[0].power_w, s->load[0].energy_wh, s->load[0].charge_ah);
}

cli_cmd_t telemetry_parse_cmd(const char *line) {
    cli_cmd_t cmd = { CLI_CMD_NONE, 0, 0 };
    if (!line) return cmd;
    while (*line == ' ' || *line == '\t') line++;
    if (*line == '\0' || *line == '\r' || *line == '\n') return cmd;

    if (strncmp(line, "status", 6) == 0) {
        cmd.type = CLI_CMD_STATUS;
    } else if (strncmp(line, "load ", 5) == 0) {
        int ch = 0; char state[8] = {0};
        if (sscanf(line + 5, "%d %7s", &ch, state) == 2 && (ch == 1 || ch == 2)) {
            cmd.type = CLI_CMD_LOAD_SET;
            cmd.arg0 = ch;
            cmd.arg1 = (strcmp(state, "on") == 0 || strcmp(state, "1") == 0) ? 1 : 0;
        } else {
            cmd.type = CLI_CMD_UNKNOWN;
        }
    } else if (strncmp(line, "cv ", 3) == 0) {
        cmd.type = CLI_CMD_SET_CV_MV;
        cmd.arg0 = (int32_t)strtol(line + 3, NULL, 10);
    } else if (strncmp(line, "ichg ", 5) == 0) {
        cmd.type = CLI_CMD_SET_ICHG;
        cmd.arg0 = (int32_t)strtol(line + 5, NULL, 10);
    } else if (strncmp(line, "mppt ", 5) == 0) {
        cmd.type = CLI_CMD_SET_MPPT;
        cmd.arg0 = (strncmp(line + 5, "on", 2) == 0 || line[5] == '1') ? 1 : 0;
    } else if (strncmp(line, "clear", 5) == 0) {
        cmd.type = CLI_CMD_CLEAR_FLT;
        cmd.arg0 = (int32_t)strtol(line + 5, NULL, 10);
    } else {
        cmd.type = CLI_CMD_UNKNOWN;
    }
    return cmd;
}
