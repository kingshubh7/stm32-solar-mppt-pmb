# STM32G0B1 Solar MPPT PMB **v2.0** (Dual-Load + USB-C + ESP32-S3)

Upgraded 4-layer PCB (**134 × 102 mm**, 2 oz outer / 1 oz inner, ENIG) sharing the proven v1.0 8S LiFePO4 buck-boost MPPT power stage while adding:
- **Dual Independent Smart High-Side Load Channels (2× 10 A):**
  - **CH1 (`J3` / `U4` / `U7` INA228 `0x40`):** Critical/priority load.
  - **CH2 (`J9` / `U9` / `U10` INA228 `0x41`):** Sheddable auxiliary load (auto-shed on low SoC/voltage!).
- **Native USB-C Debug / Telemetry / 5 V Backup Power (`J10`):**
  - `CC1`/`CC2` 5.1 kΩ sink pull-downs, `USBLC6-2SC6` ESD array, `PA11`/`PA12` native STM32G0B1 USB FS, `TLV75533PDBVR` 3.3 V LDO + `SS14` back-feed-blocking Schottky OR so MCU can be flashed/powered over USB-C alone.
- **ESP32-S3 Cloud Telemetry Header (`J11`, 1×8):** `+3V3`, `GND`, `UART2_TX` (`PA2`), `UART2_RX` (`PA3`), `I2C1_SCL`, `I2C1_SDA`, `ESP_WAKE` (`PB10`), `ESP_RST` (`PB11`).

**Automated Checks:** `162` parts, `72` tracks, `62` vias, **0 courtyard/edge errors**, **0 single-pin warnings**, **120 drill hits**.
**Firmware:** Compile with `BOARD_PMB_V2_8S_DUAL` profile in `../firmware/` (`pio run -e pmb_v2_8s_dual`).
