/**
 * @file i2c_bus.h
 * @brief Hardware-agnostic I2C bus interface so drivers compile cleanly on
 *        both STM32Cube HAL and host-side unit tests (mock I2C).
 */
#ifndef I2C_BUS_H
#define I2C_BUS_H

#include <stddef.h>
#include <stdint.h>

typedef enum {
    PMB_OK = 0,
    PMB_ERR_IO = -1,
    PMB_ERR_PARAM = -2,
    PMB_ERR_DEVICE = -3,
} pmb_status_t;

typedef struct pmb_i2c_bus {
    void *ctx;
    int (*write_reg)(void *ctx, uint8_t addr7, uint8_t reg, const uint8_t *data, size_t len);
    int (*read_reg)(void *ctx, uint8_t addr7, uint8_t reg, uint8_t *data, size_t len);
} pmb_i2c_bus_t;

#endif /* I2C_BUS_H */
