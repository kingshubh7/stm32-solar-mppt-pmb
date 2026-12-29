/**
 * @file rs485_dma.h
 * @brief Half-duplex RS485 Modbus RTU UART+DE DMA driver (STM32G0 USART2 + PF0 DE).
 *
 * Pure portable state machine: plug in HAL_UARTEx_ReceiveToIdle_DMA(),
 * HAL_UART_Transmit_DMA(), and GPIO DE write callbacks on STM32, or mock
 * callbacks for host unit testing (-std=c11 -Wall -Wextra -Werror).
 */
#ifndef RS485_DMA_H
#define RS485_DMA_H

#include "modbus_rtu.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RS485_BUF_SIZE  128U

typedef struct {
    void (*set_de)(void *ctx, bool tx_enable);
    int  (*start_rx_dma)(void *ctx, uint8_t *buf, uint16_t max_len);
    int  (*start_tx_dma)(void *ctx, const uint8_t *buf, uint16_t len);
    void *ctx;
} rs485_hw_ops_t;

typedef struct {
    modbus_slave_t *mb;
    rs485_hw_ops_t  hw;
    uint8_t         rx_buf[RS485_BUF_SIZE];
    uint8_t         tx_buf[RS485_BUF_SIZE];
    volatile bool   rx_ready;
    volatile uint16_t rx_len;
    volatile bool   tx_busy;
    uint32_t        frames_ok;
    uint32_t        frames_err;
} rs485_dma_t;

void rs485_dma_init(rs485_dma_t *r, modbus_slave_t *mb, const rs485_hw_ops_t *hw);
/* Call from HAL_UARTEx_RxEventCallback(huart, Size) */
void rs485_dma_on_rx_idle(rs485_dma_t *r, uint16_t size);
/* Call from HAL_UART_TxCpltCallback(huart) — drops DE cleanly and re-arms RX DMA */
void rs485_dma_on_tx_cplt(rs485_dma_t *r);
/* Call from HAL_UART_ErrorCallback(huart) — recovers cleanly into RX mode */
void rs485_dma_on_error(rs485_dma_t *r);
/* Call in main loop; returns true if a valid Modbus frame was processed */
bool rs485_dma_poll(rs485_dma_t *r);

#endif /* RS485_DMA_H */
