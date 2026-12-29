/**
 * @file telemetry.h
 * @brief Shared JSON telemetry serializer & CLI command parser for
 *        USART1, USB-C CDC, and ESP32-S3 UART2 bridge.
 */
#ifndef TELEMETRY_H
#define TELEMETRY_H

#include "bq25756.h"
#include "ina228.h"
#include "load_mgr.h"
#include "bms_can.h"
#include <stddef.h>
#include <stdint.h>

typedef struct {
    const char      *board_name;
    uint32_t         uptime_s;
    bq25756_telem_t  chg;
    uint8_t          num_loads;
    ina228_reading_t load[2];
    load_state_t     load_state[2];
    bms_data_t       bms;
    int8_t           board_temp_c;
} pmb_snapshot_t;

typedef enum {
    CLI_CMD_NONE = 0,
    CLI_CMD_STATUS,
    CLI_CMD_LOAD_SET,   /* arg0 = ch (1/2), arg1 = 0/1 */
    CLI_CMD_SET_CV_MV,  /* arg0 = mv */
    CLI_CMD_SET_ICHG,   /* arg0 = ma */
    CLI_CMD_SET_MPPT,   /* arg0 = 0/1 */
    CLI_CMD_CLEAR_FLT,  /* arg0 = ch (0=all,1,2) */
    CLI_CMD_UNKNOWN,
} cli_cmd_type_t;

typedef struct {
    cli_cmd_type_t type;
    int32_t arg0;
    int32_t arg1;
} cli_cmd_t;

int telemetry_format_json(char *buf, size_t cap, const pmb_snapshot_t *snap);
cli_cmd_t telemetry_parse_cmd(const char *line);

#endif /* TELEMETRY_H */
