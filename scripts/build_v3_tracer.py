#!/usr/bin/env python3
"""
Builds Board v3.0 — EPEVER Tracer2606BP-Class Open-Hardware 60V/10A MPPT Controller:
  - 114 x 78 mm, 4-layer FR-4 (2 oz outer / 1 oz inner, ENIG) for 124 x 89 x 30 mm potted aluminum box
  - 60 V cold PV Voc (46 V @ 25 C), 260 W @ 24 V / 130 W @ 12 V, 10 A Charge / 10 A Load
  - STM32G0B1CBT6-driven 100 V sync buck (UCC27211DDAR + 2x CSD19532Q5B + 22 uH L1)
  - Bottom-edge heavy pigtail pads in EXACT Tracer2606BP order:
      NTC | PV+ PV- | BATT+ BATT- | LOAD+ LOAD- | COM (RS485 A/B, +5V_AUX, GND)
  - RS485 Modbus RTU (THVD1450DR + SM712 + 200 mA polyfuse +5V_AUX)
  - Internal USB-C, SWD, and FDCAN1 (TCAN332GDR) headers for pre-potting debug
"""

from __future__ import annotations

import html
import math
import os
import sys
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import build_pcb as bp
import export_sch_and_gerbers as eg

V3_DIR = os.path.join(bp.OUT_DIR, "v3_tracer60v")
V3_GERB = os.path.join(V3_DIR, "gerbers")
os.makedirs(V3_GERB, exist_ok=True)

V3_W = 114.0
V3_H = 95.0
V3_R = 3.0


def pads_pigtail_2p(pitch: float, n1: str, n2: str) -> List[bp.PadDef]:
    # Heavy plated solder pads for 12-14 AWG silicone wire pigtails (3.2 mm drill, 5.8 mm pad!)
    return [
        bp.PadDef("1", -pitch / 2, 0.0, 5.6, 6.2, shape="roundrect", ptype="thru_hole", drill=3.2, net=n1, layers='"*.Cu" "*.Mask"', rratio=0.15),
        bp.PadDef("2", +pitch / 2, 0.0, 5.6, 6.2, shape="roundrect", ptype="thru_hole", drill=3.2, net=n2, layers='"*.Cu" "*.Mask"', rratio=0.15),
    ]


def pads_sot23_5(n1: str, n2: str, n3: str, n4: str, n5: str) -> List[bp.PadDef]:
    return [
        bp.PadDef("1", -0.95, +1.3, 0.6, 1.1, shape="roundrect", net=n1),
        bp.PadDef("2",  0.00, +1.3, 0.6, 1.1, shape="roundrect", net=n2),
        bp.PadDef("3", +0.95, +1.3, 0.6, 1.1, shape="roundrect", net=n3),
        bp.PadDef("4", +0.95, -1.3, 0.6, 1.1, shape="roundrect", net=n4),
        bp.PadDef("5", -0.95, -1.3, 0.6, 1.1, shape="roundrect", net=n5),
    ]


def pads_usbc_16p() -> List[bp.PadDef]:
    pins = [
        ("A1", -3.20, "GND"), ("A4", -2.40, "VBUS_5V"), ("A5", -1.60, "USB_CC1"),
        ("A6", -0.80, "USB_DP_R"), ("A7", 0.00, "USB_DM_R"), ("A8", 0.80, ""),
        ("B5", 1.60, "USB_CC2"), ("B4", 2.40, "VBUS_5V"), ("B1", 3.20, "GND"),
    ]
    pads = [bp.PadDef(n, px, -1.5, 0.45, 1.35, shape="roundrect", net=nt) for n, px, nt in pins]
    pads.extend([
        bp.PadDef("S1", -4.35, -1.0, 1.1, 2.0, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S2", +4.35, -1.0, 1.1, 2.0, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S3", -4.35, +2.4, 1.1, 2.2, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
        bp.PadDef("S4", +4.35, +2.4, 1.1, 2.2, shape="oval", ptype="thru_hole", drill=0.65, net="GND", layers='"*.Cu" "*.Mask"'),
    ])
    return pads


def build_v3_parts() -> List[bp.Part]:
    P: List[bp.Part] = []

    # ---- Mounting holes (corner M3 for aluminum die-cast housing) ----
    for i, (hx, hy) in enumerate([(4.8, 4.8), (V3_W - 4.8, 4.8), (4.8, V3_H - 4.8), (V3_W - 4.8, V3_H - 4.8)], 1):
        P.append(bp.Part(f"H{i}", "M3_MTG", "MountingHole_3.2mm_M3_Pad", "MECH-M3", "Generic", "Mechanical", hx, hy, 0, "F.Cu", 6.0, 6.0, 0.25,
                         [bp.PadDef("1", 0, 0, 5.8, 5.8, shape="circle", ptype="thru_hole", drill=3.2, net="GND", layers='"*.Cu" "*.Mask"')], desc="Case mounting hole"))

    # ---- BOTTOM-EDGE PIGTAILS (Exact EPEVER Tracer2606BP Order: NTC | PV+- | BATT+- | LOAD+- | COM) ----
    P.append(bp.Part("J_NTC", "NTC_2P", "Pigtail_2P_P3.5mm", "WIRE-24AWG", "Generic", "A_PV_Input", 15.5, 88.5, 0, "F.Cu", 7.0, 4.6, 0.3, allow_edge=True,
                     pads=bp.pads_hdr_1xN(2, ["ADC_NTC_BAT", "GND"], pitch=2.54), desc="External battery NTC probe pigtail"))
    P.append(bp.Part("J_PV", "PV_IN_60V", "Pigtail_12AWG_2P_P8mm", "WIRE-12AWG", "Generic", "A_PV_Input", 31.5, 88.0, 0, "F.Cu", 14.5, 7.0, 0.3, allow_edge=True,
                     pads=pads_pigtail_2p(8.0, "PV_RAW", "PGND"), desc="PV Input pigtails (24-60V cold Voc max)"))
    P.append(bp.Part("J_BAT", "BATT_25V6_8S", "Pigtail_12AWG_2P_P8mm", "WIRE-12AWG", "Generic", "C_Battery", 51.0, 88.0, 0, "F.Cu", 14.5, 7.0, 0.3, allow_edge=True,
                     pads=pads_pigtail_2p(8.0, "BAT_RAW", "PGND"), desc="25.6V 8S LiFePO4 Battery (6/12/18/24Ah selectable)"))
    P.append(bp.Part("J_LOAD", "LOAD_24V8_10A", "Pigtail_12AWG_2P_P8mm", "WIRE-12AWG", "Generic", "D_Load", 70.5, 88.0, 0, "F.Cu", 14.5, 7.0, 0.3, allow_edge=True,
                     pads=pads_pigtail_2p(8.0, "VLOAD_OUT", "PGND"), desc="Regulated 24.8V Output (MAX 26V, 10A switched)"))
    P.append(bp.Part("J_COM", "COM_RS485_4P", "Pigtail_4P_P3.5mm", "WIRE-22AWG", "Generic", "G_RS485_COM", 93.0, 88.5, 90, "F.Cu", 4.6, 13.0, 0.3, allow_edge=True,
                     pads=bp.pads_hdr_1xN(4, ["RS485_A", "RS485_B", "+5V_AUX_OUT", "GND"], pitch=3.2), desc="Tracer COM cable: RS485 Modbus RTU + 5V/200mA aux out"))

    # ---- BLOCK A: 60V PV Protection & LM5050-1 100V Ideal Diode ----
    P.append(bp.Part("F1", "15A_72VDC", "Fuse_Blade_15A_72V", "0297015_72V", "Littelfuse", "A_PV_Input", 17.5, 57.5, 0, "F.Cu", 14.5, 5.8, 0.35,
                     pads=bp.pads_fuse_holder("PV_RAW", "PV_FUSED"), desc="PV input 15A 72VDC fuse"))
    P.append(bp.Part("D1", "SMDJ60A", "D_SMC_DO-214AB", "SMDJ60A", "Littelfuse", "A_PV_Input", 17.5, 48.0, 180, "F.Cu", 9.2, 6.1, 0.35,
                     pads=bp.pads_smc("PV_FUSED", "PGND"), desc="60V PV 3kW TVS (Vbr 66.7-73.7V, Vc 96.8V @31A)"))
    P.append(bp.Part("Q1", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", "A_PV_Input", 29.0, 48.0, 90, "F.Cu", 5.4, 6.8, 0.35,
                     pads=bp.pads_tdson8("IDIODE_GATE", "PV_FUSED", "VAC_PRE"),
                     extra_vias=[(-1.0, 0.0, "VAC_PRE", 0.6, 0.3), (-1.0, 1.2, "VAC_PRE", 0.6, 0.3)],
                     desc="100V ideal diode N-FET (4.9mOhm max @10V, 48nC typ)"))
    P.append(bp.Part("U3", "LM5050-1", "SOT-23-6_DDC", "LM5050MK-1/NOPB", "TI", "A_PV_Input", 29.0, 57.5, 0, "F.Cu", 3.0, 3.6, 0.3,
                     pads=bp.pads_sot23_6({1: "PV_FUSED", 2: "PGND", 3: "PGND", 4: "PV_FUSED", 5: "IDIODE_GATE", 6: "VAC_PRE"}),
                     desc="100V-transient ideal diode OR-ing controller (5-75V op)"))
    P.append(bp.Part("R1", "2mOhm_3W", "R_2512_Shunt", "WSLP25122L000FEA", "Vishay", "A_PV_Input", 29.0, 38.0, 0, "F.Cu", 7.2, 3.6, 0.3,
                     pads=bp.pads_2512_shunt("VAC_PRE", "VAC_BUS"), desc="PV input current shunt (2mOhm, 3W, 1%)"))
    P.append(bp.Part("C1", "100nF_100V", "C_0603", "CL10B104KC8NNNC", "Samsung", "A_PV_Input", 23.8, 52.8, 90, "F.Cu", 2.5, 1.2, 0.2, bp.pads_0603("PV_FUSED", "PGND"), desc="PV HF decoupling"))

    # ---- BLOCK B: STM32-Driven 100V Synchronous Buck MPPT Power Stage ----
    P.append(bp.Part("C2", "10uF_100V", "C_1210", "C3225X7S2A106K", "TDK", "B_Sync_Buck_MPPT", 21.0, 29.0, 0, "F.Cu", 4.4, 2.9, 0.25, bp.pads_1210("VAC_BUS", "PGND"), desc="100V buck input ceramic"))
    P.append(bp.Part("C3", "10uF_100V", "C_1210", "C3225X7S2A106K", "TDK", "B_Sync_Buck_MPPT", 21.0, 24.5, 0, "F.Cu", 4.4, 2.9, 0.25, bp.pads_1210("VAC_BUS", "PGND"), desc="100V buck input ceramic"))
    P.append(bp.Part("C_E1", "220uF_100V", "CP_Radial_D10mm_P5mm", "EEU-FC2A221_EQ", "Panasonic", "B_Sync_Buck_MPPT", 19.5, 14.5, 0, "F.Cu", 10.2, 10.2, 0.35, bp.pads_elec_10mm("VAC_BUS", "PGND"), desc="100V PV bulk low-ESR elec"))
    P.append(bp.Part("Q2", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", "B_Sync_Buck_MPPT", 31.0, 17.5, 0, "F.Cu", 5.4, 6.8, 0.35,
                     pads=bp.pads_tdson8("HS_G", "SW_NODE", "VAC_BUS"),
                     extra_vias=[(-1.2, -1.0, "VAC_BUS", 0.6, 0.3), (1.2, -1.0, "VAC_BUS", 0.6, 0.3)],
                     desc="Buck high-side 100V N-FET (4.9mOhm max)"))
    P.append(bp.Part("Q3", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", "B_Sync_Buck_MPPT", 31.0, 27.5, 0, "F.Cu", 5.4, 6.8, 0.35,
                     pads=bp.pads_tdson8("LS_G", "PGND", "SW_NODE"),
                     extra_vias=[(-1.2, -1.0, "SW_NODE", 0.6, 0.3), (1.2, -1.0, "SW_NODE", 0.6, 0.3)],
                     desc="Buck low-side 100V sync N-FET (4.9mOhm max)"))
    P.append(bp.Part("L1", "22uH_16A", "L_17x17mm_MetalAlloy", "SRP1770TA-220M_EQ", "Bourns/Vishay", "B_Sync_Buck_MPPT", 46.5, 19.5, 0, "F.Cu", 17.2, 17.2, 0.45,
                     pads=bp.pads_2pin(14.0, 4.0, 7.0, ("SW_NODE", "VBAT_PRE")),
                     desc="22uH shielded buck inductor (Isat>=16A, Irms>=12A, DCR<=15mOhm)"))
    P.append(bp.Part("U1", "UCC27211DDAR", "HSOIC-8-1EP_DDA_PowerPAD", "UCC27211DDAR", "TI", "B_Sync_Buck_MPPT", 41.5, 36.5, 0, "F.Cu", 7.0, 5.2, 0.35,
                     pads=bp.pads_soic8_epad({1: "+12V_DRV", 2: "DRV_HB", 3: "DRV_HO", 4: "SW_NODE", 5: "PWM_HI", 6: "PWM_LI", 7: "PGND", 8: "DRV_LO"}, "PGND"),
                     extra_vias=[(-0.6, 0.0, "PGND", 0.55, 0.3), (0.6, 0.0, "PGND", 0.55, 0.3)],
                     desc="120V 4A half-bridge MOSFET gate driver (TIM1_CH1/CH1N)"))
    P.append(bp.Part("R2", "2mOhm_3W", "R_2512_Shunt", "WSLP25122L000FEA", "Vishay", "B_Sync_Buck_MPPT", 61.5, 17.5, 0, "F.Cu", 7.2, 3.6, 0.3,
                     pads=bp.pads_2512_shunt("VBAT_PRE", "VBAT_BUS"), desc="Battery charge current shunt (2mOhm, 3W)"))
    P.append(bp.Part("C_E2", "220uF_63V", "CP_Radial_D10mm_P5mm", "EEU-FC1J221", "Panasonic", "C_Battery", 61.5, 27.5, 0, "F.Cu", 10.2, 10.2, 0.35, bp.pads_elec_10mm("VBAT_BUS", "PGND"), desc="Battery output bulk low-ESR elec"))
    P.append(bp.Part("C4", "10uF_63V", "C_1210", "CL32B106KBJNNNE", "Samsung", "B_Sync_Buck_MPPT", 61.5, 11.5, 0, "F.Cu", 4.4, 2.9, 0.25, bp.pads_1210("VBAT_BUS", "PGND"), desc="Battery HF ceramic"))
    # Gate drive passives
    for ref, val, px, py, rot, n1, n2, d in [
        ("RG1", "4.7R",     31.0, 11.8, 0, "DRV_HO", "HS_G", "Buck HS gate R"),
        ("RG2", "4.7R",     31.0, 32.8, 0, "DRV_LO", "LS_G", "Buck LS gate R"),
        ("C5",  "100nF_25V",41.5, 31.8, 0, "DRV_HB", "SW_NODE", "Bootstrap cap"),
        ("C6",  "2.2uF_25V",41.5, 41.2, 0, "+12V_DRV", "PGND", "UCC27211 VDD bypass"),
        ("R3",  "10k",      47.5, 36.5, 90,"PWM_HI", "PGND", "HI default OFF pull-down"),
        ("R4",  "10k",      49.8, 36.5, 90,"PWM_LI", "PGND", "LI default OFF pull-down"),
        ("R5",  "10R",      36.0, 41.2, 0, "VAC_PRE", "INA1_INP", "INA1 PV filter+"),
        ("R6",  "10R",      36.0, 43.2, 0, "VAC_BUS", "INA1_INM", "INA1 PV filter-"),
        ("R7",  "10R",      56.0, 41.2, 0, "VBAT_PRE","INA2_INP", "INA2 BAT filter+"),
        ("R8",  "10R",      56.0, 43.2, 0, "VBAT_BUS","INA2_INM", "INA2 BAT filter-"),
    ]:
        P.append(bp.Part(ref, val, "R_0603" if ref.startswith("R") else "C_0603", "0603-STD", "Yageo/Samsung", "B_Sync_Buck_MPPT", px, py, rot, "F.Cu", 2.5, 1.2, 0.2, bp.pads_0603(n1, n2), desc=d))

    # ---- BLOCK C: Battery Fuse & TVS ----
    P.append(bp.Part("F2", "20A_58VDC", "Fuse_Blade_20A_58V", "0297020.WXNV", "Littelfuse", "C_Battery", 47.0, 57.5, 0, "F.Cu", 14.5, 5.8, 0.35,
                     pads=bp.pads_fuse_holder("BAT_RAW", "VBAT_BUS"), desc="Battery 20A 58VDC fuse"))
    P.append(bp.Part("D2", "SMCJ33A", "D_SMC_DO-214AB", "SMCJ33A", "Littelfuse", "C_Battery", 47.0, 49.0, 180, "F.Cu", 9.2, 6.1, 0.35,
                     pads=bp.pads_smc("VBAT_BUS", "PGND"), desc="Battery 33V TVS (Vc 53.3V)"))

    # ---- Dual INA228 (PV @ 0x40, BAT @ 0x41) ----
    P.append(bp.Part("U7", "INA228_PV_0x40", "VSSOP-10_DGS_P0.5mm", "INA228AIDGSR", "TI", "B_Sync_Buck_MPPT", 37.5, 49.5, 0, "F.Cu", 5.8, 3.6, 0.3,
                     pads=bp.pads_vssop10({1:"GND",2:"GND",3:"INA1_ALERT",4:"I2C1_SDA",5:"I2C1_SCL",6:"+3V3",7:"GND",8:"VAC_BUS",9:"INA1_INM",10:"INA1_INP"}),
                     desc="PV 20-bit MPPT power meter (0x40; 60V <= 85V max)"))
    P.append(bp.Part("U9", "INA228_BAT_0x41", "VSSOP-10_DGS_P0.5mm", "INA228AIDGSR", "TI", "C_Battery", 56.5, 49.5, 0, "F.Cu", 5.8, 3.6, 0.3,
                     pads=bp.pads_vssop10({1:"GND",2:"+3V3",3:"INA2_ALERT",4:"I2C1_SDA",5:"I2C1_SCL",6:"+3V3",7:"GND",8:"VBAT_BUS",9:"INA2_INM",10:"INA2_INP"}),
                     desc="Battery 20-bit CC/CV & Coulomb counter (0x41)"))

    # ---- BLOCK D: Smart High-Side Load Switch (10A, TPS48110-Q1) ----
    P.append(bp.Part("Q4", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", "D_Load", 62.5, 57.5, 270, "F.Cu", 5.4, 6.8, 0.3,
                     pads=bp.pads_tdson8("LOAD_GATE", "LOAD_SW_OUT", "VLOAD_24V"),
                     extra_vias=[(1.0, 0.0, "VLOAD_24V", 0.6, 0.3)], desc="100V load N-FET fed by 24.8V regulated bus (<=26V max!)"))
    P.append(bp.Part("R19", "2mOhm_3W", "R_2512_Shunt", "WSLP25122L000FEA", "Vishay", "D_Load", 70.5, 61.5, 0, "F.Cu", 7.2, 3.6, 0.3,
                     pads=bp.pads_2512_shunt("LOAD_SW_OUT", "VLOAD_OUT"), desc="Load current sense shunt (2mOhm, 3W)"))
    P.append(bp.Part("D_FW", "SS510", "D_SMC_DO-214AB", "SS510", "Vishay", "D_Load", 71.5, 54.0, 180, "F.Cu", 9.2, 6.1, 0.3,
                     pads=bp.pads_smc("VLOAD_OUT", "PGND"), desc="Inductive load freewheel Schottky (100V, 5A)"))
    tps_nets = {1:"TPS_EN",2:"TPS_OV",3:"TPS_INP",4:"LOAD_FLT_T",5:"LOAD_FLT_I",6:"GND",7:"TPS_IMON",8:"TPS_IWRN",9:"TPS_TMR",
                10:"VBAT_BUS",11:"TPS_ISCP",12:"LOAD_CS_P",13:"LOAD_CS_N",14:"GND",15:"",17:"LOAD_GATE",18:"LOAD_GATE",19:"LOAD_SW_OUT",20:"TPS_BST"}
    P.append(bp.Part("U4", "TPS48110-Q1", "VSSOP-19_DGX_P0.5mm", "TPS48110-Q1", "TI", "D_Load", 68.5, 44.5, 0, "F.Cu", 6.2, 5.8, 0.3,
                     pads=bp.pads_dgx19_tps48110(tps_nets), desc="Smart 10A load driver w/ IMON & OCP/SCP"))
    P.append(bp.Part("Q5", "2N7002", "SOT-23-3", "2N7002", "Onsemi", "D_Load", 61.5, 44.5, 0, "F.Cu", 3.0, 3.0, 0.25,
                     pads=bp.pads_sot23_3("LOAD_EN_INV", "GND", "TPS_EN"), desc="MCU open-drain OFF pull-down"))
    for ref, val, px, py, rot, n1, n2, d in [
        ("R20","931k_1%", 75.5, 42.0, 0, "VBAT_BUS","TPS_EN",   "UVLO top"),
        ("R21","23.2k_1%",75.5, 44.0, 0, "TPS_EN","TPS_OV",     "UVLO-OV mid"),
        ("R22","35.7k_1%",75.5, 46.0, 0, "TPS_OV","GND",        "OV bot"),
        ("R23","100R_1%", 63.0, 39.2, 0, "LOAD_SW_OUT","LOAD_CS_P","CS+ RSET"),
        ("R24","100R_1%", 66.8, 39.2, 0, "VLOAD_OUT","LOAD_CS_N","CS- Kelvin"),
        ("R25","10k_1%",  71.5, 39.2, 0, "TPS_IMON","GND",      "RIMON 15A->2.7V"),
        ("R26","1k",      75.5, 48.0, 0, "TPS_IMON","ADC_IMON", "ADC prot R"),
        ("R27","10k_1%",  71.5, 37.0, 0, "TPS_IWRN","GND",      "OCP warn ~12A"),
        ("R28","20k_1%",  75.5, 37.0, 0, "TPS_ISCP","GND",      "SCP ~28A"),
        ("C7", "47nF_25V",75.5, 39.2, 0, "TPS_TMR","GND",       "TMR cap"),
        ("C8", "100nF_25V",61.5, 36.8,0, "TPS_BST","LOAD_SW_OUT","TPS BST cap"),
        ("R29","10k",     61.5, 34.8, 0, "+3V3","TPS_INP",      "INP pull-up"),
    ]:
        P.append(bp.Part(ref, val, "R_0603" if ref.startswith("R") else "C_0603", "0603-STD", "Yageo/Samsung", "D_Load", px, py, rot, "F.Cu", 2.5, 1.2, 0.2, bp.pads_0603(n1, n2), desc=d))

    # ---- BLOCK E: 100V Aux Power (12V DRV + 5V RS485/Aux + 3.3V LDO) ----
    P.append(bp.Part("D_OR1", "SS310", "D_SMC_DO-214AB", "SS310", "Vishay", "E_Aux_Power", 73.5, 11.5, 0, "F.Cu", 9.2, 6.1, 0.3, bp.pads_smc("VIN_OR", "VAC_BUS"), desc="Diode-OR from 60V PV"))
    P.append(bp.Part("D_OR2", "SS310", "D_SMC_DO-214AB", "SS310", "Vishay", "E_Aux_Power", 84.5, 11.5, 0, "F.Cu", 9.2, 6.1, 0.3, bp.pads_smc("VIN_OR", "VBAT_BUS"), desc="Diode-OR from BAT"))
    P.append(bp.Part("U5", "LM5164_12V", "HSOIC-8-1EP_DDA_PowerPAD", "LM5164DDAR", "TI", "E_Aux_Power", 73.5, 21.0, 0, "F.Cu", 7.0, 5.2, 0.3,
                     pads=bp.pads_soic8_epad({1:"GND",2:"VIN_OR",3:"VIN_OR",4:"U5_FB",5:"U5_SW",6:"PG_12V",7:"U5_BST",8:"U5_RON"}, "GND"),
                     extra_vias=[(-0.6,0.0,"GND",0.55,0.3),(0.6,0.0,"GND",0.55,0.3)], desc="100V->12.1V buck for UCC27211 gate driver"))
    P.append(bp.Part("L2", "33uH_1.5A", "L_6x6mm_Shielded", "SRR0604-330ML_EQ", "Bourns", "E_Aux_Power", 73.5, 30.0, 0, "F.Cu", 6.6, 6.6, 0.3, bp.pads_2pin(5.0, 2.2, 3.6, ("U5_SW", "+12V_DRV")), desc="12V aux inductor"))
    P.append(bp.Part("U6", "LM5164_5V", "HSOIC-8-1EP_DDA_PowerPAD", "LM5164DDAR", "TI", "E_Aux_Power", 84.5, 21.0, 0, "F.Cu", 7.0, 5.2, 0.3,
                     pads=bp.pads_soic8_epad({1:"GND",2:"VIN_OR",3:"VIN_OR",4:"U6_FB",5:"U6_SW",6:"PG_5V",7:"U6_BST",8:"U6_RON"}, "GND"),
                     extra_vias=[(-0.6,0.0,"GND",0.55,0.3),(0.6,0.0,"GND",0.55,0.3)], desc="100V->5.0V buck for COM aux & 3.3V LDO"))
    P.append(bp.Part("L3", "22uH_1.8A", "L_6x6mm_Shielded", "SRR0604-220ML_EQ", "Bourns", "E_Aux_Power", 84.5, 30.0, 0, "F.Cu", 6.6, 6.6, 0.3, bp.pads_2pin(5.0, 2.2, 3.6, ("U6_SW", "+5V_AUX")), desc="5V aux inductor"))
    P.append(bp.Part("U12", "TLV75533PDBVR", "SOT-23-5", "TLV75533PDBVR", "TI", "E_Aux_Power", 83.5, 38.5, 0, "F.Cu", 3.0, 3.6, 0.3,
                     pads=pads_sot23_5("+5V_SYS", "GND", "+5V_SYS", "", "+3V3"), desc="5V->3.3V 500mA LDO for MCU"))
    P.append(bp.Part("D_USB", "SS14", "D_SMA_DO-214AC", "SS14", "Vishay", "E_Aux_Power", 91.5, 38.5, 90, "F.Cu", 5.0, 3.0, 0.3,
                     bp.pads_2pin(4.0, 1.8, 1.8, ("+5V_SYS", "VBUS_5V")), desc="USB-C 5V OR diode"))
    P.append(bp.Part("D_5V", "SS14", "D_SMA_DO-214AC", "SS14", "Vishay", "E_Aux_Power", 91.5, 31.0, 90, "F.Cu", 5.0, 3.0, 0.3,
                     bp.pads_2pin(4.0, 1.8, 1.8, ("+5V_SYS", "+5V_AUX")), desc="Aux 5V OR diode"))
    for ref, val, px, py, rot, n1, n2, d in [
        ("R30","909k_1%", 73.5, 16.0, 0, "+12V_DRV","U5_FB","12V FB top"),
        ("R31","100k_1%", 78.2, 16.0, 0, "U5_FB","GND",     "12V FB bot"),
        ("R32","100k_1%", 73.5, 25.2, 0, "U5_RON","GND",    "12V 300kHz RON"),
        ("C9", "2.2nF_50V",79.0, 20.5,90,"U5_BST","U5_SW",  "U5 BST"),
        ("R33","316k_1%", 84.5, 16.0, 0, "+5V_AUX","U6_FB", "5V FB top"),
        ("R34","100k_1%", 89.2, 16.0, 0, "U6_FB","GND",     "5V FB bot"),
        ("R35","41.2k_1%",84.5, 25.2, 0, "U6_RON","GND",    "5V 300kHz RON"),
        ("C10","2.2nF_50V",89.8, 20.5,90,"U6_BST","U6_SW",  "U6 BST"),
        ("C11","10uF_25V", 83.5, 42.8,0, "+3V3","GND",      "3.3V bulk"),
    ]:
        P.append(bp.Part(ref, val, "R_0603" if ref.startswith("R") else "C_0603", "0603-STD", "Yageo/Samsung", "E_Aux_Power", px, py, rot, "F.Cu", 2.5, 1.2, 0.2, bp.pads_0603(n1, n2), desc=d))

    # ---- BLOCK F: STM32G0B1CBT6 (GP non-N!) + Internal FDCAN & SWD ----
    v3_mcu = {
        1:"LED_PV", 2:"LED_BAT", 3:"LED_LOAD", 4:"+3V3", 5:"+3V3_A", 6:"+3V3", 7:"GND", 8:"NRST",
        9:"RS485_DE", 10:"LOAD_EN_INV", 11:"ADC_IMON", 12:"ADC_VBAT", 13:"RS485_TX", 14:"RS485_RX",
        15:"ADC_VPV", 16:"ADC_NTC_BAT", 17:"ADC_NTC_PCB", 18:"LOAD_FLT_I", 19:"INA1_ALERT", 20:"INA2_ALERT",
        21:"PG_12V", 22:"PG_5V", 23:"", 24:"", 25:"PWM_LI", 26:"", 27:"LOAD_FLT_T", 28:"PWM_HI",
        29:"UART1_TX", 30:"", 31:"", 32:"UART1_RX", 33:"USB_DM", 34:"USB_DP", 35:"SWDIO", 36:"SWCLK_BOOT0",
        37:"", 38:"FDCAN1_RX", 39:"FDCAN1_TX", 40:"", 41:"", 42:"", 43:"", 44:"LED_ALERT", 45:"I2C1_SCL", 46:"I2C1_SDA", 47:"LED_ALARM", 48:"LED_FAULT"
    }
    P.append(bp.Part("U2", "STM32G0B1CBT6", "LQFP-48_7x7mm_P0.5mm", "STM32G0B1CBT6", "ST", "F_MCU_Comms", 99.5, 36.5, 0, "F.Cu", 9.8, 9.8, 0.35,
                     pads=bp.pads_lqfp48(v3_mcu), desc="v3.0 Tracer MPPT MCU (TIM1 PWM, Modbus RS485, FDCAN, USB FS; non-N!)"))
    P.append(bp.Part("U13", "TCAN332GDR", "SOIC-8_P1.27mm", "TCAN332GDR", "TI", "F_MCU_Comms", 101.0, 18.0, 0, "F.Cu", 6.8, 5.2, 0.3,
                     pads=bp.pads_soic8_epad({1:"FDCAN1_TX",2:"GND",3:"+3V3",4:"FDCAN1_RX",5:"",6:"CANL",7:"CANH",8:""}, epad_net=None),
                     desc="Internal 3.3V CAN FD transceiver (smart BMS)"))
    P.append(bp.Part("J6", "CAN_INT_3P", "PinHeader_1x03_P2.54mm", "HDR-1X3", "Generic", "F_MCU_Comms", 99.5, 9.5, 90, "F.Cu", 2.8, 7.8, 0.3,
                     pads=bp.pads_hdr_1xN(3, ["CANH", "CANL", "GND"]), desc="Internal FDCAN BMS header"))
    P.append(bp.Part("J4", "SWD_INT_5P", "PinHeader_1x05_P2.54mm", "HDR-1X5", "Generic", "F_MCU_Comms", 109.5, 36.5, 0, "F.Cu", 2.8, 12.8, 0.3,
                     pads=bp.pads_hdr_1xN(5, ["+3V3","SWDIO","GND","SWCLK_BOOT0","NRST"]), desc="Internal SWD debug header"))
    P.append(bp.Part("J10", "USB-C_INT", "USB_C_Receptacle_16P", "TYPE-C-31-M-12", "Korean Hroparts", "F_MCU_Comms", 104.0, 52.0, 0, "F.Cu", 9.6, 6.2, 0.3, allow_edge=False,
                     pads=pads_usbc_16p(), desc="Internal USB-C pre-potting config/debug port"))
    P.append(bp.Part("U11", "USBLC6-2SC6", "SOT-23-6", "USBLC6-2SC6", "ST", "F_MCU_Comms", 95.0, 49.0, 0, "F.Cu", 3.0, 3.6, 0.25,
                     pads=bp.pads_sot23_6({1:"USB_DP",2:"GND",3:"USB_DM",4:"USB_DM_R",5:"VBUS_5V",6:"USB_DP_R"}), desc="USB FS ESD protection"))
    for ref, val, px, py, rot, n1, n2, d in [
        ("R36","4.7k",    92.5, 25.0, 0, "+3V3","I2C1_SCL", "I2C1 SCL pull-up"),
        ("R37","4.7k",    96.0, 25.0, 0, "+3V3","I2C1_SDA", "I2C1 SDA pull-up"),
        ("R38","100k_1%", 95.5, 44.5, 0, "VBAT_BUS","ADC_VBAT","VBAT div top"),
        ("R39","10k_1%",  99.0, 44.5, 0, "ADC_VBAT","GND",  "VBAT div bot"),
        ("R40","220k_1%",102.5, 44.5, 0, "VAC_BUS","ADC_VPV","VPV 60V div top"),
        ("R41","10k_1%", 106.0, 44.5, 0, "ADC_VPV","GND",   "VPV div bot"),
        ("R42","5.1k_1%",102.0, 57.5, 0, "USB_CC1","GND",   "USB-C CC1"),
        ("R43","5.1k_1%",106.0, 57.5, 0, "USB_CC2","GND",   "USB-C CC2"),
        ("R44","10k_1%", 108.0, 22.0, 90,"+3V3","ADC_NTC_BAT","Bat NTC pull-up"),
        ("R45","10k_1%", 110.2, 22.0, 90,"+3V3","ADC_NTC_PCB","PCB NTC pull-up"),
        ("TH2","10k_NTC",110.2, 26.2, 90,"ADC_NTC_PCB","GND", "PCB thermal derate NTC"),
        ("C12","100nF",  107.0, 14.5, 0, "+3V3","GND",      "CAN bypass"),
        ("C13","100nF",   95.6, 29.2, 0, "+3V3","GND",      "MCU VDD bypass"),
        ("FB1","600R",    95.6, 27.2, 0, "+3V3","+3V3_A",   "VDDA ferrite"),
        ("C14","100nF",   90.0, 27.0, 0, "+3V3_A","GND",    "VREF+ bypass"),
        ("R46","10k",     90.5, 44.5, 0, "+3V3","NRST",     "NRST pull-up"),
        ("R47","120R",   106.5, 18.0, 90,"CANH","CANL",     "CAN 120R term (DNP)"),
        ("R50","1k",      53.0,  4.6, 0, "LED_PV","LED_PV_A",       "LED CHG/PV resistor"),
        ("LED1","GREEN",  56.2,  4.6, 0, "LED_PV_A","GND",          "CHG/PV charging status LED"),
        ("R51","1k",      59.5,  4.6, 0, "LED_BAT","LED_BAT_A",     "LED BAT resistor"),
        ("LED2","BLUE",   62.7,  4.6, 0, "LED_BAT_A","GND",         "BAT/OK status LED"),
        ("R52","1k",      66.0,  4.6, 0, "LED_LOAD","LED_LOAD_A",   "LED LOAD resistor"),
        ("LED3","AMBER",  69.2,  4.6, 0, "LED_LOAD_A","GND",        "LOAD status LED"),
        ("R53","1k",      72.5,  4.6, 0, "LED_ALERT","LED_ALERT_A", "LED ALERT resistor"),
        ("LED4","YELLOW", 75.7,  4.6, 0, "LED_ALERT_A","GND",       "ALERT status LED (PB5: derate/warn)"),
        ("R54","1k",      79.0,  4.6, 0, "LED_ALARM","LED_ALARM_A", "LED ALARM resistor"),
        ("LED5","ORANGE", 82.2,  4.6, 0, "LED_ALARM_A","GND",       "ALARM status LED (PB8: LVD/temp/OV)"),
        ("R55","1k",      85.5,  4.6, 0, "LED_FAULT","LED_FAULT_A", "LED FAULT resistor"),
        ("LED6","RED",    88.7,  4.6, 0, "LED_FAULT_A","GND",       "FAULT status LED (PB9: SCP/OCP/thermal/I2C)"),
    ]:
        P.append(bp.Part(ref, val, "LED_0603" if ref.startswith("LED") else ("R_0603" if ref.startswith(("R","TH","L")) else "C_0603"), "0603-STD", "Various", "F_MCU_Comms", px, py, rot, "F.Cu", 2.5, 1.2, 0.2, bp.pads_0603(n1, n2), desc=d))

    # ---- BLOCK G: RS485 Modbus RTU + 5V/200mA Protected COM Aux ----
    P.append(bp.Part("U8", "THVD1450DR", "SOIC-8_P1.27mm", "THVD1450DR", "TI", "G_RS485_COM", 86.5, 55.5, 0, "F.Cu", 6.8, 5.2, 0.3,
                     pads=bp.pads_soic8_epad({1:"RS485_RX",2:"RS485_DE",3:"RS485_DE",4:"RS485_TX",5:"GND",6:"RS485_A",7:"RS485_B",8:"+3V3"}, epad_net=None),
                     desc="3.3V RS485 Modbus transceiver w/ +-12kV ESD"))
    P.append(bp.Part("D_RS", "SM712", "SOT-23-3", "SM712", "Littelfuse", "G_RS485_COM", 86.5, 62.5, 0, "F.Cu", 3.0, 3.0, 0.25,
                     pads=bp.pads_sot23_3("RS485_A", "RS485_B", "GND"), desc="RS485 -7V/+12V TVS array"))
    P.append(bp.Part("F_AUX", "PPTC_200mA", "F_0805", "MF-NSMF020X", "Bourns", "G_RS485_COM", 94.5, 62.5, 0, "F.Cu", 3.1, 1.6, 0.25,
                     pads=bp.pads_0805("+5V_AUX", "+5V_AUX_OUT"), desc="200mA resettable polyfuse for Tracer COM 5V out"))
    P.append(bp.Part("R48", "120R_1%", "R_0603", "RC0603FR-07120RL", "Yageo", "G_RS485_COM", 86.5, 66.0, 0, "F.Cu", 2.5, 1.2, 0.2,
                     pads=bp.pads_0603("RS485_A", "RS485_B"), desc="RS485 120R termination"))
    P.append(bp.Part("R49", "10k", "R_0603", "RC0603FR-0710KL", "Yageo", "G_RS485_COM", 94.5, 58.0, 0, "F.Cu", 2.5, 1.2, 0.2,
                     pads=bp.pads_0603("RS485_DE", "GND"), desc="RS485 DE/RE default RX"))
    # Keep J_COM/UART1 clean (note UART1 header optional test pads not placed outside)
    P.append(bp.Part("J5", "UART1_DBG_3P", "PinHeader_1x03_P2.54mm", "HDR-1X3", "Generic", "F_MCU_Comms", 109.5, 62.5, 0, "F.Cu", 2.8, 7.8, 0.3,
                     pads=bp.pads_hdr_1xN(3, ["UART1_TX","UART1_RX","GND"]), desc="Internal UART1 debug pads"))

    # ---- Dedicated 24.80V (<=26.0V max!) Regulated Load Output Buck (LM5145RGYR) ----
    bp.add_lm5145_24v8_stage(parts=P, x0=16.0, y0=69.0, in_net="VBAT_BUS", out_net="VLOAD_24V", block="D3_OutReg_24V8")

    # ---- Single-Point Star-Ground Tie (In1.Cu GND <-> B.Cu PGND via 0R 1206 jumper) ----
    P.append(bp.Part("R_NT1", "0R_1206_STAR", "R_1206_StarTie", "RC1206JR-070RL", "Yageo", "E_Aux_Power", 58.0, 64.0, 0, "F.Cu", 4.6, 2.2, 0.25,
                     pads=[bp.PadDef("1", -1.5, 0.0, 1.2, 1.8, shape="roundrect", net="GND"),
                           bp.PadDef("2", +1.5, 0.0, 1.2, 1.8, shape="roundrect", net="PGND")],
                     extra_vias=[(-3.0, 0.0, "GND", 0.7, 0.35), (+3.0, 0.0, "PGND", 0.7, 0.35)],
                     desc="Single-point star-ground tie linking In1.Cu GND and B.Cu PGND"))
    return P


def build_v3_tracks(parts: List[bp.Part]):
    by_ref = {p.ref: p for p in parts}
    def px(r, n):
        p = by_ref[r]
        for pd in p.pads:
            if pd.num == n:
                return p.world_pad(pd)
        raise KeyError(f"{r}.{n}")
    tracks, vias = [], []
    def seg(pts, w, lyr, net):
        for i in range(len(pts) - 1):
            tracks.append((pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w, lyr, net))
    for p in parts:
        for dx, dy, vn, sz, dr in p.extra_vias:
            rad = math.radians(-p.rot)
            vias.append((p.x + dx*math.cos(rad) - dy*math.sin(rad), p.y + dx*math.sin(rad) + dy*math.cos(rad), sz, dr, vn))

    # PV -> Fuse -> TVS -> LM5050/Q1 -> R1 -> Buck Q2/Q3 -> L1 -> R2 -> VBAT
    seg([px("J_PV","1"), (27.5, 65.5), (12.05, 65.5), px("F1","1")], 3.2, "F.Cu", "PV_RAW")
    seg([px("F1","2"), (20.8, 53.5), px("D1","1")], 2.6, "F.Cu", "PV_FUSED")
    seg([px("F1","2"), (25.6, 55.6), (25.6, 53.6), (31.75, 53.6), px("Q1","1")], 2.0, "F.Cu", "PV_FUSED")
    seg([px("Q1","5"), px("R1","1")], 3.4, "F.Cu", "VAC_PRE")
    seg([px("R1","2"), (26.5, 38.0), (26.5, 29.0), (31.0, 29.0), px("Q2","5")], 3.4, "F.Cu", "VAC_BUS")
    seg([px("Q2","2"), (31.0, 22.5), px("Q3","5")], 3.8, "F.Cu", "SW_NODE")
    seg([(31.0, 22.5), px("L1","1")], 4.0, "F.Cu", "SW_NODE")
    seg([px("L1","2"), px("R2","1")], 3.8, "F.Cu", "VBAT_PRE")
    seg([px("R2","2"), px("C_E2","1")], 3.6, "F.Cu", "VBAT_BUS")

    # VBAT_BUS B.Cu spine -> J_BAT/F2/D2/Q4/D_OR2
    seg([px("J_BAT","1"), (47.0, 65.0), (41.55, 65.0), px("F2","1")], 3.2, "F.Cu", "BAT_RAW")
    seg([px("F2","2"), (51.0, 54.5), px("D2","1"), (50.3, 46.0), (47.0, 46.0)], 2.4, "F.Cu", "VBAT_BUS")
    for vx, vy in [(47.0, 46.0), (61.5, 32.0), (61.5, 53.0), (88.0, 11.5)]:
        vias.append((vx, vy, 1.0, 0.5, "VBAT_BUS"))
    seg([(47.0, 46.0), (61.5, 46.0), (61.5, 32.0)], 3.4, "B.Cu", "VBAT_BUS")
    seg([(61.5, 46.0), (61.5, 53.0)], 3.2, "B.Cu", "VBAT_BUS")
    seg([(61.5, 32.0), (88.0, 32.0), (88.0, 11.5)], 1.2, "B.Cu", "VBAT_BUS")

    # Load Q4 -> R19 -> J_LOAD
    seg([px("Q4","2"), px("R19","1")], 3.6, "F.Cu", "LOAD_SW_OUT")
    seg([px("R19","2"), (66.5, 65.5), px("J_LOAD","1")], 3.6, "F.Cu", "VLOAD_OUT")
    seg([px("R19","2"), px("D_FW","1")], 2.5, "F.Cu", "VLOAD_OUT")

    # Gate drives & RS485 differential pair
    seg([px("U1","3"), px("RG1","2")], 0.4, "F.Cu", "DRV_HO")
    seg([px("RG1","1"), px("Q2","4")], 0.4, "F.Cu", "HS_G")
    seg([px("U1","8"), px("RG2","2")], 0.4, "F.Cu", "DRV_LO")
    seg([px("RG2","1"), px("Q3","4")], 0.4, "F.Cu", "LS_G")
    seg([px("U8","6"), px("D_RS","1"), (86.5, 68.0), px("J_COM","1")], 0.35, "F.Cu", "RS485_A")
    seg([px("U8","7"), px("D_RS","2"), (89.5, 68.0), px("J_COM","2")], 0.35, "F.Cu", "RS485_B")

    # Aux 12V & 3.3V spine on In2.Cu
    seg([px("U5","5"), px("L2","1")], 1.0, "F.Cu", "U5_SW")
    seg([px("U6","5"), px("L3","1")], 1.0, "F.Cu", "U6_SW")
    vias.extend([(76.0, 30.0, 0.75, 0.35, "+12V_DRV"), (41.5, 34.0, 0.75, 0.35, "+12V_DRV"),
                 (83.5, 42.8, 0.75, 0.35, "+3V3"), (94.0, 34.0, 0.75, 0.35, "+3V3")])
    seg([(76.0, 30.0), (41.5, 30.0), (41.5, 34.0)], 0.6, "In2.Cu", "+12V_DRV")
    seg([(83.5, 42.8), (83.5, 34.0), (94.0, 34.0)], 0.65, "In2.Cu", "+3V3")

    # Star GND-PGND tie + perimeter stitching
    vias.append((53.0, 44.5, 0.9, 0.45, "PGND"))
    seg([(53.0, 44.5), (53.0, 46.5)], 1.2, "B.Cu", "GND")
    for sx, sy in [(11, 10), (11, 35), (11, 62), (38, 9), (53, 9), (90, 9), (108, 9), (108, 48), (108, 69), (79, 69), (42, 66)]:
        vias.append((sx, sy, 0.7, 0.35, "GND"))

    return tracks, vias


def write_v3_schematic_svg(parts: List[bp.Part]) -> str:
    W, H = 1680, 1188
    by_ref = {p.ref: p for p in parts}
    eg.PIN_NAMES["U1"] = {1:"VDD",2:"HB",3:"HO",4:"HS",5:"HI",6:"LI",7:"VSS",8:"LO",9:"EP"}
    eg.PIN_NAMES["U3"] = {1:"VS",2:"GND",3:"OFF",4:"IN",5:"GATE",6:"OUT"}
    eg.PIN_NAMES["U8"] = {1:"RO",2:"~RE",3:"DE",4:"DI",5:"GND",6:"A",7:"B",8:"VCC"}
    eg.PIN_NAMES["U9"] = eg.PIN_NAMES["U7"]
    eg.PIN_NAMES["U11"] = {1:"I/O1",2:"GND",3:"I/O2",4:"I/O2",5:"VBUS",6:"I/O1"}
    eg.PIN_NAMES["U12"] = {1:"IN",2:"GND",3:"EN",4:"NC",5:"OUT"}
    eg.PIN_NAMES["U13"] = eg.PIN_NAMES["U8"]

    el: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="ui-sans-serif,system-ui,-apple-system,Arial,sans-serif">',
        '<rect x="0" y="0" width="1680" height="1188" fill="#fcfcf9"/>',
        '<rect x="18" y="18" width="1644" height="1152" fill="none" stroke="#1e293b" stroke-width="2"/>',
        '<rect x="38" y="34" width="1604" height="48" rx="6" fill="#0f172a"/>',
        '<text x="54" y="56" font-size="16.5" font-weight="700" fill="#f8fafc">STM32G0B1 TRACER2606BP-CLASS 60V/10A MPPT CONTROLLER (v3.0 — 114×78 mm POTTED)</text>',
        '<text x="54" y="73" font-size="10" fill="#94a3b8">PV 60V Cold (SMDJ60A) → LM5050-1 → UCC27211 100V Sync Buck (TIM1 MPPT) → 12V/24V SLA &amp; 4S/8S LiFePO4 → TPS48110 10A Load | RS485 Modbus + 5V/200mA COM</text>',
    ]
    def blk(bx, by, bw, bh, title, col):
        el.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="#fff" stroke="{col}" stroke-width="1.4" stroke-dasharray="6,3"/>')
        el.append(f'<rect x="{bx+8}" y="{by-9}" width="{min(bw-16,len(title)*6.4+16):.0f}" height="18" rx="4" fill="{col}"/>')
        el.append(f'<text x="{bx+16}" y="{by+3.5}" font-size="9.2" font-weight="700" fill="#fff">{html.escape(title)}</text>')
    def cbox(ref, cx, cy, w=84, pitch=13.5):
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

    blk(38, 102, 485, 250, "BLOCK A: 60V PV INPUT, SMDJ60A & LM5050-1 IDEAL DIODE", "#b91c1c")
    cbox("J_NTC", 52, 128, 78, 14); cbox("J_PV", 52, 182, 78, 14)
    eg.draw_ic_svg(el, by_ref["U3"], 182, 232, 100, 14)
    eg.draw_mosfet_svg(el, by_ref["Q1"], 390, 238)
    pgrid(["F1","D1","R1","C1"], 374, 130, 1, 0, 22)

    blk(38, 370, 485, 200, "BLOCK C: 12V/24V BATTERY PORT + INA228 (0x41)", "#c2410c")
    cbox("J_BAT", 52, 400, 78, 14)
    eg.draw_ic_svg(el, by_ref["U9"], 182, 456, 104, 13.0)
    pgrid(["F2","D2","C_E2"], 374, 402, 1, 0, 34)

    blk(38, 590, 485, 450, "BLOCK D: SMART 10A LOAD SWITCH (TPS48110-Q1)", "#0369a1")
    cbox("J_LOAD", 52, 620, 78, 14)
    eg.draw_mosfet_svg(el, by_ref["Q4"], 368, 636)
    eg.draw_ic_svg(el, by_ref["U4"], 130, 690, 110, 12.8)
    eg.draw_mosfet_svg(el, by_ref["Q5"], 180, 920)
    pgrid(["R19","D_FW","R20","R21","R22","R23","R24","R25","R26","R27","R28","C7","C8","R29"], 368, 690, 1, 0, 23)

    blk(542, 102, 548, 520, "BLOCK B: 100V SYNCHRONOUS BUCK MPPT (UCC27211 + STM32 TIM1)", "#a16207")
    eg.draw_ic_svg(el, by_ref["U1"], 630, 140, 112, 14.5)
    eg.draw_ic_svg(el, by_ref["U7"], 900, 140, 104, 13.5)
    eg.draw_mosfet_svg(el, by_ref["Q2"], 635, 290)
    eg.draw_mosfet_svg(el, by_ref["Q3"], 835, 290)
    eg.draw_2pin_svg(el, by_ref["L1"], 985, 290)
    pgrid(["C2","C3","C_E1","C4","R2","RG1","RG2","C5","C6","R3","R4","R5","R6","R7","R8"], 635, 355, 3, 178, 34)

    blk(542, 642, 548, 398, "BLOCK E: 100V AUX POWER (12V DRV + 5V COM + 3.3V LDO)", "#1d4ed8")
    eg.draw_ic_svg(el, by_ref["U5"], 628, 676, 102, 13.5)
    eg.draw_ic_svg(el, by_ref["U6"], 896, 676, 102, 13.5)
    eg.draw_ic_svg(el, by_ref["U12"], 896, 825, 96, 13.5)
    pgrid(["D_OR1","D_OR2","L2","L3","D_USB","D_5V","R30","R31","R32","C9","R33","R34","R35","C10","C11"], 634, 830, 2, 140, 24)

    blk(1108, 102, 534, 670, "BLOCK F: STM32G0B1CBT6 (GP NON-N), INTERNAL FDCAN/USB/SWD", "#0f766e")
    eg.draw_ic_svg(el, by_ref["U2"], 1272, 132, 176, 12.8)
    eg.draw_ic_svg(el, by_ref["U13"], 1185, 480, 108, 12.8)
    eg.draw_ic_svg(el, by_ref["U11"], 1445, 480, 96, 12.8)
    cbox("J6", 1124, 595, 72, 12); cbox("J4", 1264, 595, 72, 12); cbox("J5", 1396, 595, 72, 12); cbox("J10", 1502, 588, 72, 11.5)
    pgrid(["R36","R37","R38","R39","R40","R41","R42","R43","R44","R45","TH2","C12","C13","FB1","C14","R46","R47","R50","LED1","R51","LED2","R52","LED3","R53","LED4","R54","LED5","R55","LED6"], 1200, 672, 4, 122, 12.2)

    blk(1108, 790, 534, 250, "BLOCK G: TRACER COM PORT (RS485 MODBUS + 5V/200mA)", "#6d28d9")
    cbox("J_COM", 1126, 822, 82, 14)
    eg.draw_ic_svg(el, by_ref["U8"], 1306, 818, 112, 13.5)
    eg.draw_mosfet_svg(el, by_ref["Q5"], 1530, 860) if False else None
    pgrid(["D_RS","F_AUX","R48","R49"], 1230, 972, 2, 210, 28)

    el.append('<rect x="38" y="1068" width="1604" height="82" rx="5" fill="#f8fafc" stroke="#0f172a" stroke-width="1.5"/>')
    el.append('<text x="54" y="1093" font-size="11.5" font-weight="700" fill="#0f172a">TRACER2606BP-CLASS v3.0  •  60V COLD PV  •  100V SYNC BUCK (UCC27211)  •  12/24V SLA + 4S/8S LiFePO4  •  RS485 MODBUS + 5V/200mA</text>')
    el.append('<text x="54" y="1115" font-size="9" fill="#334155">114×78 mm 4L 2oz/1oz/1oz/2oz ENIG (fits 124×89×30 mm potted aluminum enclosure) | Bottom pigtails: NTC · PV+- · BATT+- · LOAD+- · COM</text>')
    el.append('<text x="54" y="1134" font-size="9" fill="#b91c1c">NOTE: SMDJ60A clamps 96.8V @31A (&lt;100V FETs/LM5164/LM5050, &lt;120V UCC27211). Add external clamp/series R if lightning-surge exposure; verify INA228 PV node vs 85V max.</text>')
    el.append('</svg>\n')
    out_path = os.path.join(V3_DIR, "schematic_full_v3.svg")
    with open(out_path, "w") as f:
        f.write("\n".join(el))
    ET.parse(out_path)
    return out_path


def main():
    ow, oh, orad, oout, ogerb = bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR
    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = V3_W, V3_H, V3_R, V3_DIR, V3_GERB

    parts = build_v3_parts()
    errors, warnings = bp.check_drc(parts)
    tracks, vias = build_v3_tracks(parts)

    bp.write_kicad_pro()
    bp.write_kicad_pcb(parts, tracks, vias)
    bp.write_kicad_sch(parts)
    bp.write_bom_and_cpl(parts)
    for ext in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
        os.replace(os.path.join(V3_DIR, f"stm32_solar_pmb{ext}"), os.path.join(V3_DIR, f"stm32_solar_pmb_v3{ext}"))

    _, _, total_hits, zip_path = eg.export_gerbers(parts, tracks, vias)
    os.replace(zip_path, os.path.join(V3_DIR, "stm32_solar_pmb_v3_gerbers.zip"))
    write_v3_schematic_svg(parts)

    with open(os.path.join(V3_DIR, "README.md"), "w") as f:
        f.write(f"""# STM32G0B1 Tracer2606BP-Class MPPT Controller (v3.0)

- **Enclosure target:** **114 × 78 mm** 4-layer FR-4 (2 oz outer / 1 oz inner, ENIG) fitting inside a **124 × 89 × 30 mm** die-cast aluminum potted IP67/IP68 housing.
- **PV Input:** **60 V cold Voc** (`46 V` @ 25 °C), `260 W @ 24 V` / `130 W @ 12 V`, `F1 15 A 72VDC` + `SMDJ60A` (`Vc = 96.8 V`) + `LM5050-1` (`100 V` transient ideal diode) + `CSD19532Q5B` (`100 V`, `4.9 mΩ`).
- **MPPT Power Stage:** STM32-driven **100 V synchronous buck** (`UCC27211DDAR` `120 V 4 A` driver + `2× CSD19532Q5B` + `22 µH` `Isat ≥ 16 A` shielded inductor) via `TIM1_CH1` (`PA8`, pin 28) / `TIM1_CH1N` (`PB13`, pin 25).
- **Bottom-edge pigtails (exact Tracer2606BP order):** `NTC` · `PV+ / PV-` · `BATT+ / BATT-` · `LOAD+ / LOAD-` · `COM (RS485 A/B, +5V_AUX 200 mA PPTC, GND)`.
- **Internal pre-potting debug:** `USB-C` (`TYPE-C-31-M-12`), `SWD`, `UART1`, and `FDCAN1` (`TCAN332GDR`).
- **Firmware:** Select `-DBOARD_PMB_V3_TRACER60V` (`pio run -e pmb_v3_tracer60v`).
- **Automated Checks:** `{len(parts)}` parts, `{len(tracks)}` tracks, `{len(vias)}` vias, `{total_hits}` drills, `{len(errors)}` overlap/edge errors, `{len(warnings)}` single-pin warnings.
""")

    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = ow, oh, orad, oout, ogerb
    print(f"v3.0 Tracer Generated: {len(parts)} parts, {len(tracks)} tracks, {len(vias)} vias, {total_hits} drills")
    print(f"v3.0 Checks -> Overlaps/Edge Errors: {len(errors)}, Single-pin Net Warnings: {len(warnings)}")
    for e in errors:
        print("  ERR :", e)
    for w in warnings:
        print("  WARN:", w)


if __name__ == "__main__":
    main()
