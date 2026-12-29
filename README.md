# STM32G0B1 Solar MPPT Power Management Suite (v5.6)

Open-hardware **STM32G0B1CBT6** (non-`N`, LQFP-48) Solar MPPT Power Management suite featuring **3 fully routed 4-layer PCBs** (`0` shorts, `0` DRC errors), modular STM32Cube HAL C11 firmware, standalone per-board firmware packages, an **ESP32-S3 companion Wi-Fi dashboard**, and an offline **Android APK + Web Suite** with 3D PCB/Gerber viewers and a real-life 3D solar simulator.

- **Interactive Web Suite (GitHub Pages):** enable Pages from `main` → `/docs` (`docs/index.html`)
- **Latest APK & ZIP Bundles:** see **GitHub Releases → `v5.6`** (`STM32_Solar_PMB_v5.6_Suite.apk`, `stm32_solar_pmb_v3_firmware.zip`, `stm32_solar_pmb_firmware.zip`, `esp32s3_dashboard.zip`)

## Board Comparison (All Upgraded to v5.0+ Power Targets)

| Feature | `v1.0` Single 10A | `v2.0` Dual 10A + USB-C | `v3.0` Tracer60V (EPEVER-class) |
| :--- | :--- | :--- | :--- |
| **Size / Layers** | `116 × 104 mm`, 4L FR-4 | `134 × 118 mm`, 4L FR-4 | `114 × 95 mm`, 4L FR-4 (potted box) |
| **Routing Audit** | `115/115` nets, `0` shorts, **`R_NT1` star tie** | `149/149` nets, `0` shorts, **`R_NT1` star tie** | `110/110` nets, `0` shorts, **`R_NT1` star tie** |
| **PV Input** | **24–60 V** cold (`SMDJ60A` + `LM5050-1` + `100 V` FETs) | **24–60 V** cold | **24–60 V** cold |
| **Battery** | **25.6 V** 8S LiFePO4 (**6 / 12 / 18 / 24 Ah**, auto `0.5C` limit) | Same | Same |
| **Regulated Output** | **24.80 V** (`≤ 26.0 V` max via `LM5145RGYR`), 1×10 A | **24.80 V** (`≤ 26.0 V` max), 2×10 A | **24.80 V** (`≤ 26.0 V` max), 1×10 A |
| **MPPT Stage** | `BQ25756` + `INA228` | `BQ25756` + dual `INA228` | `UCC27211DDAR` `100 V` sync buck (`TIM1 PA8/PB13`) |
| **Comms** | `FDCAN1`, `UART1` (`J5`) | `FDCAN1`, `USB-C`, `UART2` (`J11`) | **`RS485 Modbus RTU DMA`** (`J_COM`), `FDCAN1`, int `USB-C` |
| **Status LEDs** | 6 Tracer-style (`CHG`/`BAT`/`LOAD`/`ALERT`/`ALARM`/`FAULT`) | 7 LEDs (dual load) | 6 Tracer-style LEDs (`1 kΩ` series protected) |

## Repository Structure

```text
hardware/
  v1_single/          # KiCad 8 pro/sch/pcb, schematic_full.svg, BOM/CPL, Gerbers + ZIP
  v2_dual_usb/        # KiCad 8 v2 pro/sch/pcb, schematic_full_v2.svg, BOM/CPL, Gerbers + ZIP
  v3_tracer60v/       # KiCad 8 v3 pro/sch/pcb, schematic_full_v3.svg, BOM/CPL, Gerbers + ZIP
firmware/             # Unified multi-board STM32Cube HAL C11 firmware (5 profiles + tests)
firmware_releases/    # Split standalone per-board firmware packages (v1, v2, v3)
esp32s3_dashboard/    # Offline ESP32-S3 AP + Web UI (http://192.168.4.1) + REST API
android_app/          # Pure Java/WebView Android APK source (no Gradle/AndroidX/INTERNET)
docs/                 # Architecture notes + GitHub Pages offline suite (index.html)
scripts/              # Reproducible Python PCB, Gerber, autorouter, and APK scripts
```

## Tracer-Style Status LEDs (Shared Pins Across v1 / v2 / v3)

- **CHG (Green):** Off = Night · Slow 1 Hz = MPPT Bulk · Solid = CV/Float · Fast 4 Hz = BMS Wake
- **ALERT (Yellow, `PB5` pin 44):** Slow 1 Hz = Derate / CH2 Shed / OCP Warn · Double = BMS Timeout
- **ALARM (Orange, `PB8` pin 47):** Slow 1 Hz = LVD / Temp Cut / PV UV · Fast 4 Hz = Bat OV Warn
- **FAULT (Red, `PB9` pin 48):** Fast 4 Hz = PV OV / SCP · Solid = Overtemp · Double = I2C / Lockout

## Build & Verify

### Firmware (STM32G0B1CBT6)
```bash
# Host unit tests (-std=c11 -Wall -Wextra -Werror)
make -C firmware test-all
make -C firmware_releases/firmware_v3_tracer60v test

# PlatformIO target upload (PC)
pio run -d firmware -e pmb_v3_tracer60v -t upload
```

### ESP32-S3 Companion Wi-Fi Dashboard
```bash
pio run -d esp32s3_dashboard -e esp32s3_v1_uart  -t upload   # v1.0 J5 (115200 8N1)
pio run -d esp32s3_dashboard -e esp32s3_v2_j11   -t upload   # v2.0 J11 (115200 8N1)
pio run -d esp32s3_dashboard -e esp32s3_v3_rs485 -t upload   # v3.0 J_COM + MAX3485 (DE=GPIO16, 9600 8N1)
```

## Verification Summary (v5.6)
- **Independent PCB Audit (`.kicad_pcb` direct parse):** `v1.0` (`150` parts, `1795` trk, `420` via), `v2.0` (`185` parts, `2423` trk, `570` via), `v3.0` (`132` parts, `1471` trk, `350` via) — **`0` shorts `< 0.085 mm`**, **`0` out-of-board items**, **`0` ungrounded `PGND` pads**, **100% nets connected**, **`6/6`, `7/7`, `6/6` LEDs** with `1 kΩ` series resistors, `LM5145RGYR` `300k/10k` (`24.80 V ≤ 26 V`), and **`R_NT1` (`0 Ω 1206`) star-ground tie** bridging `In1.Cu GND` ↔ `B.Cu PGND` on all 3 boards!
- **DFM note (honest check):** Some via-to-trace gaps sit in `0.094–0.12 mm` (`3.7–4.7 mil`, passes JLCPCB 4L `≥ 0.09 mm` spec with `0` shorts); optionally relax to `≥ 0.127 mm` (`5 mil`) in KiCad before high-volume production.
- **STM32 Cortex-M0+ Thumb (`clang --target=arm-none-eabi -mcpu=cortex-m0plus -mthumb -Werror` vs official `STM32CubeG0` HAL):** `v1.0`, `v2.0`, `v3.0` (`main.c`, all drivers, and 21 HAL modules) compiled cleanly; `v3_combined.o` has `0` non-AEABI unresolved symbols (`78.6 KB` text / `1.15 KB` bss before `--gc-sections`).
- **v3.0 Bring-up Fixes Applied:** `LOAD_STATE_TRIPPED_UVCO`, `SysTick_Handler()`, `PA7` (pin 18) `LOAD_FLT_I`, and `DMA_IT_HT` disabled for clean Modbus IDLE-line RX DMA.
- **ESP32-S3 End-to-End C++ Loopback:** `pmb_link.h` (`v3.0`) verified directly against real C `modbus_rtu.c` + `rs485_dma.c` slave (`DE` toggling, 21-reg read, `FC06` writes, `/api/status` JSON, 5 s timeout); `main.cpp` syntax-checked for all 3 targets.
- **Note:** `v1.0`/`v2.0` `app/main.c` have tested `status_leds` & `soc_pack` drivers in `drivers/`, though their main loops still use the stub `hw_flt = false` & OCV fallback (fully wired in `v3.0`). Final flashable STM32 `.elf`/`.bin` and ESP32-S3 `.bin` binaries should be built with `STM32CubeIDE` / `PlatformIO` on PC. Verify `I2C1.Timing` (`0x10B17DB5`) in CubeMX on bring-up.
