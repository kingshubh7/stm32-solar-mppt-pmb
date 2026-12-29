# STM32G0B1 8S LiFePO4 Solar MPPT Power Management Board (v1.0)

**Selected Architecture (Best-Option Build):**
- **Battery:** 8S LiFePO4 (25.6 V nominal, **28.8 V normal CV** via I2C, **29.18 V** hardware FB ceiling). *External 8S cell-level balancing BMS required.*
- **Solar Input:** **24–60 V** cold-weather max (`SMDJ60A` + `LM5050-1` + `100 V CSD19532Q5B` FETs).
- **Regulated Output:** **24.80 V** (`≤ 26.0 V` max via `LM5145RGYR` `300k/10k` buck feeding `TPS48110-Q1` 10 A load).
- **Charger:** TI **`BQ25756RRVR`** 4-switch synchronous buck-boost MPPT (`0x6B`), 4× **`BSC040N08NS5`** (80 V, 4.0 mΩ), 10 µH shielded inductor (`Isat >= 22 A`), external switchable **10.0 V `DRV_SUP`**.
- **Load Output:** Switched battery bus (20–29.2 V, **10 A continuous**), TI **`TPS48110-Q1`** smart high-side driver + `BSC040N08NS5` (+ DNP parallel `Q6B`) + `SS510` freewheel + TI **`INA228`** 20-bit I2C Coulomb/energy counter (`0x40`).
- **Supervisor MCU:** ST **`STM32G0B1CBT6`** (standard GP **non-`N`** LQFP-48! Pin 30=`PC6`, Pin 31=`PC7`) + TI **`TCAN332GDR`** 3.3 V CAN FD transceiver for smart BMS comms.
- **PCB:** **116 × 104 mm**, 4-layer FR-4 (**2 oz outer / 1 oz inner**, ENIG), keyed `XT60PW-M` (PV/BAT) & `XT60PW-F` (Load), **`R_NT1` (`0 Ω 1206`) star-ground tie** (`In1.Cu GND` ↔ `B.Cu PGND`).

## Files in This Project
- `stm32_solar_pmb.kicad_pro` — KiCad 8 project & netclasses (`HV_Power_15A`, `HV_Power_10A`, `Kelvin_Sense`)
- `stm32_solar_pmb.kicad_sch` — KiCad 8 schematic (Blocks A–F, embedded symbols & global net labels)
- `stm32_solar_pmb.kicad_pcb` — KiCad 8 4-layer PCB (footprints, pads, thermal vias, `In1.Cu` GND plane, `B.Cu` PGND pour, primary copper routes, silkscreen)
- `bom_jlcpcb.csv` — Complete JLCPCB BOM
- `cpl_jlcpcb.csv` — Pick-and-place centroids
- `preview.html` — Interactive PCB layout, net highlighter & BOM viewer

## Key Verified Design Equations
- `BQ25756 FB`: `1.536 V × (1 + 180k / 10k) = 29.184 V` (hardware ceiling)
- `BQ25756 ACUV/ACOV`: `909k / 49.9k / 28.7k` → `V_ACUV ≈ 13.8 V`, `V_ACOV ≈ 41.3 V`
- `BQ25756 ICHG/ILIM`: `R4 = 4.99k` (`10.0 A`), `R5 = 3.32k` (`15.0 A`)
- `LM5164 #1 (3.3 V)`: `1.2 V × (1 + 174k / 100k) = 3.29 V`, `RON = 27.4k` (~300 kHz), `UVLO = 15.1 V on / 14.1 V off`
- `LM5164 #2 (10.0 V DRV_SUP)`: `1.2 V × (1 + 732k / 100k) = 9.98 V`, `RON = 82.5k` (~303 kHz), MCU-gated `DRV_EN`
- `TPS48110-Q1 UVLO/OV`: `931k / 23.2k / 35.7k` → `V_UV ≈ 19.8 V`, `V_OV ≈ 32.7 V`
- `TPS48110-Q1 IMON`: `R_SNS = 2 mΩ`, `R_SET = 100 Ω`, `R_IMON = 10 kΩ` → `15 A ≈ 2.70 V`

## Mandatory Pre-Fabrication Checklist (Open in KiCad 8/9!)
This PCB was generated programmatically as a complete structural & routed starter layout (**automated overlap errors: 0**, **single-pin warnings: 0**). **Before ordering fabrication**, open `stm32_solar_pmb.kicad_pro` in KiCad and complete:
1. **Finish remaining signal routing & run full DRC/ERC:** All high-current spines, gate drives, `In2.Cu` rails, and primary `I2C1`/Kelvin routes are placed; complete remaining low-current GPIO/ADC/header nets with KiCad's interactive router or freerouting, then refill zones (`B`).
2. **Verify exact datasheet footprints & resistor tables:**
   - `U1` (`BQ25756RRVR`): Confirm `R_FSW` (`R3 = 110k`) vs. latest TI `FSW_SYNC` resistor curve for 300 kHz, and `K_ILIM` factor for `R_AC = 2 mΩ`.
   - `U4` (`TPS48110-Q1`): Confirm exact orderable `DGX-19` footprint/pin-16 gap and verify `R26`/`R27` (`IWRN`/`ISCP`) for ~12 A warning / ~28 A fast SCP.
   - `U2` (`STM32G0B1CBT6`): Order **non-`N`** suffix so pins 30/31 are `PC6`/`PC7` (not `VDDIO2`/`VSS`).
   - `L1` (`10 µH`), `L2`/`L3` (`22 µH`): Replace `_EQ` placeholder MPNs with stocked LCSC/JLCPCB exact MPNs matching `Isat` & footprint pads.
   - `J1–J3` (`XT60PW-M/F`): Cross-check Amass PCB mechanical drawing drill sizes (`3.0 mm` power pins, `7.2 mm` pitch) and anchor slot locations.
3. **Add silkscreen polarity (`+` / `-`) check next to `J1–J3`, `C_E1`, `C_E2`, and `D1`/`D2`**, plus optional `ESD` diodes on CAN (`PESD1CAN`) and test points for `SW1`, `SW2`, `3V3`, `10V_DRV`, `VBAT`, `VAC`.
4. **First Bring-Up:** Power initially from a current-limited bench supply (24 V, 0.5 A limit) **without** battery or solar; verify `3.3 V`, `DRV_EN -> 10.0 V`, I2C ACK on `0x6B` & `0x40`, then test load switch & CV voltage ceiling (`28.8 V`) before connecting live 8S LiFePO4 cells.
