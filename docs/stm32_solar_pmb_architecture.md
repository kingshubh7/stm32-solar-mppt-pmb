# STM32 Solar Power Management Board — Architecture, Schematic Plan & BOM

> [!IMPORTANT]
> **Critical Solar-to-Battery Voltage Check:** An **8S LiFePO4** battery charges up to **28.8–29.2 V** (3.60–3.65 V/cell). A solar panel rated **18–36 V Voc** has a maximum power point (**Vmp**) that frequently falls **below** 29.2 V (especially in warm weather or partial shade). A **buck-only** MPPT charger cannot charge in that region. This architecture uses a **4-switch synchronous buck-boost MPPT controller (`BQ25756`)** so charging works seamlessly whether the panel voltage is **above, equal to, or below** the battery voltage.

---

## 1. Design Specifications

| Parameter | Target Spec | Engineering Notes |
| :--- | :--- | :--- |
| **Battery Pack** | 8S LiFePO4 (25.6 V nominal) | CV charge: **28.8 V** recommended (29.2 V max); UVCO: 20.0–22.4 V (SW configurable). **Does not replace a cell-level BMS** for cell balancing. |
| **Solar Input** | 18–36 V Voc, 5–10 A (100–250 W) | Cold-weather Voc can rise ~10% (e.g., 36 V at 25 °C -> ~40 V at -10 °C). Keep **absolute cold Voc <= 40 V** to stay safely inside TVS and IC limits. |
| **Charging Topology** | 4-switch sync buck-boost + auto MPPT | Up to **10 A** continuous charge current (IC supports up to 20 A); 300 kHz switching. |
| **Output Load Rail** | Switched battery bus, 20–29.2 V | **10 A continuous** (~256 W nominal) via smart high-side N-FET driver with inrush/OCP/SCP. |
| **Supervisor MCU** | `STM32G0B1CBT6` (LQFP-48) | 64 MHz Cortex-M0+, 128 KB Flash, 144 KB SRAM, 3x I2C, 2x FDCAN, USB, 12-bit ADC. |
| **Auxiliary Rails** | 3.3 V (always-on) & 10.0 V (switchable) | Derived from diode-ORed `SOLAR`/`VBAT` via `LM5164` bucks (100 V rating, ~10.5 µA Iq). |
| **Target PCB** | 4-layer, ~100 mm x 80 mm (indicative) | 2 oz outer copper recommended for 10–15 A continuous paths and thermal spreading. |

---

## 2. System Block Diagram

```mermaid
flowchart LR
    PV["Solar Panel\n(18-36 V Voc, <=40 V cold,\n5-10 A, 100-250 W)"] --> PROT_PV["Fuse + SMCJ40A TVS\n+ EMI Pi Filter"]
    PROT_PV --> IDIODE["Ideal Diode\nLM74700-Q1 + 80V N-FET\n(Reverse Pol. & Night Block)"]
    IDIODE -->|"VAC_BUS"| CHG["BQ25756\n4-Switch Buck-Boost MPPT\n(4x 80V N-FET, 10 uH L)"]
    CHG <-->|"ACP/ACN, SRP/SRN\n2 mOhm Shunts"| BAT_PROT["Fuse + SMCJ33A TVS\n+ Battery Connector"]
    BAT_PROT <--> BAT["8S LiFePO4 Pack\n(25.6 V nom, 28.8 V CV,\nwith External Cell BMS)"]

    BAT_PROT -->|"VBAT_BUS"| LOAD_SW["TPS48110-Q1\nSmart High-Side Driver\n+ 80V N-FET + 2 mOhm"]
    LOAD_SW --> LOAD_MON["Optional INA228\n(85 V, 20-bit I2C)\nEnergy Meter"]
    LOAD_MON --> LOAD_OUT["Switched Load Out\n(20-29.2 V, 10 A max)"]

    IDIODE -->|"D_OR1"| AUX_IN["VIN_OR\n(18-40 V)"]
    BAT_PROT -->|"D_OR2"| AUX_IN
    AUX_IN --> BUCK_3V3["LM5164 #1\n3.3 V Always-On\n(<=1 A)"]
    AUX_IN --> BUCK_10V["LM5164 #2\n10.0 V DRV_SUP\n(MCU Gated)"]

    BUCK_10V -->|"DRV_SUP"| CHG
    BUCK_3V3 --> MCU["STM32G0B1CBT6\nSupervisor MCU"]

    MCU <-->|"I2C1 (0x6B / 0x40)"| CHG
    MCU <-->|"I2C1"| LOAD_MON
    MCU -->|"EN_LOAD, FLT_I, IMON"| LOAD_SW
    MCU -->|"EN_DRV_SUP"| BUCK_10V
    MCU -->|"SWD / UART / FDCAN / LEDs"| IO["Debug, Comms &\nStatus Headers"]
```

> [!NOTE]
> **Power-Path Tradeoff (`BQ25756` vs. `BQ25750`):** Here the load connects directly to `VBAT_BUS` via the `TPS48110-Q1` smart switch. That is the simplest, highest-efficiency option because load current never passes through an extra power-path FET during discharge. If you need to power the load directly from solar **without** a battery connected (or keep charge current isolated from load current), swap `BQ25756` for `BQ25750` (same 36-pin 5 x 6 mm VQFN `RRV` package, adds Direct Power Path control).

---

## 3. Core Engineering Calculations

### 3.1 Charger Current, Inductor & Ripple (`L = 10 µH`, `fsw = 300 kHz`)
At 250 W solar input with ~94% efficiency:
- **Max Battery Charge Current (25.6 V nom):**
  $$I_{\text{chg}} \approx \frac{250\,\text{W} \times 0.94}{25.6\,\text{V}} \approx 9.2\,\text{A} \quad (\text{design target: } 10\,\text{A max})$$
- **Worst-Case Buck Ripple (`Vin = 36 V`, `Vout = 25.6 V`, `D = 0.711`):**
  $$\Delta I_{L,\text{buck}} = \frac{(36 - 25.6) \times 0.711}{10\,\mu\text{H} \times 300\,\text{kHz}} \approx 2.46\,\text{A}_{pp}$$
- **Worst-Case Boost Current (`Vin = 18 V`, `Vout = 29.2 V`, `P = 250 W` -> `I_in ≈ 14.8 A`, `D = 0.384`):**
  $$\Delta I_{L,\text{boost}} = \frac{18 \times 0.384}{10\,\mu\text{H} \times 300\,\text{kHz}} \approx 2.30\,\text{A}_{pp}, \qquad I_{L,\text{pk}} \approx 14.8 + 1.15 \approx 16.0\,\text{A}$$
- **Inductor Rating Target:** **10 µH**, shielded metal-composite, **Isat >= 22 A**, **Irms >= 18 A**, **DCR <= 10 mΩ** (within `BQ25756`'s 2.2–15 µH compensation range). At 10 A RMS, DCR loss is <= 1.0 W; at 14.8 A boost input, <= 2.2 W.

### 3.2 Why 80 V MOSFETs + External 10 V `DRV_SUP`?
- **TVS Coordination:** `SMCJ40A` has `Vrwm = 40 V`, `Vbr = 44.4–49.1 V`, and **clamps at 64.5 V** (23.3 A, 10/1000 µs). That fits inside `LM74700-Q1` (65 V max), `BQ25756` (70 V max), and `LM5164` (100 V max), whereas 60 V MOSFETs would have almost zero avalanche margin during a surge. **80 V FETs (`BSC040N08NS5`)** give ~15.5 V headroom above peak TVS clamp.
- **Thermal Margin on `BQ25756`:** The internal `REGN` LDO is **5 V**. With four `BSC040N08NS5` FETs (`Qg = 43 nC` typ @ 10 V, `fsw = 300 kHz`):
  $$I_{\text{gate}} = 4 \times 43\,\text{nC} \times 300\,\text{kHz} \approx 51.6\,\text{mA}, \qquad P_{\text{gate}} \approx 0.52\,\text{W}$$
  Generating 51.6 mA inside the `BQ25756` QFN from a 36 V input would burn ~1.6 W in the IC package. Feeding **`DRV_SUP` from an external 10.0 V `LM5164` buck** (~88% efficient) keeps `BQ25756` cool **and** drives the 80 V FETs at full 10 V Vgs (`Rds(on) <= 4.0 mΩ` max -> ~0.40 W conduction loss per conducting FET at 10 A).

### 3.3 Current-Sense Shunts
| Rail | Part Value | Drop @ 10 A | Drop @ 15 A | Power @ Max | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Solar Input (`ACP/ACN`) | **2 mΩ**, 2512, 3 W, ±1% | 20 mV | 30 mV | 0.45 W @ 15 A | `BQ25756` supports 2–5 mΩ (50 mA/step w/ 2 mΩ) |
| Battery (`SRP/SRN`) | **2 mΩ**, 2512, 3 W, ±1% | 20 mV | — | 0.20 W @ 10 A | Kelvin-routed differential pair |
| Load (`TPS48110-Q1` `RSNS`) | **2 mΩ**, 2512, 3 W, ±1% | 20 mV | 30 mV | 0.45 W @ 15 A | `TPS48110` IMON < ±2% accuracy @ 30 mV; SCP trip set ~25–30 A |

### 3.4 Protection Thresholds (TVS & Fuses)
- **Solar Input:** **15 A** DC-rated fuse (>= 58 VDC) + `SMCJ40A` unidirectional TVS (`Vrwm = 40 V`, `Vc = 64.5 V`) + `LM74700-Q1` reverse-polarity (-65 V tolerant) & night reverse-current blocking (< 0.75 µs turn-off).
- **Battery Port:** **20 A** DC-rated fuse (>= 58 VDC) + `SMCJ33A` unidirectional TVS (`Vrwm = 33 V`, `Vc = 53.3 V`). Note: battery reverse-polarity protection relies on keyed connector (`XT60`/`XT90` or polarised terminal block) + fuse/TVS crowbar behavior, or we can add a back-to-back ideal diode if hot-swap error tolerance is needed.

---

## 4. Functional Schematic Plan (Blocks A–G)

### Block A — Solar Input & Ideal Diode (`LM74700-Q1`)
- Terminal block / `XT60` PV input -> Fuse `F1` (15 A DC) -> TVS `D1` (`SMCJ40A`) -> differential/bulk decoupling (low-ESR electrolytic + 100 nF/100 V X7R).
- `LM74700-Q1` drives `Q1` (`BSC040N08NS5`, 80 V, 4.0 mΩ) back-to-back? Single N-FET protects against both **reverse PV polarity** (down to -65 V) and **battery back-feeding panel at night**. `EN` tied high via divider or pulled low by STM32 for hard PV disconnect.
- Output feeds `VAC_BUS` and diode-OR `D_OR1` (60–100 V Schottky, e.g., `SS310` / `B3100`).

### Block B — Buck-Boost MPPT Charger (`BQ25756RRVR`, VQFN-36)
- **Power stage:** 4x `BSC040N08NS5` (`Q2`/`Q3` buck leg `SW1`, `Q4`/`Q5` boost leg `SW2`) + 10 µH shielded inductor `L1` + bootstrap caps `BTST1`/`BTST2` (100 nF/25 V X7R + optional Schottky bootstrap clamp) + 2.2 Ω gate resistors to dampen ringing.
- **Sensing:** `ACP`/`ACN` across `R_AC` (2 mΩ, 2512) with 10 Ω + 100 nF Kelvin RC filter; `SRP`/`SRN` across `R_BAT` (2 mΩ, 2512) with Kelvin RC filter.
- **Voltage/MPPT programming:**
  - `FB` / `FBG` divider set as standalone hardware **safety ceiling** of **29.2 V** (I2C overrides to **28.8 V** normal CV for longer LiFePO4 cycle life).
  - `ACUV` / `ACOV` resistor dividers: UV ~14 V rising, OV ~42 V falling (locks out bad panels before exceeding ratings).
  - `FSW_SYNC` resistor set for **300 kHz**.
  - `ICHG` / `ILIM_HIZ` hardware safety limits set to **10 A** charge / **15 A** input.
  - `TS` pin connected to **10 kΩ NTC thermistor** strapped to the battery pack (hardware cold/hot charge cutout: 0 °C to 45 °C for LiFePO4!).
  - `DRV_SUP` powered by **10.0 V** from `LM5164 #2`; `REGN` decoupled with 4.7 µF/16 V X7R.
- **Digital:** `I2C1` (`SCL`/`SDA`, 7-bit address **`0x6B`**), `INT` (active-low -> MCU EXTI), `CE` (active-low charge enable from MCU, pulled up by default so MCU verifies battery presence/temp before charging), `PG`, `STAT1`, `STAT2`.

### Block C — Battery Interface & Sensing
- Keyed high-current connector (`XT90` or 30 A screw terminal) -> Fuse `F2` (20 A DC) -> TVS `D2` (`SMCJ33A`) -> `VBAT_BUS` bulk bank (low-ESR electrolytics + 2.2 µF/50–100 V X7R ceramics).
- Diode-OR `D_OR2` (`SS310`) into `VIN_OR`.
- High-ratio resistor divider (e.g., 100 kΩ / 10 kΩ, <= 290 µA drain, or MOSFET-switched divider) to STM32 ADC as independent watchdog backup for pack voltage.

### Block D — Smart High-Side Load Switch (`TPS48110-Q1`)
- `VS` tied to `VBAT_BUS` (with small local RC + TVS if long inductive output harness).
- Drives `Q6` (`BSC040N08NS5`, 80 V, 4.0 mΩ); add **optional second parallel footprint `Q6B`** (DNP) for thermal headroom if running continuous > 10 A inside a sealed enclosure.
- Freewheeling Schottky diode (`SS510` / 60–100 V, 5 A) from `OUT` to `GND` to catch inductive load turn-off spikes!
- `R_SNS = 2 mΩ` (2512, 3 W) sets `IWRN` / `ISCP`:
  - Level-1 warning / breaker trip: **~12 A** (`TMR` capacitor ~10–50 ms for benign inrush).
  - Level-2 fast SCP trip: **~25–30 A** (~4–5 µs response time).
- `EN/UVLO` pulled up via divider (hardware UVCO floor ~20.0 V!) and pulled low via open-drain NPN/N-FET controlled by STM32 (`LOAD_EN`) for software UVCO (e.g., 22.0 V cutoff / 24.0 V hysteresis) and remote load control.
- `IMON` scaled by `R_IMON` to 0–3.3 V max (e.g., 15 A = 3.0 V) into STM32 ADC + clamp Schottky to 3.3 V. `FLT_I` -> STM32 EXTI.
- **Optional Block D2 (`INA228`, I2C `0x40`):** Place on `VBAT_BUS -> LOAD` (or reuse `R_SNS` / separate 2 mΩ shunt) if you want hardware 20-bit Coulomb counting (Wh/Ah energy accumulation) and 85 V margin independently of the STM32 ADC.

### Block E — Auxiliary Power Supplies (`2x LM5164DDAR`, HSOIC-8 PowerPAD)
- **Shared Input (`VIN_OR`):** `D_OR1` (from `VAC_BUS`) + `D_OR2` (from `VBAT_BUS`) -> small input filter (2.2 µF/100 V + 100 nF/100 V X7R). Works from either solar OR battery.
- **`LM5164 #1` (Always-On `3.3 V`):** Configured for **3.3 V @ up to 1 A** (`fsw` ~400 kHz, ~10.5 µA no-load Iq, shielded 22–33 µH inductor — confirm exact inductance against TI datasheet equation before layout). Powers `STM32G0B1`, I2C pull-ups, `INA228`, CAN transceiver (if populated).
- **`LM5164 #2` (Switchable `10.0 V DRV_SUP`):** Configured for **10.0 V @ up to 0.5 A**. `EN` driven by STM32 (`DRV_EN`, pulled down in sleep). Disabled at night when charging is idle to eliminate switching/bias losses.

### Block F — Supervisor MCU (`STM32G0B1CBT6`, LQFP-48)
- Internal 16/64 MHz HSI (or optional 8 MHz HSE footprint, DNP) + 32.768 kHz LSE footprint if RTC logging wanted.
- Decoupling: 100 nF per `VDD`/`VDDA` pin + 4.7 µF bulk + ferrite bead isolating `VDDA`/`VREF+`.
- Hardware watchdog (`IWDG`) enabled in firmware; `NRST` + `BOOT0` tactile buttons/test pads.
- **Pin Allocation Plan (preliminary):**
  - `I2C1` (4.7 kΩ pull-ups to 3.3 V): `BQ25756` (`0x6B`) + `INA228` (`0x40`) + expansion header (e.g., OLED).
  - `ADC1`: `IMON_LOAD`, `VBAT_DIV`, `VPV_DIV`, `NTC_BOARD`, `NTC_BAT` (backup read; primary hardware gate is on `BQ25756` `TS`).
  - `GPIO / EXTI`: `CHG_CE` (out), `CHG_INT` (in), `CHG_PG` (in), `CHG_STAT1/2` (in), `DRV_EN` (out), `LOAD_EN` (out), `LOAD_FLT` (in), `PV_IDIODE_EN` (out, optional), 3x status LEDs (PV/CHG, BAT/OK, LOAD/FLT).
  - `USART1`: Telemetry / CLI header (3.3 V TTL).
  - `FDCAN1`: Optional CAN transceiver (`TCAN1042` / `SN65HVD230`) footprint — **essential if integrating with a smart LiFePO4 BMS over CAN**.
  - `SWD`: 5-pin / Tag-Connect debug header (`SWDIO`, `SWCLK`, `NRST`, `3V3`, `GND`).

### Block G — Thermal & Mechanical
- 4x M3 mounting holes (grounded or isolated standoffs — specify before layout).
- NTC thermistor #2 on PCB near the `BQ25756` FET bridge so firmware can derate charge current above 75 °C board temperature.

---

## 5. Preliminary Bill of Materials (BOM)

| Ref | Component / Part Number | Package | Rating / Key Spec | Qty | Purpose / Notes |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `U1` | **TI `BQ25756RRVR`** | VQFN-36 (5x6 mm) | 4.2–70 V, 20 A, I2C, MPPT | 1 | Core 4-switch buck-boost charger (alt: `BQ25750RRVR` w/ Power Path) |
| `U2` | **ST `STM32G0B1CBT6`** | LQFP-48 (7x7 mm) | 64 MHz, 128 KB, 2x FDCAN, 3x I2C | 1 | Supervisor microcontroller |
| `U3` | **TI `LM74700QDBVRQ1`** | SOT-23-6 | 3.2–65 V op, -65 V rev, ideal diode | 1 | Solar reverse-polarity & night blocking |
| `U4` | **TI `TPS48110-Q1`** (or `TPS48111-Q1`) | Verify OPN/pkg* | 3.5–80 V (100 V abs), IMON, 2-lvl OCP | 1 | Smart high-side load switch controller (*verify exact orderable suffix/pkg) |
| `U5, U6` | **TI `LM5164DDAR`** | HSOIC-8 (PowerPAD) | 6–100 V, 1 A, 10.5 µA Iq | 2 | Aux bucks: `3.3 V` always-on & `10.0 V` `DRV_SUP` |
| `U7` | **TI `INA228AIDGSR`** (opt.) | VSSOP-10 | 85 V bus, 20-bit I2C power meter | 1 | Optional high-precision load energy/Coulomb counter |
| `Q1–Q6` | **Infineon `BSC040N08NS5`** | TDSON-8 (SuperSO8 5x6) | 80 V, 4.0 mΩ max @ 10 V, Qg 43 nC typ | 6 (+1 DNP) | Ideal diode (1), buck-boost bridge (4), load switch (1 + 1 DNP) |
| `L1` | Shielded metal-alloy inductor | ~17 x 17 mm SMD | **10 µH**, Isat >= 22 A, Irms >= 18 A, DCR <= 10 mΩ | 1 | Main buck-boost inductor (e.g., Vishay IHLP6767 / Bourns SRP1770 series — verify exact MPN) |
| `L2, L3` | Shielded SMD inductors | ~6 x 6 – 8 x 8 mm | 22–33 µH, Isat >= 1.5 A | 2 | `LM5164` 3.3 V & 10 V output inductors (size per TI datasheet formula) |
| `R_AC, R_BAT, R_SNS` | Metal-strip shunt resistor | 2512 | **2 mΩ**, 3 W, ±1%, <= 50 ppm/°C | 3 | `BQ25756` input/bat & `TPS48110` load current sense |
| `D1` | **`SMCJ40A`** | DO-214AB (SMC) | 40 V Vrwm, 64.5 V Vc, 1500 W | 1 | Solar input TVS clamp |
| `D2` | **`SMCJ33A`** | DO-214AB (SMC) | 33 V Vrwm, 53.3 V Vc, 1500 W | 1 | Battery rail TVS clamp |
| `D_OR1, D_OR2` | `SS310` (or equiv.) | DO-214AB (SMC) | 100 V, 3 A Schottky | 2 | `VIN_OR` diode-OR for aux bucks |
| `D_FW` | `SS510` (or equiv.) | DO-214AB (SMC) | 100 V, 5 A Schottky | 1 | Inductive load freewheel diode |
| `F1, F2` | DC Blade / Cartridge Fuse + Holder | THT | `F1`: 15 A, `F2`: 20 A (>= 58 VDC) | 2 | Solar & battery overcurrent fault isolation |
| `J1–J3` | `XT60`/`XT90` or 30 A Terminal | THT | >= 30 A continuous, keyed | 3 | PV In, Battery, Load Out |
| `C_BULK` | Low-ESR Electrolytic + Ceramic | THT/SMD + 1210 | 63 V elec + 100 V X7R ceramic | Lot | `VAC_BUS` & `VBAT_BUS` ripple bank (exact µF/ripple-current calc during schematic) |
| `TH1, TH2` | 10 kΩ NTC (B=3950 or per TI calc) | 1x probe hdr + 0603 | ±1% | 2 | Battery pack (`BQ25756 TS`) & PCB thermal derating |
| `Misc` | 0603/0805 passives, LEDs, hdrs, SW | 0603/0805 / THT | 1% resistors, X7R/C0G caps | Lot | Dividers, decoupling, SWD/UART/I2C/FDCAN headers |

---

## 6. 4-Layer PCB Stackup & Layout Guidelines

1. **Stackup (1.6 mm FR-4, 2 oz outer / 1 oz inner copper):**
   - **L1 (Top):** Power switching components (`BQ25756`, `Q2–Q5`, `L1`, `C_IN/C_OUT` ceramic caps), ideal diode, load switch, MCU.
   - **L2 (Inner 1):** **Unbroken solid GND plane** directly under L1 to minimize switching loop inductance and EMI.
   - **L3 (Inner 2):** `3.3 V`, `10.0 V DRV_SUP`, `I2C`, Kelvin sense traces (shielded by L2 GND).
   - **L4 (Bottom):** Heavy copper power return/ground thermal pour, bulk electrolytics (if bottom-mounted or THT), thermal vias.
2. **Hot-Loop Discipline:** Keep `C_VAC_CER -> Q2 -> Q3 -> GND` and `C_VBAT_CER -> Q5 -> Q4 -> GND` as short and wide as physically possible on L1 (minimal copper loop area!). Keep `SW1` and `SW2` copper pours compact to limit radiated EMI.
3. **Kelvin Sensing:** Route `ACP`/`ACN`, `SRP`/`SRN`, and `TPS48110` sense lines directly from the **inner pad centers** of the 2512 shunts as tightly coupled differential pairs, well away from `SW1`/`SW2` and `L1`.
4. **Clearance & Thermals:** Maintain **>= 0.5–0.8 mm** clearance between `VAC_BUS`/`VBAT_BUS` (up to 40 V) and low-voltage logic traces. Use **thermal via arrays** (0.3 mm drill, 0.8–1.0 mm pitch) under `BQ25756` EPAD, `LM5164` PowerPADs, and all `TDSON-8` drain tabs.
5. **High-Current Copper Widths (2 oz external, ~20 °C rise):**
   - 10 A paths (`VBAT`, `LOAD`): **>= 4–5 mm** (or wide polygons across L1+L4 stitched with vias).
   - 15 A peak input boost path (`PV -> L1`): **>= 6–8 mm** polygons stitched across layers.
   - Star-tie **PGND** (power ground) and **AGND/SGND** at a single clean point right at the `BQ25756` thermal pad / main capacitor ground bank.

---

## 7. Open Decisions Before Generating KiCad Files

1. **Exact max solar panel Voc in cold weather:** Confirm it will **not exceed 40 V** (e.g., 36 V Voc @ 25 °C -> ~40 V cold). If you plan to use a **45–50 V Voc** panel, we must adjust the TVS/ideal-diode/charger selection (since `LM74700-Q1` caps at 65 V and `BQ25756` caps at 70 V).
2. **`BQ25756` vs. `BQ25750`:** Confirm whether loads always draw from the battery bus (`BQ25756`, simpler/higher efficiency) or need Direct Power Path / battery-less solar operation (`BQ25750`).
3. **Optional peripherals:** Include `INA228` (20-bit load Coulomb counter), `FDCAN` transceiver (for smart BMS comms), and/or USB/OLED header?
4. **Connectors & target fab:** `XT60`/`XT90` vs. screw terminals? Confirm **JLCPCB 4-layer, 2 oz outer copper** SMT assembly vs. hand-solderable THT/larger SMD.
