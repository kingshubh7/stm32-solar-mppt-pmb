# Modular STM32Cube HAL Firmware — Multi-Board Solar MPPT PMB

Supports **this v1.0 board**, **new v2.0 dual-load + USB-C + ESP32-S3 board**, and ready **4S/16S templates** from a single codebase (`boards/board_config.h`).

## Supported Board Profiles
| Profile Flag | Target Hardware | Pack | Loads | Extras |
| :--- | :--- | :--- | :--- | :--- |
| `BOARD_PMB_V1_8S` | v1.0 (116×104 mm) | 24–60 V PV, 8S 25.6 V LiFePO4, 24.8 V out | 1× 10 A (`0x40`) | FDCAN1, USART1, 6 Status LEDs |
| `BOARD_PMB_V2_8S_DUAL` | **v2.0 (134×118 mm)** | 24–60 V PV, 8S 25.6 V LiFePO4, 24.8 V out | **2× 10 A** (`0x40` crit / `0x41` shed) | USB-C FS, ESP32-S3 UART2, FDCAN1, 7 Status LEDs |
| `BOARD_PMB_V3_TRACER60V` | **v3.0 (114×95 mm)** | 24–60 V PV, 8S 25.6 V LiFePO4, 24.8 V out | 1× 10 A | 100 V sync buck, **RS485 Modbus DMA**, FDCAN1, 6 Status LEDs |
| `BOARD_PMB_CUSTOM_4S` | Template | 4S LiFePO4 (14.4 V CV) | 1× 10 A | Ready to tune |
| `BOARD_PMB_CUSTOM_16S` | Template | 16S LiFePO4 (57.6 V CV) | 2× 10 A | Ready to tune |

## Tracer-Style Status LEDs (`drivers/status_leds.{h,c}`)
Shared across **v1.0, v2.0, and v3.0** (`1 kΩ` series resistors on all LEDs):
- **CHG (Green, `LED1`):** Off = Night · Slow 1 Hz = MPPT Bulk · Solid = CV/Float · Fast 4 Hz = BMS Wake
- **ALERT (Yellow, `PB5` pin 44):** Slow 1 Hz = Temp Derate / CH2 Shed / OCP Warn · Double-flash = BMS Timeout
- **ALARM (Orange, `PB8` pin 47):** Slow 1 Hz = LVD / Bat Temp Cutoff / PV UV · Fast 4 Hz = Bat OV Warn
- **FAULT (Red, `PB9` pin 48):** Fast 4 Hz = PV OV Danger / SCP · Solid = Overtemp Shutdown · Double-flash = OCP Lockout / I2C Fault

## Build & Test
```bash
# Run host unit tests for ALL 4 board profiles (uses gcc, zero hardware needed!)
make test-all

# Build firmware for STM32G0B1CBT6 via PlatformIO (ST-Link upload)
pio run -e pmb_v1_8s
pio run -e pmb_v2_8s_dual
pio run -e pmb_v2_8s_dual -t upload
```

## UART / ESP32-S3 Bridge CLI (`115200 8N1`)
- `status` — Immediate telemetry dump (JSON emitted every 1 s automatically)
- `load 1 on|off` / `load 2 on|off` — Enable/disable critical or aux load channel
- `cv <mv>` — Update CV target (clamped safely to hardware FB band)
- `ichg <ma>` — Update fast-charge current limit
- `mppt on|off` — Toggle automatic solar MPPT
- `clear [ch]` — Clear OCP/LOCKOUT fault latch

> **Bring-up note:** Before connecting live 8S LiFePO4 cells, double-check `BQ25756` bit positions/LSB scaling against your exact TI `SLUS*` datasheet revision and wire `FLT_I` GPIOs into `hw_flt` inside `app/main.c`.
