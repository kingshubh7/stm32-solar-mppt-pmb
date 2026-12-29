#!/usr/bin/env python3
"""
Builds Board v2.0 (STM32G0B1 8S LiFePO4 Dual-Load + USB-C + ESP32-S3 Telemetry PMB)
in /data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb/v2_dual_load/

Reuses verified footprint/Gerber/SVG machinery from build_pcb.py and export_sch_and_gerbers.py.
Outputs:
  - stm32_solar_pmb_v2.kicad_pro / .kicad_sch / .kicad_pcb (134 x 98 mm, 4L 2oz/1oz/1oz/2oz)
  - bom_jlcpcb.csv, cpl_jlcpcb.csv, README.md
  - schematic_full_v2.svg (A3 landscape)
  - gerbers/ + stm32_solar_pmb_v2_gerbers.zip (RS-274X + Excellon 2 + real %LPC*% anti-pads)
"""

from __future__ import annotations

import csv
import html
import json
import math
import os
import sys
import zipfile
from typing import Dict, List, Tuple

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import build_pcb as bp
import export_sch_and_gerbers as eg

V2_DIR = os.path.join(bp.OUT_DIR, "v2_dual_load")
V2_GERB = os.path.join(V2_DIR, "gerbers")
os.makedirs(V2_GERB, exist_ok=True)

V2_W = 134.0
V2_H = 118.0
V2_R = 3.0


def pads_usbc_16p() -> List[bp.PadDef]:
    # Simplified 16-pin USB-C receptacle (TYPE-C-31-M-12):
    # Signal row + 4 mechanical shield tabs (touch-safe, GND)
    pins = [
        ("A1", -3.20, "GND"), ("A4", -2.40, "VBUS_5V"), ("A5", -1.60, "USB_CC1"),
        ("A6", -0.80, "USB_DP_R"), ("A7",  0.00, "USB_DM_R"), ("A8",  0.80, ""),
        ("B5",  1.60, "USB_CC2"), ("B4",  2.40, "VBUS_5V"), ("B1",  3.20, "GND"),
    ]
    pads = [bp.PadDef(n, px, -1.5, 0.45, 1.35, shape="roundrect", net=nt) for n, px, nt in pins]
    pads.extend([
        bp.PadDef("S1", -4.35, -1.0, 1.1, 2.0, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S2", +4.35, -1.0, 1.1, 2.0, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S3", -4.35, +2.4, 1.1, 2.2, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S4", +4.35, +2.4, 1.1, 2.2, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
    ])
    return pads


def pads_sot23_5(n1: str, n2: str, n3: str, n4: str, n5: str) -> List[bp.PadDef]:
    return [
        bp.PadDef("1", -0.95, +1.3, 0.6, 1.1, shape="roundrect", net=n1),
        bp.PadDef("2",  0.00, +1.3, 0.6, 1.1, shape="roundrect", net=n2),
        bp.PadDef("3", +0.95, +1.3, 0.6, 1.1, shape="roundrect", net=n3),
        bp.PadDef("4", +0.95, -1.3, 0.6, 1.1, shape="roundrect", net=n4),
        bp.PadDef("5", -0.95, -1.3, 0.6, 1.1, shape="roundrect", net=n5),
    ]


def build_v2_parts() -> List[bp.Part]:
    # Start from verified v1.0 parts & shift/adapt cleanly onto 134 x 98 mm canvas
    parts = [p for p in bp.build_parts() if p.ref not in ("R_NT1", "R53", "R54", "R55", "LED4", "LED5", "LED6", "U14", "Q_R1", "Q_R2", "L_OUT", "C_RO1", "C_RO2", "R_RFB1", "R_RFB2", "R_RT", "R_REN", "R_RILIM", "C_RSS", "C_RBST", "C_RVCC", "R_RCMP", "C_RCMP")]
    by_ref = {p.ref: p for p in parts}

    # Update mounting holes for 134 x 98 mm
    for idx, (hx, hy) in enumerate([(5.0, 5.0), (V2_W - 5.0, 5.0), (5.0, V2_H - 5.0), (V2_W - 5.0, V2_H - 5.0)], 1):
        h = by_ref[f"H{idx}"]
        h.x, h.y = hx, hy

    # Shift upper power blocks +12 mm right for room, keep left XT60s crisp
    for p in parts:
        if p.ref in ("J4", "J5", "J6", "J7", "J8"):
            continue
        if p.block in ("B_MPPT_Charger", "E_Aux_Power", "F_MCU_Comms") and not p.ref.startswith("J"):
            p.x += 12.0
        elif p.ref == "C_E2":
            p.x += 12.0
    # Shift headers cleanly along right/bottom edges of 134 x 102 mm
    by_ref["J4"].x, by_ref["J4"].y = 128.5, 58.0    # SWD right edge
    by_ref["J5"].x, by_ref["J5"].y = 122.0, 70.0    # UART1
    by_ref["J6"].x, by_ref["J6"].y = 104.0, 111.0   # FDCAN bottom
    by_ref["J7"].x, by_ref["J7"].y = 86.0, 111.0    # I2C/OLED bottom
    by_ref["J8"].x, by_ref["J8"].y = 66.0, 111.0    # BAT NTC bottom

    # Update MCU U2 pinout for v2.0 (preserves I2C1, FDCAN1, SWD, USART1; adds CH2, USB FS, ESP32 UART2!)
    v2_mcu_nets = {
        1: "LED_PV", 2: "LED_CH2", 3: "", 4: "+3V3", 5: "+3V3_A",
        6: "+3V3", 7: "GND", 8: "NRST", 9: "DRV_EN", 10: "LOAD1_EN_INV",
        11: "ADC_IMON", 12: "ADC_VBAT", 13: "UART2_TX", 14: "UART2_RX",
        15: "ADC_VPV", 16: "ADC_NTC_PCB", 17: "ADC_IMON2", 18: "LOAD2_EN_INV",
        19: "INA2_ALERT", 20: "LOAD2_FLT_I", 21: "LED_BAT", 22: "ESP_WAKE",
        23: "ESP_RST", 24: "CHG_CE", 25: "CHG_INT", 26: "CHG_PG",
        27: "CHG_STAT1", 28: "CHG_STAT2", 29: "UART1_TX", 30: "INA_ALERT",
        31: "LOAD_FLT_T", 32: "UART1_RX", 33: "USB_DM", 34: "USB_DP",
        35: "SWDIO", 36: "SWCLK_BOOT0", 37: "LED_LOAD", 38: "FDCAN1_RX",
        39: "FDCAN1_TX", 40: "PG_3V3", 41: "PG_10V", 42: "LOAD_FLT_I",
        43: "LOAD2_FLT_T", 44: "LED_ALERT", 45: "I2C1_SCL", 46: "I2C1_SDA", 47: "LED_ALARM", 48: "LED_FAULT",
    }
    by_ref["U2"].pads = bp.pads_lqfp48(v2_mcu_nets)
    by_ref["U2"].desc = "v2.0 Supervisor MCU (dual load, native USB-C FS, ESP32-S3 UART2, FDCAN; GP non-N!)"
    by_ref["Q7"].pads = bp.pads_sot23_3("LOAD1_EN_INV", "GND", "TPS_EN")

    # ---- NEW IN v2.0: Load Channel 2 (Aux/Sheddable 10 A, INA228 @ 0x41) ----
    parts.append(bp.Part(
        ref="J9", val="XT60PW-F_CH2", fp_name="Amass_XT60PW-F_1x02_P7.20mm_Horiz",
        mpn="XT60PW-F", mfr="Amass", block="D2_Load_CH2", x=9.5, y=82.5, rot=0,
        body_w=15.0, body_h=15.6, courtyard_pad=0.3, allow_edge=True,
        pads=bp.pads_xt60pw("VLOAD2_OUT", "PGND"), desc="Load CH2 output (sheddable aux, 20-29.2V, 10A max)"
    ))
    # Slightly move J3 up to give generous spacing above J9 and clear of H3
    by_ref["J3"].y = 64.0
    by_ref["R19"].y = 63.0
    by_ref["Q6"].y = 63.0
    by_ref["Q6B"].y = 70.6
    by_ref["D_FW"].y = 71.8
    # Wait: check vertical stack for CH2! Place CH2 parts in X=21..56, Y=77..94
    parts.append(bp.Part("R53", "2mOhm_3W", "R_2512_Shunt", "WSLP25122L000FEA", "Vishay", "D2_Load_CH2", 25.5, 81.5, 180, "F.Cu", 7.2, 3.6, 0.35, bp.pads_2512_shunt("VLOAD2_OUT", "LOAD2_SW_OUT"), desc="CH2 load current sense shunt (2mOhm, 3W)"))
    parts.append(bp.Part("D_FW2", "SS510", "D_SMC_DO-214AB", "SS510", "Vishay", "D2_Load_CH2", 25.5, 90.0, 180, "F.Cu", 9.2, 6.1, 0.35, bp.pads_smc("VLOAD2_OUT", "PGND"), desc="CH2 freewheel Schottky (100V, 5A)"))
    parts.append(bp.Part("Q8", "CSD19532Q5B", "TDSON-8-1_SuperSO8_5x6", "CSD19532Q5B", "TI", "D2_Load_CH2", 35.5, 81.5, 270, "F.Cu", 5.4, 6.8, 0.35, bp.pads_tdson8("LOAD2_GATE", "LOAD2_SW_OUT", "VLOAD_24V"),
                         extra_vias=[(1.0, 0.0, "VLOAD_24V", 0.6, 0.3), (1.0, -1.2, "VLOAD_24V", 0.6, 0.3), (1.0, 1.2, "VLOAD_24V", 0.6, 0.3)],
                         desc="CH2 100V load N-FET fed by 24.8V regulated bus (<=26V max!)"))
    parts.append(bp.Part("Q8B", "CSD19532Q5B_DNP", "TDSON-8-1_SuperSO8_5x6", "CSD19532Q5B", "TI", "D2_Load_CH2", 35.5, 89.5, 270, "F.Cu", 5.4, 6.8, 0.35, bp.pads_tdson8("LOAD2_GATE", "LOAD2_SW_OUT", "VLOAD_24V"), dnp=True,
                         desc="Optional parallel CH2 100V N-FET (DNP)"))
    tps2_nets = {
        1: "TPS2_EN", 2: "TPS2_OV", 3: "TPS2_INP", 4: "LOAD2_FLT_T", 5: "LOAD2_FLT_I",
        6: "GND", 7: "TPS2_IMON", 8: "TPS2_IWRN", 9: "TPS2_TMR", 10: "VBAT_BUS",
        11: "TPS2_ISCP", 12: "LOAD2_CS_P", 13: "LOAD2_CS_N", 14: "GND", 15: "",
        17: "LOAD2_GATE", 18: "LOAD2_GATE", 19: "LOAD2_SW_OUT", 20: "TPS2_BST",
    }
    parts.append(bp.Part("U9", "TPS48110-Q1", "VSSOP-19_DGX_P0.5mm", "TPS48110-Q1", "TI", "D2_Load_CH2", 48.0, 81.5, 0, "F.Cu", 6.2, 5.8, 0.35, bp.pads_dgx19_tps48110(tps2_nets), desc="CH2 smart high-side driver (sheddable aux)"))
    parts.append(bp.Part("U10", "INA228AIDGSR", "VSSOP-10_DGS_P0.5mm", "INA228AIDGSR", "TI", "D2_Load_CH2", 48.0, 91.0, 0, "F.Cu", 5.8, 3.6, 0.35,
                         bp.pads_vssop10({1: "GND", 2: "+3V3", 3: "INA2_ALERT", 4: "I2C1_SDA", 5: "I2C1_SCL",
                                          6: "+3V3", 7: "GND", 8: "VLOAD2_OUT", 9: "INA2_INM", 10: "INA2_INP"}),
                         desc="CH2 20-bit I2C power/energy meter (A0=+3V3 -> addr 0x41)"))
    parts.append(bp.Part("Q9", "2N7002", "SOT-23-3", "2N7002", "Onsemi", "D2_Load_CH2", 42.0, 90.0, 0, "F.Cu", 3.0, 3.0, 0.25, bp.pads_sot23_3("LOAD2_EN_INV", "GND", "TPS2_EN"), desc="CH2 MCU open-drain OFF pull-down"))
    # Move J3/Q6B/U4 slightly up to guarantee zero overlap with CH2 row
    by_ref["U4"].y = 63.0
    by_ref["U7"].y = 53.5
    by_ref["Q7"].x, by_ref["Q7"].y = 42.5, 72.5
    # Reposition CH1 passives neatly in Y=50..74
    ch1_shift_y = -1.5
    for r in ("R20","R21","R22","R23","R23B","R24","R25","R26","R27","C13","C14","R28","R29","C15","R30","R31"):
        by_ref[r].y += ch1_shift_y
    ch2_pass = [
        ("R54", "931k_1%",  "R_0603", "RC0603FR-07931KL", 54.8, 78.2, 0, ("VBAT_BUS", "TPS2_EN"), "CH2 UVLO top"),
        ("R55", "23.2k_1%", "R_0603", "RC0603FR-0723K2L", 54.8, 80.2, 0, ("TPS2_EN", "TPS2_OV"), "CH2 UVLO-OV mid"),
        ("R56", "35.7k_1%", "R_0603", "RC0603FR-0735K7L", 54.8, 82.2, 0, ("TPS2_OV", "GND"), "CH2 OV bot"),
        ("R57", "100R_1%",  "R_0603", "RC0603FR-07100RL", 42.0, 77.8, 0, ("LOAD2_SW_OUT", "LOAD2_CS_P"), "CH2 RSET+"),
        ("R58", "100R_1%",  "R_0603", "RC0603FR-07100RL", 42.0, 79.8, 0, ("VLOAD2_OUT", "LOAD2_CS_N"), "CH2 CS-"),
        ("R59", "10k_1%",   "R_0603", "RC0603FR-0710KL",  54.8, 84.2, 0, ("TPS2_IMON", "GND"), "CH2 RIMON"),
        ("R60", "1k",       "R_0603", "RC0603FR-071KL",   54.8, 86.2, 0, ("TPS2_IMON", "ADC_IMON2"), "CH2 ADC R"),
        ("R61", "10k_1%",   "R_0603", "RC0603FR-0710KL",  54.8, 88.2, 0, ("TPS2_IWRN", "GND"), "CH2 OCP warn R"),
        ("R62", "20k_1%",   "R_0603", "RC0603FR-0720KL",  54.8, 90.2, 0, ("TPS2_ISCP", "GND"), "CH2 SCP R"),
        ("C26", "47nF_25V", "C_0603", "CL10B473KA8NNNC",  54.8, 92.2, 0, ("TPS2_TMR", "GND"), "CH2 TMR cap"),
        ("C27", "100nF_25V","C_0603", "CL10B104KA8NNNC",  42.0, 81.8, 0, ("TPS2_BST", "LOAD2_SW_OUT"), "CH2 BST cap"),
        ("R63", "10R",      "R_0603", "RC0603FR-0710RL",  42.0, 84.0, 0, ("LOAD2_SW_OUT", "INA2_INP"), "INA228 #2 IN+"),
        ("R64", "10R",      "R_0603", "RC0603FR-0710RL",  42.0, 86.0, 0, ("VLOAD2_OUT", "INA2_INM"), "INA228 #2 IN-"),
        ("C28", "100nF_16V","C_0603", "CL10B104KB8NNNC",  54.8, 94.2, 0, ("+3V3", "GND"), "INA228 #2 bypass"),
        ("R65", "10k",      "R_0603", "RC0603FR-0710KL",  58.8, 81.5, 90, ("+3V3", "TPS2_INP"), "CH2 INP pull-up"),
        ("R65B","10k",      "R_0603", "RC0603FR-0710KL",  58.8, 85.2, 90, ("+3V3", "LOAD2_FLT_I"), "CH2 FLT_I pull-up"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in ch2_pass:
        parts.append(bp.Part(ref, val, fp, mpn, "Yageo/Samsung", "D2_Load_CH2", px, py, rot, "F.Cu", 2.5, 1.2, 0.22, bp.pads_0603(nets[0], nets[1]), desc=desc))

    # ---- NEW IN v2.0: USB-C Debug / Power + ESD + 3.3V LDO ----
    parts.append(bp.Part("J10", "USB-C_16P", "USB_C_Receptacle_16P", "TYPE-C-31-M-12", "Korean Hroparts", "G_USBC_ESP32", 120.5, 111.5, 0, "F.Cu", 9.6, 6.2, 0.3, allow_edge=True, pads=pads_usbc_16p(), desc="USB-C debug/telemetry/5V backup power"))
    parts.append(bp.Part("U11", "USBLC6-2SC6", "SOT-23-6", "USBLC6-2SC6", "ST", "G_USBC_ESP32", 116.0, 82.0, 0, "F.Cu", 3.0, 3.6, 0.3,
                         pads=bp.pads_sot23_6({1: "USB_DP", 2: "GND", 3: "USB_DM", 4: "USB_DM_R", 5: "VBUS_5V", 6: "USB_DP_R"}),
                         desc="USB 2.0 FS ESD protection array"))
    parts.append(bp.Part("U12", "TLV75533PDBVR", "SOT-23-5", "TLV75533PDBVR", "TI", "G_USBC_ESP32", 123.5, 82.0, 0, "F.Cu", 3.0, 3.6, 0.3,
                         pads=pads_sot23_5("VBUS_5V", "GND", "VBUS_5V", "", "USB_3V3"),
                         desc="500mA 3.3V LDO for USB-only MCU flashing"))
    parts.append(bp.Part("D_USB", "SS14", "D_SMA_DO-214AC", "SS14", "Vishay", "G_USBC_ESP32", 129.0, 82.0, 90, "F.Cu", 5.0, 3.0, 0.3, bp.pads_2pin(4.0, 1.8, 1.8, ("+3V3", "USB_3V3")), desc="Back-feed blocking Schottky (USB 3.3V OR)"))
    usb_pass = [
        ("R66", "5.1k_1%", "R_0603", "RC0603FR-075K1L", 119.5, 86.2, 0, ("USB_CC1", "GND"), "USB-C CC1 5V sink Rd"),
        ("R67", "5.1k_1%", "R_0603", "RC0603FR-075K1L", 127.5, 86.2, 0, ("USB_CC2", "GND"), "USB-C CC2 5V sink Rd"),
        ("C29", "1uF_16V", "C_0603", "CL10A105KA8NNNC", 123.5, 86.2, 0, ("VBUS_5V", "GND"), "TLV75533 input cap"),
        ("C30", "1uF_16V", "C_0603", "CL10A105KA8NNNC", 123.5, 78.2, 0, ("USB_3V3", "GND"), "TLV75533 output cap"),
        ("R68", "1k",      "R_0603", "RC0603FR-071KL",  112.0, 49.0, 0, ("LED_CH2", "LED_CH2_A"), "LED CH2 resistor"),
        ("LED4","CYAN",    "LED_0603", "KT-0603C",      116.5, 49.0, 0, ("LED_CH2_A", "GND"), "CH2 Load status LED"),
        ("R69", "1k",      "R_0603", "RC0603FR-071KL",  117.0, 49.5, 0, ("LED_ALERT", "LED_ALERT_A"), "LED ALERT resistor"),
        ("R70", "1k",      "R_0603", "RC0603FR-071KL",  117.0, 47.0, 0, ("LED_ALARM", "LED_ALARM_A"), "LED ALARM resistor"),
        ("R71", "1k",      "R_0603", "RC0603FR-071KL",  117.0, 44.5, 0, ("LED_FAULT", "LED_FAULT_A"), "LED FAULT resistor"),
        ("LED5","YELLOW",  "LED_0603", "KT-0603Y",      121.0, 49.5, 0, ("LED_ALERT_A", "GND"), "ALERT status LED (PB5: derate/shed/warn)"),
        ("LED6","ORANGE",  "LED_0603", "KT-0603O",      121.0, 47.0, 0, ("LED_ALARM_A", "GND"), "ALARM status LED (PB8: LVD/temp/OV warn)"),
        ("LED7","RED",     "LED_0603", "KT-0603R",      121.0, 44.5, 0, ("LED_FAULT_A", "GND"), "FAULT status LED (PB9: SCP/OCP/thermal/I2C)"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in usb_pass:
        parts.append(bp.Part(ref, val, fp, mpn, "Yageo/Samsung", "G_USBC_ESP32", px, py, rot, "F.Cu", 2.5, 1.2, 0.22, bp.pads_0603(nets[0], nets[1]), desc=desc))

    # ---- NEW IN v2.0: Dedicated ESP32-S3 Telemetry Header (1x8 2.54 mm) ----
    parts.append(bp.Part(
        ref="J11", val="ESP32S3_8P", fp_name="PinHeader_1x08_P2.54mm",
        mpn="HDR-1X8", mfr="Generic", block="G_USBC_ESP32", x=128.5, y=28.0, rot=0,
        body_w=2.8, body_h=20.5, courtyard_pad=0.35,
        pads=bp.pads_hdr_1xN(8, ["+3V3", "GND", "UART2_TX", "UART2_RX", "I2C1_SCL", "I2C1_SDA", "ESP_WAKE", "ESP_RST"]),
        desc="ESP32-S3 Wi-Fi/BLE cloud telemetry & OTA bridge header"
    ))

    # Refresh by_ref so newly added LED4/R68 are included
    by_ref = {p.ref: p for p in parts}
    # Shift U2/J5-region minor parts cleanly if needed
    by_ref["LED1"].x, by_ref["LED2"].x, by_ref["LED3"].x = 121.0, 121.0, 121.0
    by_ref["R50"].x, by_ref["R51"].x, by_ref["R52"].x = 117.0, 117.0, 117.0
    by_ref["LED1"].y, by_ref["R50"].y = 52.0, 52.0
    by_ref["LED2"].y, by_ref["R51"].y = 54.5, 54.5
    by_ref["LED3"].y, by_ref["R52"].y = 57.0, 57.0
    by_ref["LED4"].x, by_ref["R68"].x = 121.0, 117.0
    by_ref["LED4"].y, by_ref["R68"].y = 59.5, 59.5

    # ---- Dedicated 24.80V (<=26.0V max!) 10A Output Buck Stage feeding CH1 & CH2 ----
    bp.add_lm5145_24v8_stage(parts, 14.0, 99.0, in_net="VBAT_BUS", out_net="VLOAD_24V", block="D3_OutReg_24V8")

    # ---- Single-Point Star-Ground Tie (In1.Cu GND <-> B.Cu PGND via 0R 1206 jumper) ----
    parts.append(bp.Part("R_NT1", "0R_1206_STAR", "R_1206_StarTie", "RC1206JR-070RL", "Yageo", "E_Aux_Power", 70.0, 87.0, 0, "F.Cu", 4.6, 2.2, 0.25,
                         pads=[bp.PadDef("1", -1.5, 0.0, 1.2, 1.8, shape="roundrect", net="GND"),
                               bp.PadDef("2", +1.5, 0.0, 1.2, 1.8, shape="roundrect", net="PGND")],
                         extra_vias=[(-3.0, 0.0, "GND", 0.7, 0.35), (+3.0, 0.0, "PGND", 0.7, 0.35)],
                         desc="Single-point star-ground tie linking In1.Cu GND and B.Cu PGND"))

    return parts


def build_v2_tracks_and_vias(parts: List[bp.Part]):
    by_ref = {p.ref: p for p in parts}

    def pad_xy(ref: str, num: str) -> Tuple[float, float]:
        p = by_ref[ref]
        for pd in p.pads:
            if pd.num == num:
                return p.world_pad(pd)
        raise KeyError(f"{ref}.{num}")

    tracks = []
    vias = []

    def seg(pts, w, layer, net):
        for i in range(len(pts) - 1):
            tracks.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, layer, net))

    for p in parts:
        for dx, dy, vnet, sz, dr in p.extra_vias:
            rad = math.radians(-p.rot)
            vias.append((p.x + dx * math.cos(rad) - dy * math.sin(rad), p.y + dx * math.sin(rad) + dy * math.cos(rad), sz, dr, vnet))

    # PV -> Ideal Diode -> Buck-Boost -> Battery
    seg([pad_xy("J1", "1"), pad_xy("F1", "1")], 3.6, "F.Cu", "PV_RAW")
    seg([pad_xy("F1", "2"), (39.5, 21.0), pad_xy("D1", "1")], 3.4, "F.Cu", "PV_FUSED")
    seg([(39.5, 21.0), (44.0, 21.0), pad_xy("Q1", "1")], 3.4, "F.Cu", "PV_FUSED")
    seg([pad_xy("Q1", "5"), pad_xy("R1", "1")], 3.6, "F.Cu", "VAC_PRE")
    seg([pad_xy("R1", "2"), (75.6, 15.0), (75.6, 9.5), pad_xy("Q2", "5")], 3.6, "F.Cu", "VAC_BUS")
    seg([pad_xy("Q2", "2"), (81.5, 18.0), pad_xy("Q3", "5")], 3.8, "F.Cu", "SW1")
    seg([(81.5, 18.0), pad_xy("L1", "1")], 4.0, "F.Cu", "SW1")
    seg([pad_xy("L1", "2"), (107.5, 18.0), pad_xy("Q4", "5")], 4.0, "F.Cu", "SW2")
    seg([(107.5, 18.0), pad_xy("Q5", "2")], 3.8, "F.Cu", "SW2")
    seg([pad_xy("Q5", "5"), (114.5, 12.5), (116.5, 12.5), pad_xy("R2", "1")], 3.6, "F.Cu", "VBAT_PRE")
    seg([pad_xy("R2", "2"), pad_xy("C_E2", "1")], 3.6, "F.Cu", "VBAT_BUS")

    # VBAT_BUS distribution spine on B.Cu (feeds CH1 Q6, CH2 Q8, D2, D_OR2, C_E2)
    seg([pad_xy("J2", "1"), pad_xy("F2", "1")], 3.8, "F.Cu", "BAT_RAW")
    seg([pad_xy("F2", "2"), pad_xy("D2", "1")], 3.8, "F.Cu", "VBAT_BUS")
    for vx, vy in [(41.0, 41.5), (114.0, 35.0), (36.5, 57.5), (36.5, 76.5), (88.8, 48.0)]:
        vias.append((vx, vy, 1.0, 0.5, "VBAT_BUS"))
    seg([pad_xy("D2", "1"), (41.0, 41.5)], 3.2, "F.Cu", "VBAT_BUS")
    seg([(41.0, 41.5), (114.0, 41.5), (114.0, 35.0)], 3.6, "B.Cu", "VBAT_BUS")
    seg([(41.0, 41.5), (36.5, 41.5), (36.5, 76.5)], 3.6, "B.Cu", "VBAT_BUS")
    seg([(36.5, 57.5), pad_xy("Q6", "5")], 3.2, "F.Cu", "VBAT_BUS")
    seg([(36.5, 76.5), pad_xy("Q8", "5")], 3.2, "F.Cu", "VBAT_BUS")
    seg([(88.8, 41.5), (88.8, 48.0)], 1.2, "B.Cu", "VBAT_BUS")

    # CH1 Load
    seg([pad_xy("Q6", "2"), pad_xy("R19", "2")], 3.6, "F.Cu", "LOAD_SW_OUT")
    seg([pad_xy("R19", "1"), (16.5, 62.0), pad_xy("J3", "1")], 3.6, "F.Cu", "VLOAD_OUT")
    seg([pad_xy("R19", "1"), (22.2, 68.0), pad_xy("D_FW", "1")], 2.5, "F.Cu", "VLOAD_OUT")

    # CH2 Load
    seg([pad_xy("Q8", "2"), pad_xy("R53", "2")], 3.6, "F.Cu", "LOAD2_SW_OUT")
    seg([pad_xy("R53", "1"), (16.5, 81.5), pad_xy("J9", "1")], 3.6, "F.Cu", "VLOAD2_OUT")
    seg([pad_xy("R53", "1"), (22.2, 86.0), pad_xy("D_FW2", "1")], 2.5, "F.Cu", "VLOAD2_OUT")

    # Gate drives
    seg([pad_xy("U1", "19"), pad_xy("RG1", "1")], 0.4, "F.Cu", "HIDRV1")
    seg([pad_xy("RG1", "2"), pad_xy("Q2", "4")], 0.4, "F.Cu", "HG1_G")
    seg([pad_xy("U1", "28"), pad_xy("RG2", "1")], 0.4, "F.Cu", "LODRV1")
    seg([pad_xy("RG2", "2"), pad_xy("Q3", "4")], 0.4, "F.Cu", "LG1_G")
    seg([pad_xy("U1", "26"), pad_xy("RG3", "1")], 0.4, "F.Cu", "LODRV2")
    seg([pad_xy("RG3", "2"), pad_xy("Q4", "4")], 0.4, "F.Cu", "LG2_G")
    seg([pad_xy("U1", "24"), pad_xy("RG4", "1")], 0.4, "F.Cu", "HIDRV2")
    seg([pad_xy("RG4", "2"), pad_xy("Q5", "4")], 0.4, "F.Cu", "HG2_G")

    # Aux power VIN_OR, +3V3, +10V_DRV on In2.Cu
    seg([pad_xy("D_OR1", "1"), pad_xy("C16", "1"), pad_xy("D_OR2", "1")], 1.2, "F.Cu", "VIN_OR")
    seg([pad_xy("U5", "5"), pad_xy("L2", "1")], 1.0, "F.Cu", "U5_SW")
    seg([pad_xy("L2", "2"), pad_xy("C18", "1")], 1.2, "F.Cu", "+3V3")
    seg([pad_xy("U6", "5"), pad_xy("L3", "1")], 1.0, "F.Cu", "U6_SW")
    seg([pad_xy("L3", "2"), pad_xy("C20", "1")], 1.0, "F.Cu", "+10V_DRV")
    for vx, vy, nt in [(77.0, 74.8, "+3V3"), (98.0, 55.2, "+3V3"), (128.5, 19.0, "+3V3"), (89.0, 74.8, "+10V_DRV"), (99.5, 37.5, "+10V_DRV")]:
        vias.append((vx, vy, 0.75, 0.35, nt))
    seg([(77.0, 74.8), (95.0, 74.8), (95.0, 55.2), (98.0, 55.2), (125.0, 55.2), (125.0, 19.0), (128.5, 19.0)], 0.65, "In2.Cu", "+3V3")
    seg([(89.0, 74.8), (89.0, 44.0), (99.5, 44.0), (99.5, 37.5)], 0.6, "In2.Cu", "+10V_DRV")

    # USB-C differential pair (short In2/F.Cu) + 5V/3V3 OR
    seg([pad_xy("J10", "A6"), pad_xy("U11", "6")], 0.25, "F.Cu", "USB_DP_R")
    seg([pad_xy("J10", "A7"), pad_xy("U11", "4")], 0.25, "F.Cu", "USB_DM_R")
    vias.extend([(114.5, 80.7, 0.55, 0.3, "USB_DP"), (114.5, 83.3, 0.55, 0.3, "USB_DM"), (109.5, 62.0, 0.55, 0.3, "USB_DP"), (109.5, 61.5, 0.55, 0.3, "USB_DM")])
    seg([(114.5, 80.7), (112.0, 80.7), (112.0, 62.0), (109.5, 62.0)], 0.22, "In2.Cu", "USB_DP")
    seg([(114.5, 83.3), (111.3, 83.3), (111.3, 61.5), (109.5, 61.5)], 0.22, "In2.Cu", "USB_DM")
    seg([pad_xy("U12", "5"), pad_xy("D_USB", "2")], 0.6, "F.Cu", "USB_3V3")

    # Star GND-PGND tie + perimeter stitching
    vias.append((86.0, 44.5, 0.9, 0.45, "PGND"))
    seg([(86.0, 44.5), (86.0, 46.5)], 1.2, "B.Cu", "GND")
    for sx, sy in [(18, 12), (18, 34), (18, 55), (18, 75), (18, 92), (46, 10), (46, 35), (62, 50), (62, 76), (76, 46), (112, 46), (128, 46), (128, 12), (112, 92), (96, 86), (74, 86)]:
        vias.append((sx, sy, 0.7, 0.35, "GND"))

    return tracks, vias


def write_v2_kicad_and_gerbers():
    # Temporarily point bp constants to V2 canvas/dir so we reuse bp/eg cleanly!
    orig_w, orig_h, orig_r, orig_out, orig_gerb = bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR
    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = V2_W, V2_H, V2_R, V2_DIR, V2_GERB

    parts = build_v2_parts()
    errors, warnings = bp.check_drc(parts)
    tracks, vias = build_v2_tracks_and_vias(parts)

    # KiCad 8 files
    bp.write_kicad_pro()
    bp.write_kicad_pcb(parts, tracks, vias)
    bp.write_kicad_sch(parts)
    bp.write_bom_and_cpl(parts)
    # Rename KiCad files with _v2 prefix for clarity alongside v1.0
    for ext in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
        src = os.path.join(V2_DIR, f"stm32_solar_pmb{ext}")
        dst = os.path.join(V2_DIR, f"stm32_solar_pmb_v2{ext}")
        if os.path.exists(src):
            os.replace(src, dst)

    # Gerbers
    file_map, drills_by_size, total_hits, zip_path = eg.export_gerbers(parts, tracks, vias)
    v2_zip = os.path.join(V2_DIR, "stm32_solar_pmb_v2_gerbers.zip")
    os.replace(zip_path, v2_zip)

    # A3 Schematic SVG for v2.0 (includes CH2, USB-C, ESP32-S3 header!)
    sch_path = write_v2_schematic_svg(parts)

    # README
    with open(os.path.join(V2_DIR, "README.md"), "w") as f:
        f.write(f"""# STM32G0B1 Solar MPPT PMB **v2.0** (Dual-Load + USB-C + ESP32-S3)

Upgraded 4-layer PCB (**{V2_W:.0f} × {V2_H:.0f} mm**, 2 oz outer / 1 oz inner, ENIG) sharing the proven v1.0 8S LiFePO4 buck-boost MPPT power stage while adding:
- **Dual Independent Smart High-Side Load Channels (2× 10 A):**
  - **CH1 (`J3` / `U4` / `U7` INA228 `0x40`):** Critical/priority load.
  - **CH2 (`J9` / `U9` / `U10` INA228 `0x41`):** Sheddable auxiliary load (auto-shed on low SoC/voltage!).
- **Native USB-C Debug / Telemetry / 5 V Backup Power (`J10`):**
  - `CC1`/`CC2` 5.1 kΩ sink pull-downs, `USBLC6-2SC6` ESD array, `PA11`/`PA12` native STM32G0B1 USB FS, `TLV75533PDBVR` 3.3 V LDO + `SS14` back-feed-blocking Schottky OR so MCU can be flashed/powered over USB-C alone.
- **ESP32-S3 Cloud Telemetry Header (`J11`, 1×8):** `+3V3`, `GND`, `UART2_TX` (`PA2`), `UART2_RX` (`PA3`), `I2C1_SCL`, `I2C1_SDA`, `ESP_WAKE` (`PB10`), `ESP_RST` (`PB11`).

**Automated Checks:** `{len(parts)}` parts, `{len(tracks)}` tracks, `{len(vias)}` vias, **{len(errors)} courtyard/edge errors**, **{len(warnings)} single-pin warnings**, **{total_hits} drill hits**.
**Firmware:** Compile with `BOARD_PMB_V2_8S_DUAL` profile in `../firmware/` (`pio run -e pmb_v2_8s_dual`).
""")

    # Restore globals
    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = orig_w, orig_h, orig_r, orig_out, orig_gerb

    print(f"v2.0 Generated: {len(parts)} parts, {len(tracks)} tracks, {len(vias)} vias, {total_hits} drills")
    print(f"v2.0 Checks -> Overlaps/Edge Errors: {len(errors)}, Single-pin Net Warnings: {len(warnings)}")
    for e in errors:
        print("  ERR :", e)
    for w in warnings:
        print("  WARN:", w)
    return parts, tracks, vias, errors, warnings, sch_path, v2_zip


def write_v2_schematic_svg(parts: List[bp.Part]) -> str:
    W, H = 1680, 1188
    by_ref = {p.ref: p for p in parts}
    # Add v2 IC pin names
    eg.PIN_NAMES["U9"] = eg.PIN_NAMES["U4"]
    eg.PIN_NAMES["U10"] = eg.PIN_NAMES["U7"]
    eg.PIN_NAMES["U11"] = {1: "I/O1", 2: "GND", 3: "I/O2", 4: "I/O2", 5: "VBUS", 6: "I/O1"}
    eg.PIN_NAMES["U12"] = {1: "IN", 2: "GND", 3: "EN", 4: "NC", 5: "OUT"}

    el: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="ui-sans-serif,system-ui,-apple-system,Arial,sans-serif">',
        '<rect x="0" y="0" width="1680" height="1188" fill="#fcfcf9"/>',
        '<rect x="18" y="18" width="1644" height="1152" fill="none" stroke="#1e293b" stroke-width="2.0"/>',
        '<rect x="38" y="34" width="1604" height="48" rx="6" fill="#0f172a"/>',
        '<text x="54" y="56" font-size="16.5" font-weight="700" fill="#f8fafc">STM32G0B1 8S LiFePO4 SOLAR MPPT PMB v2.0 — DUAL LOAD + USB-C + ESP32-S3</text>',
        '<text x="54" y="73" font-size="10" fill="#94a3b8">PV 18-36V (MAX 40V) → BQ25756 (0x6B) → 8S LiFePO4 25.6V → CH1 (0x40, 10A) + CH2 (0x41, 10A Sheddable) | USB-C FS/5V | ESP32-S3 UART2 | FDCAN</text>',
    ]

    def blk(bx, by, bw, bh, title, col):
        el.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="#fff" stroke="{col}" stroke-width="1.4" stroke-dasharray="6,3"/>')
        el.append(f'<rect x="{bx+8}" y="{by-9}" width="{min(bw-16,len(title)*6.4+16):.0f}" height="18" rx="4" fill="{col}"/>')
        el.append(f'<text x="{bx+16}" y="{by+3.5}" font-size="9.2" font-weight="700" fill="#fff">{html.escape(title)}</text>')

    def cbox(ref, cx, cy, w=82, pitch=13.5):
        p = by_ref[ref]
        h = (len(p.pads) + 1) * pitch
        el.append(f'<rect x="{cx}" y="{cy}" width="{w}" height="{h}" rx="3" fill="#f1f5f9" stroke="#1e293b" stroke-width="1.3"/>')
        el.append(f'<text x="{cx+w/2}" y="{cy-3.5}" text-anchor="middle" font-size="8.0" font-weight="700" fill="#0f172a">{html.escape(p.ref)} {html.escape(p.val)}</text>')
        for i, pd in enumerate(p.pads):
            py = cy + (i + 1) * pitch
            el.append(f'<line x1="{cx+w}" y1="{py}" x2="{cx+w+10}" y2="{py}" stroke="{eg.net_color(pd.net)}" stroke-width="1.1"/>')
            el.append(f'<text x="{cx+w-3}" y="{py+2.6}" text-anchor="end" font-size="6.8" fill="#0f172a">{html.escape(pd.num)}</text>')
            el.append(f'<text x="{cx+w+12}" y="{py+2.6}" font-size="6.8" font-weight="600" fill="{eg.net_color(pd.net)}">{html.escape(pd.net or "NC")}</text>')

    def pgrid(refs, x0, y0, cols, dx, dy):
        for i, r in enumerate(refs):
            eg.draw_2pin_svg(el, by_ref[r], x0 + (i % cols) * dx, y0 + (i // cols) * dy)

    # Col 1: A, C, D1, D2
    blk(38, 102, 485, 200, "BLOCK A: SOLAR INPUT & IDEAL DIODE (LM74700-Q1)", "#b91c1c")
    cbox("J1", 52, 128, 80, 14)
    eg.draw_ic_svg(el, by_ref["U3"], 156, 198, 108, 13.5)
    eg.draw_mosfet_svg(el, by_ref["Q1"], 388, 224)
    pgrid(["F1", "D1"], 372, 128, 1, 0, 28)
    pgrid(["C1", "C2"], 165, 276, 2, 208, 20)

    blk(38, 318, 485, 118, "BLOCK C: 8S LiFePO4 BATTERY PORT (EXT BMS REQ)", "#c2410c")
    cbox("J2", 52, 344, 80, 14)
    pgrid(["F2", "D2", "C_E2"], 372, 344, 1, 0, 28)

    blk(38, 452, 485, 300, "BLOCK D1: LOAD CH1 CRITICAL (TPS48110 + INA228 0x40)", "#0369a1")
    cbox("J3", 52, 476, 78, 13)
    eg.draw_ic_svg(el, by_ref["U4"], 124, 545, 106, 11.4)
    eg.draw_ic_svg(el, by_ref["U7"], 124, 678, 100, 11.2)
    eg.draw_mosfet_svg(el, by_ref["Q6"], 368, 486)
    eg.draw_mosfet_svg(el, by_ref["Q6B"], 368, 534)
    eg.draw_mosfet_svg(el, by_ref["Q7"], 368, 722)
    pgrid(["R19","D_FW","R20","R21","R22","R23","R23B","R24","R25","R26","R27","C13","C14","R28","R29","C15","R30","R31"], 325, 568, 2, 128, 15.0)

    blk(38, 768, 485, 300, "BLOCK D2: LOAD CH2 SHEDDABLE (TPS48110 + INA228 0x41)", "#0e7490")
    cbox("J9", 52, 792, 78, 13)
    eg.draw_ic_svg(el, by_ref["U9"], 124, 860, 106, 11.4)
    eg.draw_ic_svg(el, by_ref["U10"], 124, 994, 100, 11.2)
    eg.draw_mosfet_svg(el, by_ref["Q8"], 368, 802)
    eg.draw_mosfet_svg(el, by_ref["Q8B"], 368, 850)
    eg.draw_mosfet_svg(el, by_ref["Q9"], 368, 1038)
    pgrid(["R53","D_FW2","R54","R55","R56","R57","R58","R59","R60","R61","R62","C26","C27","R63","R64","C28","R65","R65B"], 325, 884, 2, 128, 15.0)

    # Col 2: Block B + Block E
    blk(542, 102, 548, 596, "BLOCK B: 4-SWITCH BUCK-BOOST MPPT CHARGER (BQ25756, 0x6B)", "#a16207")
    eg.draw_ic_svg(el, by_ref["U1"], 716, 134, 156, 13.8)
    eg.draw_mosfet_svg(el, by_ref["Q2"], 634, 456)
    eg.draw_mosfet_svg(el, by_ref["Q3"], 806, 456)
    eg.draw_mosfet_svg(el, by_ref["Q4"], 968, 456)
    eg.draw_mosfet_svg(el, by_ref["Q5"], 634, 510)
    eg.draw_2pin_svg(el, by_ref["L1"], 822, 510)
    cbox("J8", 944, 492, 74, 13)
    pgrid(["RG1","RG2","RG3","RG4","R1","R2","C3","C4","C5","C6","C_E1","C7","C8","C9","C10","R3","R4","R5","R6","R7","R8","R9","R10","R11","R12","C11","R13","R14","C12","R15","R16","R17","R18"], 634, 550, 3, 178, 12.8)

    blk(542, 718, 548, 350, "BLOCK E: DIODE-OR AUXILIARY BUCKS (2x LM5164DDAR)", "#1d4ed8")
    eg.draw_ic_svg(el, by_ref["U5"], 628, 752, 102, 13.4)
    eg.draw_ic_svg(el, by_ref["U6"], 896, 752, 102, 13.4)
    pgrid(["D_OR1","D_OR2","C16"], 634, 856, 3, 178, 18)
    pgrid(["L2","R32","R33","R34","C17","R35","R36","C18"], 634, 892, 2, 138, 28)
    pgrid(["L3","R37","R38","R39","C19","R40","C20"], 902, 892, 2, 132, 28)

    # Col 3: Block F (MCU + FDCAN) + Block G (USB-C + ESP32-S3)
    blk(1108, 102, 534, 650, "BLOCK F: STM32G0B1CBT6 (GP NON-N), FDCAN & DEBUG", "#0f766e")
    eg.draw_ic_svg(el, by_ref["U2"], 1272, 132, 176, 12.8)
    eg.draw_ic_svg(el, by_ref["U8"], 1272, 480, 120, 13.0)
    cbox("J4", 1126, 560, 72, 12)
    cbox("J5", 1265, 560, 72, 12)
    cbox("J6", 1405, 560, 72, 12)
    cbox("J7", 1515, 560, 72, 12)
    pgrid(["C21","C22","FB1","C23","R41","R42","R43","R44","R45","R46","R47","TH2","R48","C24","C25","R49","R50","R51","R52","LED1","LED2","LED3","R68","LED4","R69","LED5","R70","LED6","R71","LED7"], 1202, 652, 4, 122, 13.0)

    blk(1108, 768, 534, 300, "BLOCK G: USB-C DEBUG/5V + ESP32-S3 TELEMETRY HEADER", "#6d28d9")
    cbox("J10", 1126, 796, 78, 13)
    cbox("J11", 1468, 796, 78, 15)
    eg.draw_ic_svg(el, by_ref["U11"], 1300, 798, 96, 13.5)
    eg.draw_ic_svg(el, by_ref["U12"], 1300, 888, 96, 14.0)
    pgrid(["D_USB","R66","R67","C29","C30"], 1208, 994, 2, 224, 24)

    # Bottom Title Block
    el.append('<rect x="38" y="1084" width="1604" height="66" rx="5" fill="#f8fafc" stroke="#0f172a" stroke-width="1.5"/>')
    el.append('<text x="54" y="1108" font-size="11" font-weight="700" fill="#0f172a">STM32G0B1 SOLAR MPPT PMB v2.0  •  DUAL 10A LOAD (CH1 0x40 / CH2 0x41)  •  USB-C FS/5V  •  ESP32-S3 UART2  •  FDCAN1</text>')
    el.append('<text x="54" y="1129" font-size="9" fill="#334155">4L 2oz/1oz/1oz/2oz ENIG (134×98 mm) | REV 2.0 | DATE 2026-12-29 | Order STM32G0B1CBT6 (non-N suffix!) | Firmware profile: BOARD_PMB_V2_8S_DUAL</text>')
    el.append('</svg>\n')

    out_path = os.path.join(V2_DIR, "schematic_full_v2.svg")
    with open(out_path, "w") as f:
        f.write("\n".join(el))
    import xml.etree.ElementTree as ET
    ET.parse(out_path)
    return out_path


if __name__ == "__main__":
    write_v2_kicad_and_gerbers()
