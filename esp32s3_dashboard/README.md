# ESP32-S3 Companion Wi-Fi Dashboard (v1.0 / v2.0 / v3.0)

Offline Wi-Fi Access Point + Live Web Dashboard (`http://192.168.4.1`, password `solarpmb25`) + REST JSON API (`/api/status`, `/api/cmd?c=...`) supporting **all 3 STM32 Solar PMB boards**.

## Wiring Tables

### v1.0 Single 10A (`J5` UART1 — `115200 8N1`)
| ESP32-S3 | STM32 PMB v1.0 `J5` |
| :--- | :--- |
| `3V3` / `GND` | Pin 1 `+3V3` / Pin 4 `GND` |
| `GPIO18` (RX) | Pin 2 `UART1_TX` |
| `GPIO17` (TX) | Pin 3 `UART1_RX` |

### v2.0 Dual+USB-C (`J11` Dedicated ESP32-S3 Header — `115200 8N1`)
| ESP32-S3 | STM32 PMB v2.0 `J11` |
| :--- | :--- |
| `3V3` / `GND` | Pin 1 `+3V3` / Pin 2 `GND` |
| `GPIO18` (RX) | Pin 3 `UART2_TX` |
| `GPIO17` (TX) | Pin 4 `UART2_RX` |
| Optional `SDA`/`SCL`/`WAKE`/`RST` | Pins 5–8 |

### v3.0 Tracer60V (`J_COM` RS485 Modbus RTU — `9600 8N1`)
Use a `3.3 V` RS485 module (`MAX3485` / `SP3485`) powered from `+5V_AUX_OUT` (via `3.3 V` reg) or ESP32 `3V3`:
| ESP32-S3 | RS485 Module | Tracer `J_COM` |
| :--- | :--- | :--- |
| `GPIO18` (RX) | `RO` | — |
| `GPIO17` (TX) | `DI` | — |
| `GPIO16` | `DE` + `~RE` tied | — |
| — | `A` / `B` | Pin 1 `RS485_A` / Pin 2 `RS485_B` |
| `5V` *(or buck)* / `GND` | `GND` | Pin 3 `+5V_AUX_OUT` (200 mA max) / Pin 4 `GND` |

## Build & Flash
```bash
pio run -e esp32s3_v1_uart  -t upload
pio run -e esp32s3_v2_j11   -t upload
pio run -e esp32s3_v3_rs485 -t upload
```

## REST API Examples
```bash
curl http://192.168.4.1/api/status
curl -X POST "http://192.168.4.1/api/cmd?c=load%201%20on"
curl -X POST "http://192.168.4.1/api/cmd?c=ah%2018"
curl -X POST "http://192.168.4.1/api/cmd?c=socoff%2020"
```
