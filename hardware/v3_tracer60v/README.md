# STM32G0B1 Tracer2606BP-Class MPPT Controller (v3.0)

- **Enclosure target:** **114 × 95 mm** 4-layer FR-4 (2 oz outer / 1 oz inner, ENIG) with **`R_NT1` (`0 Ω 1206`) star-ground tie** (`In1.Cu GND` ↔ `B.Cu PGND`), potted IP67/IP68 housing.
- **PV Input:** **60 V cold Voc** (`46 V` @ 25 °C), `260 W @ 24 V` / `130 W @ 12 V`, `F1 15 A 72VDC` + `SMDJ60A` (`Vc = 96.8 V`) + `LM5050-1` (`100 V` transient ideal diode) + `CSD19532Q5B` (`100 V`, `4.9 mΩ`).
- **MPPT Power Stage:** STM32-driven **100 V synchronous buck** (`UCC27211DDAR` `120 V 4 A` driver + `2× CSD19532Q5B` + `22 µH` `Isat ≥ 16 A` shielded inductor) via `TIM1_CH1` (`PA8`, pin 28) / `TIM1_CH1N` (`PB13`, pin 25).
- **Bottom-edge pigtails (exact Tracer2606BP order):** `NTC` · `PV+ / PV-` · `BATT+ / BATT-` · `LOAD+ / LOAD-` · `COM (RS485 A/B, +5V_AUX 200 mA PPTC, GND)`.
- **Internal pre-potting debug:** `USB-C` (`TYPE-C-31-M-12`), `SWD`, `UART1`, and `FDCAN1` (`TCAN332GDR`).
- **Firmware:** Select `-DBOARD_PMB_V3_TRACER60V` (`pio run -e pmb_v3_tracer60v`).
- **Automated Checks:** `132` parts, `110/110` nets connected, `1471` tracks, `350` vias, `389` drills, `0` shorts (`< 0.085 mm`), `0` overlap/edge errors, `0` single-pin warnings.
