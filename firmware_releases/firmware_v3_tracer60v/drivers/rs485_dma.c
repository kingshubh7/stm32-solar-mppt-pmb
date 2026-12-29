/**
 * @file rs485_dma.c
 * @brief Half-duplex RS485 Modbus RTU DMA turnaround state machine.
 */
#include "rs485_dma.h"

void rs485_dma_init(rs485_dma_t *r, modbus_slave_t *mb, const rs485_hw_ops_t *hw) {
    r->mb = mb;
    r->hw = *hw;
    r->rx_ready = false;
    r->rx_len = 0U;
    r->tx_busy = false;
    r->frames_ok = 0U;
    r->frames_err = 0U;
    if (r->hw.set_de) {
        r->hw.set_de(r->hw.ctx, false); /* Default: RX listen mode */
    }
    if (r->hw.start_rx_dma) {
        (void)r->hw.start_rx_dma(r->hw.ctx, r->rx_buf, (uint16_t)RS485_BUF_SIZE);
    }
}

void rs485_dma_on_rx_idle(rs485_dma_t *r, uint16_t size) {
    if (size > RS485_BUF_SIZE) {
        size = RS485_BUF_SIZE;
    }
    if (!r->tx_busy && size >= 4U) {
        r->rx_len = size;
        r->rx_ready = true;
    } else if (!r->tx_busy && r->hw.start_rx_dma) {
        (void)r->hw.start_rx_dma(r->hw.ctx, r->rx_buf, (uint16_t)RS485_BUF_SIZE);
    }
}

void rs485_dma_on_tx_cplt(rs485_dma_t *r) {
    /* Wait for TC (Transmission Complete) IRQ on STM32 so final stop bit is sent before DE drops! */
    if (r->hw.set_de) {
        r->hw.set_de(r->hw.ctx, false);
    }
    r->tx_busy = false;
    if (r->hw.start_rx_dma) {
        (void)r->hw.start_rx_dma(r->hw.ctx, r->rx_buf, (uint16_t)RS485_BUF_SIZE);
    }
}

void rs485_dma_on_error(rs485_dma_t *r) {
    r->frames_err++;
    r->rx_ready = false;
    r->tx_busy = false;
    if (r->hw.set_de) {
        r->hw.set_de(r->hw.ctx, false);
    }
    if (r->hw.start_rx_dma) {
        (void)r->hw.start_rx_dma(r->hw.ctx, r->rx_buf, (uint16_t)RS485_BUF_SIZE);
    }
}

bool rs485_dma_poll(rs485_dma_t *r) {
    if (!r->rx_ready || r->tx_busy) {
        return false;
    }
    uint16_t len = r->rx_len;
    r->rx_ready = false;

    size_t resp_len = modbus_handle_frame(r->mb, r->rx_buf, (size_t)len,
                                          r->tx_buf, sizeof(r->tx_buf));
    if (resp_len > 0U) {
        r->frames_ok++;
        r->tx_busy = true;
        if (r->hw.set_de) {
            r->hw.set_de(r->hw.ctx, true); /* Drive RS485 A/B */
        }
        if (r->hw.start_tx_dma &&
            r->hw.start_tx_dma(r->hw.ctx, r->tx_buf, (uint16_t)resp_len) == 0) {
            return true;
        }
        /* TX start failed -> safely return to RX listen */
        r->tx_busy = false;
        r->frames_err++;
        if (r->hw.set_de) {
            r->hw.set_de(r->hw.ctx, false);
        }
    } else {
        r->frames_err++;
    }
    if (r->hw.start_rx_dma) {
        (void)r->hw.start_rx_dma(r->hw.ctx, r->rx_buf, (uint16_t)RS485_BUF_SIZE);
    }
    return false;
}
