GERBER BUNDLE NOTICE — READ BEFORE ORDERING FABRICATION
======================================================
Generated directly from build_pcb.py (single source of truth for KiCad 8 project).
Layers included (11 CAM files + stackup + BOM + CPL):
  - stm32_solar_pmb-F_Cu.gtl      (Top copper: power stage, pads, gate drives)
  - stm32_solar_pmb-In1_Cu.g1     (Inner 1: solid GND plane w/ RS-274X %LPC anti-pads)
  - stm32_solar_pmb-In2_Cu.g2     (Inner 2: +3V3, +10V_DRV, I2C1, Kelvin pairs)
  - stm32_solar_pmb-B_Cu.gbl      (Bottom copper: PGND pour + VBAT_BUS spine)
  - stm32_solar_pmb-F_Mask.gts    (Top solder mask, +0.10 mm expansion)
  - stm32_solar_pmb-B_Mask.gbs    (Bottom solder mask, THT exposed, vias tented)
  - stm32_solar_pmb-F_Paste.gtp   (Top stencil paste; DNP Q6B omitted!)
  - stm32_solar_pmb-F_SilkS.gto   (Top silkscreen, pin-1 dots, +/- polarity, ratings)
  - stm32_solar_pmb-B_SilkS.gbo   (Bottom silkscreen, stackup & star-tie note)
  - stm32_solar_pmb-Edge_Cuts.gm1 (Board outline: 116 x 88 mm, R=3 mm)
  - stm32_solar_pmb-PTH.drl       (Excellon 2 plated drills, 628 hits, 10 tools)

IMPORTANT PRE-ORDER CHECK:
  kicad-cli was not installed in the generating environment, so this bundle represents
  the STRUCTURAL & PRIMARY-ROUTED starter layout (0 courtyard overlaps, 0 single-pin nets).
  Low-current GPIO / ADC / header nets are NOT yet copper-routed in this snapshot.
  Open stm32_solar_pmb.kicad_pro in KiCad 8/9 to:
    1) Finish routing remaining low-current signal nets & run full DRC/ERC,
    2) Verify exact stocked inductor MPNs, DGX-19 pin-16 gap, XT60PW drills & R3/R26/R27 values,
    3) Re-plot final production Gerbers from KiCad before paying for fabrication.
