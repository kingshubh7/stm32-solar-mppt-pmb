# STM32G0B1 Solar PMB v3.0 — Tracer60V / 25.6V / <=26V Out + Modbus

Dedicated standalone STM32Cube HAL C11 firmware package (only the drivers used by this board).

- **Hardware:** 114×95 mm potted aluminum box, **24–60 V PV**, **25.6 V** 8S LiFePO4 (**6/12/18/24 Ah** auto `0.5C`), **24.8 V** `LM5145` reg out (`≤26 V`), `100 V` sync buck (`UCC27211DDAR` `TIM1 PA8/PB13`), **`RS485 Modbus RTU DMA`** (`USART2 PA2/PA3 + PF0 DE`, `drivers/rs485_dma.{h,c}`), **`FDCAN1`** (`PD0/PD1`, 500 kbps), `INA228` `0x40/0x41`, 6 LEDs.
- **Companion Wi-Fi Dashboard:** Pair `J_COM` via `MAX3485`/`SP3485` (`DE/RE=GPIO16`) with `esp32s3_dashboard` (`pio run -e esp32s3_v3_rs485`).
- **CubeMX notes on bring-up:** `app/main.c` initializes 64 MHz PLL, `GPIO` (incl. `PA7 LOAD_FLT_I`), `DMA1`, `I2C1`, `USART1`, `USART2` RS485 DMA, `TIM1`, `FDCAN1`, and `IWDG`. Verify `I2C1.Timing` in CubeMX and attach optional `USB CDC FS` (`PA11/PA12`) or `ADC1` (`TPS_IMON` / board NTCs) if required.

## Build & Host Test
```bash
make test                    # Compiles & runs host unit tests (-std=c11 -Wall -Wextra -Werror)
pio run -e pmb_v3_tracer60v -t upload
```

## Shared Tracer-Style Status LEDs (`drivers/status_leds.{h,c}`)
- **CHG (Green, `LED1`):** Off = Night · Slow 1 Hz = MPPT Bulk · Solid = CV/Float · Fast 4 Hz = BMS Wake
- **ALERT (Yellow, `PB5` pin 44):** Slow 1 Hz = Derate / CH2 Shed / OCP Warn · Double-flash = BMS Timeout
- **ALARM (Orange, `PB8` pin 47):** Slow 1 Hz = LVD / Bat Temp Cut / PV UV · Fast 4 Hz = Bat OV Warn
- **FAULT (Red, `PB9` pin 48):** Fast 4 Hz = PV OV Danger / SCP · Solid = Overtemp · Double-flash = I2C / Lockout
