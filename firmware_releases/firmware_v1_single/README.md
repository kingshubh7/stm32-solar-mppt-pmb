# STM32G0B1 Solar PMB v1.0 — 24-60V PV / 25.6V / <=26V Out Firmware

Dedicated standalone STM32Cube HAL C11 firmware package (only the drivers used by this board).

- **Hardware:** 116×104 mm, **24–60 V PV**, **25.6 V** 8S LiFePO4 (**6/12/18/24 Ah** auto `0.5C`), **24.8 V** `LM5145` reg out (`≤26 V`), `BQ25756 @ 0x6B` (`ACUV 23.83 V / ACOV 59.87 V`), `INA228 @ 0x40`, `FDCAN1`, 6 LEDs.

## Build & Host Test
```bash
make test                    # Compiles & runs host unit tests (-std=c11 -Wall -Wextra -Werror)
pio run -e pmb_v1_8s -t upload
```

## Shared Tracer-Style Status LEDs (`drivers/status_leds.{h,c}`)
- **CHG (Green, `LED1`):** Off = Night · Slow 1 Hz = MPPT Bulk · Solid = CV/Float · Fast 4 Hz = BMS Wake
- **ALERT (Yellow, `PB5` pin 44):** Slow 1 Hz = Derate / CH2 Shed / OCP Warn · Double-flash = BMS Timeout
- **ALARM (Orange, `PB8` pin 47):** Slow 1 Hz = LVD / Bat Temp Cut / PV UV · Fast 4 Hz = Bat OV Warn
- **FAULT (Red, `PB9` pin 48):** Fast 4 Hz = PV OV Danger / SCP · Solid = Overtemp · Double-flash = I2C / Lockout
