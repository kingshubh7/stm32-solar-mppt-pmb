# STM32G0B1 Solar PMB v2.0 — 24-60V PV / Dual <=26V / USB-C + ESP32

Dedicated standalone STM32Cube HAL C11 firmware package (only the drivers used by this board).

- **Hardware:** 134×118 mm, **24–60 V PV**, **25.6 V** 8S LiFePO4 (**6/12/18/24 Ah** auto `0.5C`), **24.8 V** `LM5145` reg bus (`≤26 V`) feeding Dual 10 A loads (`CH1 0x40` / `CH2 0x41`), `USB-C FS`, `ESP32-S3 UART2`, `FDCAN1`, 7 LEDs.

## Build & Host Test
```bash
make test                    # Compiles & runs host unit tests (-std=c11 -Wall -Wextra -Werror)
pio run -e pmb_v2_8s_dual -t upload
```

## Shared Tracer-Style Status LEDs (`drivers/status_leds.{h,c}`)
- **CHG (Green, `LED1`):** Off = Night · Slow 1 Hz = MPPT Bulk · Solid = CV/Float · Fast 4 Hz = BMS Wake
- **ALERT (Yellow, `PB5` pin 44):** Slow 1 Hz = Derate / CH2 Shed / OCP Warn · Double-flash = BMS Timeout
- **ALARM (Orange, `PB8` pin 47):** Slow 1 Hz = LVD / Bat Temp Cut / PV UV · Fast 4 Hz = Bat OV Warn
- **FAULT (Red, `PB9` pin 48):** Fast 4 Hz = PV OV Danger / SCP · Solid = Overtemp · Double-flash = I2C / Lockout
