#!/usr/bin/env python3
"""
Deterministic KiCad 8 project generator for the
STM32G0B1CBT6 8S LiFePO4 (25.6 V) 100-250 W Solar MPPT Power Management Board.

Outputs into /data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb:
  - stm32_solar_pmb.kicad_pro   (KiCad 8 project & netclasses)
  - stm32_solar_pmb.kicad_sch   (KiCad 8 schematic with embedded symbols & blocks)
  - stm32_solar_pmb.kicad_pcb   (KiCad 8 4-layer PCB with pads, routing, zones, vias, silk)
  - bom_jlcpcb.csv              (JLCPCB-style BOM with MPNs & notes)
  - cpl_jlcpcb.csv              (Pick-and-place centroid file derived directly from PCB)
  - preview.html                (Interactive PCB/Net/BOM inspector)
  - README.md                   (Specs, verified calculations, bring-up & DRC checklist)
"""

from __future__ import annotations

import csv
import json
import math
import os
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

OUT_DIR = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb"
os.makedirs(OUT_DIR, exist_ok=True)

BOARD_W = 116.0  # mm
BOARD_H = 104.0  # mm (+16 mm for LM5145 24.8V regulated <=26V output stage)
CORNER_R = 3.0   # mm


def uid(tag: str = "") -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"stm32-solar-pmb:{tag}"))


# Deterministic UID counter so reruns produce identical files
_uid_seq = 0


def next_uid(prefix: str = "e") -> str:
    global _uid_seq
    _uid_seq += 1
    return uid(f"{prefix}:{_uid_seq}")


@dataclass
class PadDef:
    num: str
    x: float  # local offset mm
    y: float
    w: float
    h: float
    shape: str = "rect"       # rect, roundrect, circle, oval
    ptype: str = "smd"        # smd, thru_hole, np_thru_hole
    drill: float = 0.0
    net: str = ""
    layers: str = '"F.Cu" "F.Paste" "F.Mask"'
    rratio: float = 0.2


@dataclass
class Part:
    ref: str
    val: str
    fp_name: str
    mpn: str
    mfr: str
    block: str
    x: float
    y: float
    rot: float = 0.0
    layer: str = "F.Cu"
    body_w: float = 2.0
    body_h: float = 1.2
    courtyard_pad: float = 0.35
    pads: List[PadDef] = field(default_factory=list)
    desc: str = ""
    dnp: bool = False
    allow_edge: bool = False
    extra_vias: List[Tuple[float, float, str, float, float]] = field(default_factory=list)  # dx,dy,net,size,drill
    silk_note: str = ""

    def world_pad(self, p: PadDef) -> Tuple[float, float]:
        rad = math.radians(-self.rot)  # KiCad CCW positive in Y-down screen coords
        wx = self.x + p.x * math.cos(rad) - p.y * math.sin(rad)
        wy = self.y + p.x * math.sin(rad) + p.y * math.cos(rad)
        return (wx, wy)

    def courtyard_bbox(self) -> Tuple[float, float, float, float]:
        rad = math.radians(self.rot)
        c, s = abs(math.cos(rad)), abs(math.sin(rad))
        hw = 0.5 * (self.body_w * c + self.body_h * s) + self.courtyard_pad
        hh = 0.5 * (self.body_w * s + self.body_h * c) + self.courtyard_pad
        return (self.x - hw, self.y - hh, self.x + hw, self.y + hh)


# --- Footprint builders (verified physical dimensions) ---

def pads_2pin(pitch: float, pw: float, ph: float, nets: Tuple[str, str], ptype: str = "smd", drill: float = 0.0) -> List[PadDef]:
    layers = '"*.Cu" "*.Mask"' if ptype == "thru_hole" else '"F.Cu" "F.Paste" "F.Mask"'
    shape = "circle" if ptype == "thru_hole" else "roundrect"
    return [
        PadDef("1", -pitch / 2, 0, pw, ph, shape=shape, ptype=ptype, drill=drill, net=nets[0], layers=layers),
        PadDef("2", +pitch / 2, 0, pw, ph, shape=shape, ptype=ptype, drill=drill, net=nets[1], layers=layers),
    ]


def pads_0603(n1: str, n2: str) -> List[PadDef]:
    return pads_2pin(1.6, 0.9, 0.95, (n1, n2))


def pads_0805(n1: str, n2: str) -> List[PadDef]:
    return pads_2pin(2.0, 1.1, 1.4, (n1, n2))


def pads_1210(n1: str, n2: str) -> List[PadDef]:
    return pads_2pin(3.0, 1.3, 2.6, (n1, n2))


def pads_2512_shunt(n1: str, n2: str) -> List[PadDef]:
    return pads_2pin(5.0, 2.1, 3.3, (n1, n2))


def pads_smc(n1: str, n2: str) -> List[PadDef]:
    # DO-214AB (SMC): pad 1 = cathode (band), pad 2 = anode
    return pads_2pin(6.6, 2.5, 3.3, (n1, n2))


def pads_tdson8(g_net: str, s_net: str, d_net: str) -> List[PadDef]:
    # Infineon SuperSO8 / PG-TDSON-8 (BSC040N08NS5): 1-3=S, 4=G, 5-8=D (big tab)
    pads = []
    xs = [-1.905, -0.635, 0.635, 1.905]
    for i in range(3):
        pads.append(PadDef(str(i + 1), xs[i], 2.75, 0.72, 1.25, shape="roundrect", net=s_net))
    pads.append(PadDef("4", xs[3], 2.75, 0.72, 1.25, shape="roundrect", net=g_net))
    # Drain exposed tab combining pins 5-8
    pads.append(PadDef("5", 0.0, -1.05, 4.45, 3.45, shape="roundrect", net=d_net, rratio=0.06))
    return pads


def pads_xt60pw(net_pos: str, net_neg: str) -> List[PadDef]:
    # Amass XT60PW-M/F right-angle PCB mount: 7.2 mm power pin pitch + 2 anchor slots
    return [
        PadDef("1", 0.0, -3.6, 4.6, 4.6, shape="circle", ptype="thru_hole", drill=3.0, net=net_pos, layers='"*.Cu" "*.Mask"'),
        PadDef("2", 0.0, +3.6, 4.6, 4.6, shape="circle", ptype="thru_hole", drill=3.0, net=net_neg, layers='"*.Cu" "*.Mask"'),
        PadDef("MP1", 5.5, -5.8, 2.8, 2.8, shape="circle", ptype="thru_hole", drill=1.8, net="GND", layers='"*.Cu" "*.Mask"'),
        PadDef("MP2", 5.5, +5.8, 2.8, 2.8, shape="circle", ptype="thru_hole", drill=1.8, net="GND", layers='"*.Cu" "*.Mask"'),
    ]


def pads_vqfn36_bq25756(pin_nets: Dict[int, str]) -> List[PadDef]:
    # TI RRV0036A (VQFN-36, 5.0 x 6.0 mm, 0.5 mm pitch; 10 pins on long sides? No: 8x10 -> 2x8 + 2x10 = 36!)
    # Top/Bottom: 8 pins (x pitch 0.5, span 3.5), Left/Right: 10 pins (y pitch 0.5, span 4.5)
    pads = []
    # Pin 1..10 along left edge top->bottom (x=-2.5)
    for i in range(10):
        p = i + 1
        pads.append(PadDef(str(p), -2.55, -2.25 + i * 0.5, 0.85, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    # Pin 11..18 along bottom edge left->right (y=+3.05)
    for i in range(8):
        p = 11 + i
        pads.append(PadDef(str(p), -1.75 + i * 0.5, +3.05, 0.28, 0.85, shape="roundrect", net=pin_nets.get(p, "")))
    # Pin 19..28 along right edge bottom->top (x=+2.55)
    for i in range(10):
        p = 19 + i
        pads.append(PadDef(str(p), +2.55, +2.25 - i * 0.5, 0.85, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    # Pin 29..36 along top edge right->left (y=-3.05)
    for i in range(8):
        p = 29 + i
        pads.append(PadDef(str(p), +1.75 - i * 0.5, -3.05, 0.28, 0.85, shape="roundrect", net=pin_nets.get(p, "")))
    # Thermal pad 37 (EPAD)
    pads.append(PadDef("37", 0.0, 0.0, 3.4, 4.4, shape="rect", net=pin_nets.get(37, "PGND")))
    return pads


def pads_lqfp48(pin_nets: Dict[int, str]) -> List[PadDef]:
    # 7x7 mm body, 0.5 mm pitch, 12 pins per side
    pads = []
    for i in range(12):
        p = i + 1
        pads.append(PadDef(str(p), -4.35, -2.75 + i * 0.5, 1.3, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    for i in range(12):
        p = 13 + i
        pads.append(PadDef(str(p), -2.75 + i * 0.5, +4.35, 0.28, 1.3, shape="roundrect", net=pin_nets.get(p, "")))
    for i in range(12):
        p = 25 + i
        pads.append(PadDef(str(p), +4.35, +2.75 - i * 0.5, 1.3, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    for i in range(12):
        p = 37 + i
        pads.append(PadDef(str(p), +2.75 - i * 0.5, -4.35, 0.28, 1.3, shape="roundrect", net=pin_nets.get(p, "")))
    return pads


def pads_sot23_6(pin_nets: Dict[int, str]) -> List[PadDef]:
    # 0.95 mm pitch, 2.7 mm row spacing
    return [
        PadDef("1", -0.95, +1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[1]),
        PadDef("2",  0.00, +1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[2]),
        PadDef("3", +0.95, +1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[3]),
        PadDef("4", +0.95, -1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[4]),
        PadDef("5",  0.00, -1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[5]),
        PadDef("6", -0.95, -1.3, 0.6, 1.1, shape="roundrect", net=pin_nets[6]),
    ]


def pads_soic8_epad(pin_nets: Dict[int, str], epad_net: Optional[str] = "GND") -> List[PadDef]:
    # HSOIC-8 (DDA) 1.27 mm pitch, 5.4 mm row span, thermal pad
    pads = []
    for i in range(4):
        pads.append(PadDef(str(i + 1), -2.7, -1.905 + i * 1.27, 1.55, 0.62, shape="roundrect", net=pin_nets[i + 1]))
    for i in range(4):
        pads.append(PadDef(str(5 + i), +2.7, +1.905 - i * 1.27, 1.55, 0.62, shape="roundrect", net=pin_nets[5 + i]))
    if epad_net is not None:
        pads.append(PadDef("9", 0.0, 0.0, 2.6, 3.3, shape="rect", net=epad_net))
    return pads


def pads_vssop10(pin_nets: Dict[int, str]) -> List[PadDef]:
    # INA228 DGS-10: 0.5 mm pitch, 4.4 mm row span
    pads = []
    for i in range(5):
        pads.append(PadDef(str(i + 1), -2.2, -1.0 + i * 0.5, 1.25, 0.28, shape="roundrect", net=pin_nets[i + 1]))
    for i in range(5):
        pads.append(PadDef(str(6 + i), +2.2, +1.0 - i * 0.5, 1.25, 0.28, shape="roundrect", net=pin_nets[6 + i]))
    return pads


def pads_dgx19_tps48110(pin_nets: Dict[int, str]) -> List[PadDef]:
    # TPS48110-Q1 DGX-19 (20-pin VSSOP body with pin 16 intentionally omitted for 0.8 mm HV clearance)
    # 0.5 mm pitch, 10 slots per side
    pads = []
    for i in range(10):
        p = i + 1
        pads.append(PadDef(str(p), -2.35, -2.25 + i * 0.5, 1.35, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    for i in range(10):
        p = 11 + i
        if p == 16:
            continue  # omitted pin for creepage/clearance per TI datasheet
        pads.append(PadDef(str(p), +2.35, +2.25 - i * 0.5, 1.35, 0.28, shape="roundrect", net=pin_nets.get(p, "")))
    return pads


def pads_hdr_1xN(n: int, nets: List[str], pitch: float = 2.54) -> List[PadDef]:
    y0 = -pitch * (n - 1) / 2
    pads = []
    for i in range(n):
        pads.append(PadDef(str(i + 1), 0.0, y0 + i * pitch, 1.7, 1.7,
                           shape="rect" if i == 0 else "circle",
                           ptype="thru_hole", drill=1.0, net=nets[i], layers='"*.Cu" "*.Mask"'))
    return pads


def pads_fuse_holder(n1: str, n2: str) -> List[PadDef]:
    # Mini automotive blade / radial fuse clip footprint (e.g., 10.9 mm pitch)
    return [
        PadDef("1", -5.45, 0.0, 3.6, 3.0, shape="oval", ptype="thru_hole", drill=1.8, net=n1, layers='"*.Cu" "*.Mask"'),
        PadDef("2", +5.45, 0.0, 3.6, 3.0, shape="oval", ptype="thru_hole", drill=1.8, net=n2, layers='"*.Cu" "*.Mask"'),
    ]


def pads_elec_10mm(n_pos: str, n_neg: str) -> List[PadDef]:
    return [
        PadDef("1", -2.5, 0.0, 2.2, 2.2, shape="rect", ptype="thru_hole", drill=1.0, net=n_pos, layers='"*.Cu" "*.Mask"'),
        PadDef("2", +2.5, 0.0, 2.2, 2.2, shape="circle", ptype="thru_hole", drill=1.0, net=n_neg, layers='"*.Cu" "*.Mask"'),
    ]


def pads_sot23_3(pin1: str, pin2: str, pin3: str) -> List[PadDef]:
    # 2N7002: 1=G, 2=S, 3=D
    return [
        PadDef("1", -0.95, +1.05, 0.65, 1.0, shape="roundrect", net=pin1),
        PadDef("2", +0.95, +1.05, 0.65, 1.0, shape="roundrect", net=pin2),
        PadDef("3",  0.00, -1.05, 0.65, 1.0, shape="roundrect", net=pin3),
    ]


def pads_vqfn20(nets: Dict[int, str], epad_net: Optional[str] = "PGND") -> List[PadDef]:
    """VQFN-20 3.5x4.5mm P0.5mm (LM5145RGYR)."""
    pads: List[PadDef] = []
    for i in range(6):
        pads.append(PadDef(str(i + 1), -2.0, -1.25 + i * 0.5, 0.85, 0.28, shape="roundrect", net=nets.get(i + 1, "")))
    for i in range(4):
        pads.append(PadDef(str(i + 7), -0.75 + i * 0.5, +2.45, 0.28, 0.85, shape="roundrect", net=nets.get(i + 7, "")))
    for i in range(6):
        pads.append(PadDef(str(i + 11), +2.0, +1.25 - i * 0.5, 0.85, 0.28, shape="roundrect", net=nets.get(i + 11, "")))
    for i in range(4):
        pads.append(PadDef(str(i + 17), +0.75 - i * 0.5, -2.45, 0.28, 0.85, shape="roundrect", net=nets.get(i + 17, "")))
    if epad_net is not None:
        pads.append(PadDef("21", 0.0, 0.0, 2.1, 3.1, shape="rect", net=epad_net))
    return pads


def add_lm5145_24v8_stage(parts: List[Part], x0: float, y0: float,
                          in_net: str = "VBAT_BUS", out_net: str = "VLOAD_24V",
                          block: str = "D3_OutReg_24V8") -> None:
    """Dedicated 24.80V (<=26.0V max!) 10A sync buck stage so loads never see 28.8V CV."""
    lm_nets = {
        1: "REG_EN", 2: "REG_RT", 3: "REG_SS", 4: "REG_COMP", 5: "REG_FB", 6: "PGND",
        7: "", 8: "PGND", 9: "", 10: "", 11: "REG_ILIM", 12: "PGND",
        13: "REG_LO", 14: "REG_VCC", 15: "PGND", 16: "", 17: "REG_BST", 18: "REG_HO",
        19: "REG_SW", 20: in_net,
    }
    parts.append(Part("U14", "LM5145RGYR", "VQFN-20_3.5x4.5mm_P0.5mm", "LM5145RGYR", "TI", block,
                      x0 + 8.0, y0 + 5.0, 0, "F.Cu", 4.8, 5.8, 0.3,
                      pads=pads_vqfn20(lm_nets, "PGND"),
                      extra_vias=[(-0.5, 0.0, "PGND", 0.5, 0.28), (0.5, 0.0, "PGND", 0.5, 0.28)],
                      desc="75V sync buck reg -> 24.80V (<=26V max!) even during 28.8V 8S CV charge"))
    parts.append(Part("Q_R1", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", block,
                      x0 + 16.5, y0 + 2.5, 0, "F.Cu", 5.4, 6.2, 0.3,
                      pads=pads_tdson8("REG_HO", "REG_SW", in_net),
                      extra_vias=[(-1.0, -0.8, in_net, 0.55, 0.28)],
                      desc="24.8V reg high-side 100V N-FET (4.9mOhm)"))
    parts.append(Part("Q_R2", "CSD19532Q5B", "SON5x6_VSONP8", "CSD19532Q5B", "TI", block,
                      x0 + 16.5, y0 + 10.2, 0, "F.Cu", 5.4, 6.2, 0.3,
                      pads=pads_tdson8("REG_LO", "PGND", "REG_SW"),
                      extra_vias=[(-1.0, -0.8, "REG_SW", 0.55, 0.28)],
                      desc="24.8V reg low-side 100V sync N-FET (4.9mOhm)"))
    parts.append(Part("L_OUT", "10uH_15A", "L_10x10mm_Shielded", "SRP1038C-100M_EQ", "Bourns", block,
                      x0 + 26.8, y0 + 6.0, 0, "F.Cu", 10.4, 10.4, 0.35,
                      pads=pads_2pin(8.4, 3.0, 4.6, ("REG_SW", out_net)),
                      desc="24.8V/10A output buck inductor (Isat>=15A)"))
    parts.append(Part("C_RO1", "22uF_50V", "C_1210", "CL32B226KOJNNNE", "Samsung", block,
                      x0 + 35.5, y0 + 3.8, 0, "F.Cu", 4.4, 2.9, 0.25,
                      pads=pads_1210(out_net, "PGND"), desc="24.8V regulated output cap"))
    parts.append(Part("C_RO2", "22uF_50V", "C_1210", "CL32B226KOJNNNE", "Samsung", block,
                      x0 + 35.5, y0 + 8.0, 0, "F.Cu", 4.4, 2.9, 0.25,
                      pads=pads_1210(out_net, "PGND"), desc="24.8V regulated output cap"))
    passives = [
        ("R_RFB1", "300k_1%",  "R_0603", "RC0603FR-07300KL", x0 + 1.5, y0 + 1.5, (out_net, "REG_FB"), "FB top: 0.8*(1+300k/10k)=24.80V (<=26V)"),
        ("R_RFB2", "10k_1%",   "R_0603", "RC0603FR-0710KL",  x0 + 1.5, y0 + 3.6, ("REG_FB", "PGND"),  "FB bot (Vref=0.800V +/-1%)"),
        ("R_RT",   "33.2k_1%", "R_0603", "RC0603FR-0733K2L", x0 + 1.5, y0 + 5.7, ("REG_RT", "PGND"),  "300kHz switching clock"),
        ("R_REN",  "100k",     "R_0603", "RC0603FR-07100KL", x0 + 1.5, y0 + 7.8, (in_net, "REG_EN"),  "Always-on EN (>12V)"),
        ("R_RILIM","10k_1%",   "R_0603", "RC0603FR-0710KL",  x0 + 1.5, y0 + 9.9, ("REG_ILIM", "PGND"),"Cycle-by-cycle ILIM"),
        ("C_RSS",  "47nF_25V", "C_0603", "CL10B473KA8NNNC",  x0 + 8.0, y0 + 10.2,("REG_SS", "PGND"),  "Soft-start cap"),
        ("C_RBST", "100nF_25V","C_0603", "CL10B104KA8NNNC",  x0 + 8.0, y0 + 12.2,("REG_BST", "REG_SW"),"HS BST cap"),
        ("C_RVCC", "2.2uF_16V","C_0603", "CL10A225KO8NNNC",  x0 + 11.5,y0 + 12.2,("REG_VCC", "PGND"), "7.5V VCC bypass"),
        ("R_RCMP", "10k_1%",   "R_0603", "RC0603FR-0710KL",  x0 + 1.5, y0 + 12.0,("REG_COMP", "REG_CMP_N"), "LM5145 Type-II comp R"),
        ("C_RCMP", "4.7nF_25V","C_0603", "CL10B472KA8NNNC",  x0 + 4.7, y0 + 12.0,("REG_CMP_N", "PGND"),     "LM5145 Type-II comp C"),
    ]
    for ref, val, fp, mpn, px, py, nets, desc in passives:
        parts.append(Part(ref, val, fp, mpn, "Yageo/Samsung", block, px, py, 0, "F.Cu",
                          2.5, 1.2, 0.2, pads_0603(nets[0], nets[1]), desc=desc))


def build_parts() -> List[Part]:
    parts: List[Part] = []

    # ---- Mounting Holes ----
    for idx, (hx, hy) in enumerate([(5.0, 5.0), (BOARD_W - 5.0, 5.0), (5.0, BOARD_H - 5.0), (BOARD_W - 5.0, BOARD_H - 5.0)], 1):
        parts.append(Part(
            ref=f"H{idx}", val="M3_MTG", fp_name="MountingHole_3.2mm_M3_Pad",
            mpn="MECH-M3", mfr="Generic", block="Mechanical", x=hx, y=hy,
            body_w=6.2, body_h=6.2, courtyard_pad=0.3,
            pads=[PadDef("1", 0, 0, 6.0, 6.0, shape="circle", ptype="thru_hole", drill=3.2, net="GND", layers='"*.Cu" "*.Mask"')],
            desc="M3 mounting hole plated to GND"
        ))

    # ---- Block A: Connectors, Fuses, TVS, Ideal Diode (Left Edge & Top-Left) ----
    parts.append(Part(
        ref="J1", val="XT60PW-M_PV", fp_name="Amass_XT60PW-M_1x02_P7.20mm_Horiz",
        mpn="XT60PW-M", mfr="Amass", block="A_PV_Input", x=9.5, y=21.0, rot=0,
        body_w=15.0, body_h=15.6, courtyard_pad=0.4, allow_edge=True,
        pads=pads_xt60pw("PV_RAW", "PGND"), desc="Solar PV Input (24-60V Voc cold max, 10A)",
        silk_note="PV IN 24-60V MAX"
    ))
    parts.append(Part(
        ref="J2", val="XT60PW-M_BAT", fp_name="Amass_XT60PW-M_1x02_P7.20mm_Horiz",
        mpn="XT60PW-M", mfr="Amass", block="C_Battery", x=9.5, y=45.0, rot=0,
        body_w=15.0, body_h=15.6, courtyard_pad=0.4, allow_edge=True,
        pads=pads_xt60pw("BAT_RAW", "PGND"), desc="8S LiFePO4 Battery Port (25.6V nom, 28.8V CV, w/ cell BMS)",
        silk_note="BAT 8S LiFePO4"
    ))
    parts.append(Part(
        ref="J3", val="XT60PW-F_LOAD", fp_name="Amass_XT60PW-F_1x02_P7.20mm_Horiz",
        mpn="XT60PW-F", mfr="Amass", block="D_Load", x=9.5, y=68.0, rot=0,
        body_w=15.0, body_h=15.6, courtyard_pad=0.4, allow_edge=True,
        pads=pads_xt60pw("VLOAD_OUT", "PGND"), desc="Switched Battery-Bus Load Output (20-29.2V, 10A max)",
        silk_note="LOAD OUT 10A"
    ))

    parts.append(Part(
        ref="F1", val="15A_58VDC", fp_name="FuseHolder_MiniBlade_15A",
        mpn="0297015.WXNV", mfr="Littelfuse", block="A_PV_Input", x=27.5, y=21.0,
        body_w=14.5, body_h=6.0, courtyard_pad=0.5,
        pads=pads_fuse_holder("PV_RAW", "PV_FUSED"), desc="Solar input 15A 58VDC mini blade fuse"
    ))
    parts.append(Part(
        ref="F2", val="20A_58VDC", fp_name="FuseHolder_MiniBlade_20A",
        mpn="0297020.WXNV", mfr="Littelfuse", block="C_Battery", x=27.5, y=45.0,
        body_w=14.5, body_h=6.0, courtyard_pad=0.5,
        pads=pads_fuse_holder("BAT_RAW", "VBAT_BUS"), desc="Battery port 20A 58VDC mini blade fuse"
    ))

    parts.append(Part(
        ref="D1", val="SMDJ60A", fp_name="D_SMC_DO-214AB",
        mpn="SMDJ60A", mfr="Littelfuse", block="A_PV_Input", x=39.5, y=13.5, rot=180,
        body_w=9.2, body_h=6.1, courtyard_pad=0.35,
        pads=pads_smc("PV_FUSED", "PGND"), desc="60V PV 3kW TVS (Vbr 66.7-73.7V, Vc 96.8V @31A; add ext clamp for lightning sites)"
    ))
    parts.append(Part(
        ref="D2", val="SMCJ33A", fp_name="D_SMC_DO-214AB",
        mpn="SMCJ33A", mfr="Littelfuse", block="C_Battery", x=41.0, y=45.0, rot=180,
        body_w=9.2, body_h=6.1, courtyard_pad=0.35,
        pads=pads_smc("VBAT_BUS", "PGND"), desc="Battery TVS: Vrwm=33V, Vbr=36.7-40.6V, Vc=53.3V"
    ))

    # Ideal diode U3 + Q1 + VCAP
    parts.append(Part(
        ref="Q1", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="A_PV_Input", x=49.0, y=15.0, rot=90,
        body_w=5.4, body_h=6.8, courtyard_pad=0.4,
        pads=pads_tdson8("IDIODE_GATE", "PV_FUSED", "VAC_PRE"),
        extra_vias=[(-1.0, 0.0, "VAC_PRE", 0.6, 0.3), (-1.0, -1.2, "VAC_PRE", 0.6, 0.3), (-1.0, 1.2, "VAC_PRE", 0.6, 0.3)],
        desc="100V ideal diode N-FET (4.9mOhm max @10V, 24-60V PV reverse/night block)"
    ))
    parts.append(Part(
        ref="U3", val="LM5050-1", fp_name="SOT-23-6_DDC",
        mpn="LM5050MK-1/NOPB", mfr="TI", block="A_PV_Input", x=41.5, y=23.0,
        body_w=3.0, body_h=3.6, courtyard_pad=0.35,
        pads=pads_sot23_6({1: "PV_FUSED", 2: "PGND", 3: "PGND", 4: "PV_FUSED", 5: "IDIODE_GATE", 6: "VAC_PRE"}),
        desc="100V-transient ideal diode OR-ing controller (5-75V op)"
    ))
    parts.append(Part(
        ref="C1", val="100nF_100V", fp_name="C_0603",
        mpn="CL10B104KC8NNNC", mfr="Samsung", block="A_PV_Input", x=41.5, y=27.5,
        body_w=2.5, body_h=1.2, courtyard_pad=0.25,
        pads=pads_0603("PV_FUSED", "PGND"), desc="PV HF decoupling cap (100V)"
    ))
    parts.append(Part(
        ref="C2", val="100nF_100V", fp_name="C_0603",
        mpn="CL10B104KC8NNNC", mfr="Samsung", block="A_PV_Input", x=45.5, y=24.0, rot=90,
        body_w=2.5, body_h=1.2, courtyard_pad=0.25,
        pads=pads_0603("PV_FUSED", "PGND"), desc="PV input HF bypass"
    ))

    # ---- Block B: BQ25756 4-Switch Buck-Boost MPPT Power Stage ----
    parts.append(Part(
        ref="R1", val="2mOhm_3W", fp_name="R_2512_Shunt",
        mpn="WSLP25122L000FEA", mfr="Vishay", block="B_MPPT_Charger", x=57.0, y=15.0,
        body_w=7.2, body_h=3.6, courtyard_pad=0.35,
        pads=pads_2512_shunt("VAC_PRE", "VAC_BUS"), desc="Input current sense shunt (2mOhm, 3W, 1%)"
    ))
    parts.append(Part(
        ref="C3", val="10uF_100V", fp_name="C_1210",
        mpn="C3225X7S2A106K", mfr="TDK", block="B_MPPT_Charger", x=63.6, y=9.5, rot=0,
        body_w=4.4, body_h=2.9, courtyard_pad=0.25,
        pads=pads_1210("VAC_BUS", "PGND"), desc="100V buck input ceramic decoupling"
    ))
    parts.append(Part(
        ref="C4", val="10uF_100V", fp_name="C_1210",
        mpn="C3225X7S2A106K", mfr="TDK", block="B_MPPT_Charger", x=63.6, y=13.5, rot=0,
        body_w=4.4, body_h=2.9, courtyard_pad=0.25,
        pads=pads_1210("VAC_BUS", "PGND"), desc="100V buck input ceramic decoupling"
    ))
    parts.append(Part(
        ref="C_E1", val="220uF_100V", fp_name="CP_Radial_D10.0mm_P5.0mm",
        mpn="EEU-FC2A221_EQ", mfr="Panasonic", block="B_MPPT_Charger", x=52.5, y=28.0,
        body_w=10.2, body_h=10.2, courtyard_pad=0.4,
        pads=pads_elec_10mm("VAC_BUS", "PGND"), desc="100V Solar VAC bulk low-ESR electrolytic"
    ))

    # 4-switch bridge around L1
    parts.append(Part(
        ref="Q2", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="B_MPPT_Charger", x=69.5, y=13.5, rot=0,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35,
        pads=pads_tdson8("HG1_G", "SW1", "VAC_BUS"),
        extra_vias=[(-1.2, -1.0, "VAC_BUS", 0.6, 0.3), (1.2, -1.0, "VAC_BUS", 0.6, 0.3)],
        desc="Buck high-side 100V N-FET (4.9mOhm)"
    ))
    parts.append(Part(
        ref="Q3", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="B_MPPT_Charger", x=69.5, y=22.5, rot=0,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35,
        pads=pads_tdson8("LG1_G", "PGND", "SW1"),
        extra_vias=[(-1.2, -1.0, "SW1", 0.6, 0.3), (1.2, -1.0, "SW1", 0.6, 0.3)],
        desc="Buck low-side 100V N-FET (4.9mOhm)"
    ))
    parts.append(Part(
        ref="L1", val="10uH_22A", fp_name="L_17x17mm_MetalAlloy",
        mpn="SRP1770TA-100M_EQ", mfr="Bourns/Vishay", block="B_MPPT_Charger", x=82.5, y=18.0,
        body_w=17.2, body_h=17.2, courtyard_pad=0.5,
        pads=pads_2pin(14.0, 4.0, 7.0, ("SW1", "SW2")),
        desc="Main buck-boost inductor (10uH, Isat>=22A, Irms>=18A, DCR<=10mOhm; verify exact MPN)"
    ))
    parts.append(Part(
        ref="Q4", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="B_MPPT_Charger", x=95.5, y=22.5, rot=0,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35,
        pads=pads_tdson8("LG2_G", "PGND", "SW2"),
        extra_vias=[(-1.2, -1.0, "SW2", 0.6, 0.3), (1.2, -1.0, "SW2", 0.6, 0.3)],
        desc="Boost low-side 100V N-FET (4.9mOhm)"
    ))
    parts.append(Part(
        ref="Q5", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="B_MPPT_Charger", x=95.5, y=13.5, rot=0,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35,
        pads=pads_tdson8("HG2_G", "SW2", "VBAT_PRE"),
        extra_vias=[(-1.2, -1.0, "VBAT_PRE", 0.6, 0.3), (1.2, -1.0, "VBAT_PRE", 0.6, 0.3)],
        desc="Boost high-side 100V N-FET (4.9mOhm)"
    ))
    parts.append(Part(
        ref="C5", val="10uF_63V", fp_name="C_1210",
        mpn="CL32B106KBJNNNE", mfr="Samsung", block="B_MPPT_Charger", x=102.5, y=12.5, rot=0,
        body_w=4.4, body_h=2.9, courtyard_pad=0.25,
        pads=pads_1210("VBAT_PRE", "PGND"), desc="Boost output ceramic decoupling"
    ))
    parts.append(Part(
        ref="C6", val="10uF_63V", fp_name="C_1210",
        mpn="CL32B106KBJNNNE", mfr="Samsung", block="B_MPPT_Charger", x=102.5, y=16.5, rot=0,
        body_w=4.4, body_h=2.9, courtyard_pad=0.25,
        pads=pads_1210("VBAT_PRE", "PGND"), desc="Boost output ceramic decoupling"
    ))
    parts.append(Part(
        ref="R2", val="2mOhm_3W", fp_name="R_2512_Shunt",
        mpn="WSLP25122L000FEA", mfr="Vishay", block="B_MPPT_Charger", x=104.5, y=24.0, rot=90,
        body_w=7.2, body_h=3.6, courtyard_pad=0.35,
        pads=pads_2512_shunt("VBAT_PRE", "VBAT_BUS"), desc="Battery current sense shunt (2mOhm, 3W, 1%)"
    ))
    parts.append(Part(
        ref="C_E2", val="220uF_63V", fp_name="CP_Radial_D10.0mm_P5.0mm",
        mpn="EEU-FC1J221", mfr="Panasonic", block="C_Battery", x=104.5, y=35.0,
        body_w=10.2, body_h=10.2, courtyard_pad=0.4,
        pads=pads_elec_10mm("VBAT_BUS", "PGND"), desc="Battery VBAT bulk low-ESR electrolytic"
    ))

    # Gate resistors (2.2 Ohm)
    parts.append(Part("RG1", "2.2R", "R_0603", "RC0603FR-072R2L", "Yageo", "B_MPPT_Charger", 69.5, 8.2, 0, "F.Cu", 2.5, 1.2, 0.2, pads_0603("HIDRV1", "HG1_G"), desc="Buck HS gate resistor"))
    parts.append(Part("RG2", "2.2R", "R_0603", "RC0603FR-072R2L", "Yageo", "B_MPPT_Charger", 69.5, 27.6, 0, "F.Cu", 2.5, 1.2, 0.2, pads_0603("LODRV1", "LG1_G"), desc="Buck LS gate resistor"))
    parts.append(Part("RG3", "2.2R", "R_0603", "RC0603FR-072R2L", "Yageo", "B_MPPT_Charger", 95.5, 27.6, 0, "F.Cu", 2.5, 1.2, 0.2, pads_0603("LODRV2", "LG2_G"), desc="Boost LS gate resistor"))
    parts.append(Part("RG4", "2.2R", "R_0603", "RC0603FR-072R2L", "Yageo", "B_MPPT_Charger", 95.5, 8.2, 0, "F.Cu", 2.5, 1.2, 0.2, pads_0603("HIDRV2", "HG2_G"), desc="Boost HS gate resistor"))

    # BQ25756 (U1) pinout verified from TI datasheet Table 4-1
    bq_nets = {
        1: "I2C1_SCL", 2: "I2C1_SDA", 3: "CHG_INT", 4: "CHG_STAT1", 5: "CHG_STAT2",
        6: "CHG_PG", 7: "CHG_CE", 8: "BQ_TS", 9: "BQ_ICHG", 10: "BQ_ILIM",
        11: "BQ_FBG", 12: "BQ_FB", 13: "BQ_SRN", 14: "BQ_SRP", 15: "", 16: "",
        17: "PGND", 18: "SW1", 19: "HIDRV1", 20: "BTST1", 21: "+10V_DRV",
        22: "BQ_FSW", 23: "BTST2", 24: "HIDRV2", 25: "SW2", 26: "LODRV2",
        27: "PGND", 28: "LODRV1", 29: "BQ_REGN", 30: "BQ_ACN", 31: "", 32: "BQ_ACP",
        33: "BQ_ACOV", 34: "BQ_ACUV", 35: "VAC_BUS", 36: "PGND", 37: "PGND",
    }
    parts.append(Part(
        ref="U1", val="BQ25756RRVR", fp_name="VQFN-36_5x6mm_P0.5mm_RRV",
        mpn="BQ25756RRVR", mfr="TI", block="B_MPPT_Charger", x=82.5, y=35.5,
        body_w=6.2, body_h=7.2, courtyard_pad=0.35,
        pads=pads_vqfn36_bq25756(bq_nets),
        extra_vias=[(-0.9, -1.2, "PGND", 0.55, 0.3), (0.9, -1.2, "PGND", 0.55, 0.3),
                    (-0.9, 0.0, "PGND", 0.55, 0.3), (0.9, 0.0, "PGND", 0.55, 0.3),
                    (-0.9, 1.2, "PGND", 0.55, 0.3), (0.9, 1.2, "PGND", 0.55, 0.3)],
        desc="4-switch sync buck-boost solar MPPT charge controller (4.2-70V, I2C 0x6B)"
    ))

    # BQ25756 passives around U1
    bq_pass = [
        ("C7",  "100nF_25V", "C_0603", "CL10B104KA8NNNC", 76.5, 34.0, 0, ("BTST1", "SW1"), "Buck bootstrap cap"),
        ("C8",  "100nF_25V", "C_0603", "CL10B104KA8NNNC", 88.5, 34.0, 0, ("BTST2", "SW2"), "Boost bootstrap cap"),
        ("C9",  "4.7uF_16V", "C_0805", "CL21B475KOFNNNE", 88.5, 31.0, 0, ("BQ_REGN", "PGND"), "REGN 5V LDO bypass"),
        ("C10", "4.7uF_25V", "C_0805", "CL21A475KAQNNNE", 88.5, 37.5, 0, ("+10V_DRV", "PGND"), "DRV_SUP 10V bypass"),
        ("R3",  "110k_1%",   "R_0603", "RC0603FR-07110KL", 88.5, 40.5, 0, ("BQ_FSW", "PGND"), "FSW_SYNC (~300kHz; verify rev table)"),
        ("R4",  "4.99k_1%",  "R_0603", "RC0603FR-074K99L", 75.5, 37.0, 0, ("BQ_ICHG", "PGND"), "ICHG hw limit 10.0A (50/4.99k)"),
        ("R5",  "3.32k_1%",  "R_0603", "RC0603FR-073K32L", 75.5, 39.2, 0, ("BQ_ILIM", "PGND"), "ILIM_HIZ hw limit 15.0A (50/3.32k)"),
        ("R6",  "180k_1%",   "R_0603", "RC0603FR-07180KL", 79.0, 42.0, 90, ("VBAT_BUS", "BQ_FB"), "FB top: 29.18V hw ceiling"),
        ("R7",  "10k_1%",    "R_0603", "RC0603FR-0710KL",  81.2, 42.0, 90, ("BQ_FB", "BQ_FBG"), "FB bottom (Vref=1.536V)"),
        ("R8",  "909k_1%",   "R_0603", "RC0603FR-07909KL", 84.0, 42.0, 90, ("VAC_BUS", "BQ_ACUV"), "ACUV top (23.83V UV)"),
        ("R9",  "24.9k_1%",  "R_0603", "RC0603FR-0724K9L", 86.2, 42.0, 90, ("BQ_ACUV", "BQ_ACOV"), "ACUV-ACOV mid"),
        ("R10", "19.1k_1%",  "R_0603", "RC0603FR-0719K1L", 88.4, 43.3, 90, ("BQ_ACOV", "PGND"), "ACOV bottom (59.87V OV)"),
        ("R11", "10R",       "R_0603", "RC0603FR-0710RL",  70.0, 32.0, 0, ("VAC_PRE", "BQ_ACP"), "ACP Kelvin filter R"),
        ("R12", "10R",       "R_0603", "RC0603FR-0710RL",  70.0, 34.2, 0, ("VAC_BUS", "BQ_ACN"), "ACN Kelvin filter R"),
        ("C11", "100nF_100V","C_0603", "CL10B104KC8NNNC",  66.2, 33.1, 90, ("BQ_ACP", "BQ_ACN"), "ACP/ACN diff filter C"),
        ("R13", "10R",       "R_0603", "RC0603FR-0710RL",  94.0, 33.0, 0, ("VBAT_PRE", "BQ_SRP"), "SRP Kelvin filter R"),
        ("R14", "10R",       "R_0603", "RC0603FR-0710RL",  94.0, 35.2, 0, ("VBAT_BUS", "BQ_SRN"), "SRN Kelvin filter R"),
        ("C12", "100nF_100V","C_0603", "CL10B104KC8NNNC",  97.2, 34.1, 90, ("BQ_SRP", "BQ_SRN"), "SRP/SRN diff filter C"),
        ("R15", "5.23k_1%",  "R_0603", "RC0603FR-075K23L", 75.5, 31.5, 0, ("BQ_REGN", "BQ_TS"), "JEITA TS upper R (10k NTC)"),
        ("R16", "30.1k_1%",  "R_0603", "RC0603FR-0730K1L", 75.5, 29.4, 0, ("BQ_TS", "PGND"), "JEITA TS lower R"),
        ("R17", "10k",       "R_0603", "RC0603FR-0710KL",  72.0, 38.0, 0, ("+3V3", "CHG_CE"), "CE default disabled (pull-up)"),
        ("R18", "10k",       "R_0603", "RC0603FR-0710KL",  72.0, 40.2, 0, ("+3V3", "CHG_INT"), "INT pull-up"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in bq_pass:
        bw, bh = (2.5, 1.2) if "0603" in fp else (3.1, 1.6)
        pf = pads_0603 if "0603" in fp else pads_0805
        parts.append(Part(ref, val, fp, mpn, "Yageo/Samsung", "B_MPPT_Charger", px, py, rot, "F.Cu", bw, bh, 0.22, pf(nets[0], nets[1]), desc=desc))

    # ---- Block D: Smart High-Side Load Switch (TPS48110-Q1) + INA228 ----
    parts.append(Part(
        ref="Q6", val="CSD19532Q5B", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="D_Load", x=35.5, y=64.0, rot=270,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35,
        pads=pads_tdson8("LOAD_GATE", "LOAD_SW_OUT", "VLOAD_24V"),
        extra_vias=[(1.0, 0.0, "VLOAD_24V", 0.6, 0.3), (1.0, -1.2, "VLOAD_24V", 0.6, 0.3), (1.0, 1.2, "VLOAD_24V", 0.6, 0.3)],
        desc="Load switch 100V N-FET fed by 24.8V regulated bus (<=26V max!)"
    ))
    parts.append(Part(
        ref="Q6B", val="CSD19532Q5B_DNP", fp_name="TDSON-8-1_SuperSO8_5x6",
        mpn="CSD19532Q5B", mfr="TI", block="D_Load", x=35.5, y=72.0, rot=270,
        body_w=5.4, body_h=6.8, courtyard_pad=0.35, dnp=True,
        pads=pads_tdson8("LOAD_GATE", "LOAD_SW_OUT", "VLOAD_24V"),
        desc="Optional parallel load N-FET (DNP) for >10A enclosed thermal headroom"
    ))
    parts.append(Part(
        ref="R19", val="2mOhm_3W", fp_name="R_2512_Shunt",
        mpn="WSLP25122L000FEA", mfr="Vishay", block="D_Load", x=25.5, y=64.0, rot=180,
        body_w=7.2, body_h=3.6, courtyard_pad=0.35,
        pads=pads_2512_shunt("VLOAD_OUT", "LOAD_SW_OUT"), desc="Load current sense shunt shared by TPS48110 & INA228 (2mOhm, 3W)"
    ))
    parts.append(Part(
        ref="D_FW", val="SS510", fp_name="D_SMC_DO-214AB",
        mpn="SS510", mfr="SMC/Vishay", block="D_Load", x=25.5, y=73.5, rot=180,
        body_w=9.2, body_h=6.1, courtyard_pad=0.35,
        pads=pads_smc("VLOAD_OUT", "PGND"), desc="Inductive load turn-off freewheel Schottky (100V, 5A)"
    ))
    tps_nets = {
        1: "TPS_EN", 2: "TPS_OV", 3: "TPS_INP", 4: "LOAD_FLT_T", 5: "LOAD_FLT_I",
        6: "GND", 7: "TPS_IMON", 8: "TPS_IWRN", 9: "TPS_TMR", 10: "VBAT_BUS",
        11: "TPS_ISCP", 12: "LOAD_CS_P", 13: "LOAD_CS_N", 14: "GND", 15: "",
        # Pin 16 intentionally omitted for HV clearance (DGX-19)
        17: "LOAD_GATE", 18: "LOAD_GATE", 19: "LOAD_SW_OUT", 20: "TPS_BST",
    }
    parts.append(Part(
        ref="U4", val="TPS48110-Q1", fp_name="VSSOP-19_DGX_P0.5mm",
        mpn="TPS48110-Q1", mfr="TI", block="D_Load", x=48.0, y=64.5,
        body_w=6.2, body_h=5.8, courtyard_pad=0.35,
        pads=pads_dgx19_tps48110(tps_nets),
        desc="Smart high-side driver w/ IMON & 2-level OCP/SCP (pin 16 omitted for clearance)"
    ))
    parts.append(Part(
        ref="U7", val="INA228AIDGSR", fp_name="VSSOP-10_DGS_P0.5mm",
        mpn="INA228AIDGSR", mfr="TI", block="D_Load", x=48.0, y=54.5,
        body_w=5.8, body_h=3.6, courtyard_pad=0.35,
        pads=pads_vssop10({1: "GND", 2: "GND", 3: "INA_ALERT", 4: "I2C1_SDA", 5: "I2C1_SCL",
                           6: "+3V3", 7: "GND", 8: "VLOAD_OUT", 9: "INA_INM", 10: "INA_INP"}),
        desc="85V 20-bit I2C power/energy/Coulomb counter (addr 0x40)"
    ))
    parts.append(Part(
        ref="Q7", val="2N7002", fp_name="SOT-23-3",
        mpn="2N7002", mfr="Onsemi", block="D_Load", x=44.0, y=73.5,
        body_w=3.0, body_h=3.0, courtyard_pad=0.25,
        pads=pads_sot23_3("LOAD_EN_INV", "GND", "TPS_EN"),
        desc="MCU open-drain pull-down to force load switch OFF"
    ))
    tps_pass = [
        ("R20", "931k_1%",  "R_0603", "RC0603FR-07931KL", 54.0, 59.5, 0, ("VBAT_BUS", "TPS_EN"), "UVLO top (~19.8V hw floor)"),
        ("R21", "23.2k_1%", "R_0603", "RC0603FR-0723K2L", 54.0, 61.6, 0, ("TPS_EN", "TPS_OV"), "UVLO-OV mid"),
        ("R22", "35.7k_1%", "R_0603", "RC0603FR-0735K7L", 54.0, 63.7, 0, ("TPS_OV", "GND"), "OV bottom (~32.7V OV)"),
        ("R23", "100R_1%",  "R_0603", "RC0603FR-07100RL", 42.0, 58.0, 0, ("LOAD_SW_OUT", "LOAD_CS_P"), "TPS RSET+ Kelvin R (verify rev)"),
        ("R23B","100R_1%",  "R_0603", "RC0603FR-07100RL", 42.0, 55.8, 0, ("VLOAD_OUT", "LOAD_CS_N"), "TPS CS- Kelvin R"),
        ("R24", "10k_1%",   "R_0603", "RC0603FR-0710KL",  54.0, 65.8, 0, ("TPS_IMON", "GND"), "RIMON: 15A -> ~2.7V"),
        ("R25", "1k",       "R_0603", "RC0603FR-071KL",   54.0, 67.9, 0, ("TPS_IMON", "ADC_IMON"), "ADC series protection R"),
        ("R26", "10k_1%",   "R_0603", "RC0603FR-0710KL",  48.0, 72.5, 0, ("TPS_IWRN", "GND"), "OCP warn R (verify ~12A)"),
        ("R27", "20k_1%",   "R_0603", "RC0603FR-0720KL",  48.0, 74.6, 0, ("TPS_ISCP", "GND"), "SCP R (verify ~28A)"),
        ("C13", "47nF_25V", "C_0603", "CL10B473KA8NNNC",  54.0, 70.0, 0, ("TPS_TMR", "GND"), "Fault blanking timer C"),
        ("C14", "100nF_25V","C_0603", "CL10B104KA8NNNC",  42.0, 60.5, 0, ("TPS_BST", "LOAD_SW_OUT"), "TPS48110 bootstrap cap"),
        ("R28", "10R",      "R_0603", "RC0603FR-0710RL",  42.0, 51.0, 0, ("LOAD_SW_OUT", "INA_INP"), "INA228 Kelvin filter +"),
        ("R29", "10R",      "R_0603", "RC0603FR-0710RL",  42.0, 53.2, 0, ("VLOAD_OUT", "INA_INM"), "INA228 Kelvin filter -"),
        ("C15", "100nF_16V","C_0603", "CL10B104KB8NNNC",  54.0, 53.2, 0, ("+3V3", "GND"), "INA228 bypass"),
        ("R30", "10k",      "R_0603", "RC0603FR-0710KL",  54.0, 55.4, 0, ("+3V3", "TPS_INP"), "TPS INP pull-up (active)"),
        ("R31", "10k",      "R_0603", "RC0603FR-0710KL",  54.0, 57.5, 0, ("+3V3", "LOAD_FLT_I"), "FLT_I pull-up"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in tps_pass:
        parts.append(Part(ref, val, fp, mpn, "Yageo/Samsung", "D_Load", px, py, rot, "F.Cu", 2.5, 1.2, 0.22, pads_0603(nets[0], nets[1]), desc=desc))

    # ---- Block E: Aux Power Bucks (2x LM5164DDAR + Diode-OR) ----
    parts.append(Part("D_OR1", "SS310", "D_SMC_DO-214AB", "SS310", "Vishay", "E_Aux_Power", 62.5, 48.0, 0, "F.Cu", 9.2, 6.1, 0.35, pads_smc("VIN_OR", "VAC_BUS"), desc="Diode-OR from Solar VAC"))
    parts.append(Part("D_OR2", "SS310", "D_SMC_DO-214AB", "SS310", "Vishay", "E_Aux_Power", 73.5, 48.0, 0, "F.Cu", 9.2, 6.1, 0.35, pads_smc("VIN_OR", "VBAT_BUS"), desc="Diode-OR from Battery VBAT"))
    parts.append(Part("C16", "2.2uF_100V", "C_1210", "CL32B225KCJSNNE", "Samsung", "E_Aux_Power", 68.0, 53.5, 0, "F.Cu", 4.4, 2.9, 0.25, pads_1210("VIN_OR", "GND"), desc="VIN_OR HF ceramic"))

    # LM5164 #1 (3.3V always-on)
    parts.append(Part(
        ref="U5", val="LM5164DDAR_3V3", fp_name="HSOIC-8-1EP_DDA_PowerPAD",
        mpn="LM5164DDAR", mfr="TI", block="E_Aux_Power", x=62.5, y=60.5,
        body_w=7.0, body_h=5.2, courtyard_pad=0.35,
        pads=pads_soic8_epad({1: "GND", 2: "VIN_OR", 3: "U5_EN", 4: "U5_FB", 5: "U5_SW", 6: "PG_3V3", 7: "U5_BST", 8: "U5_RON"}, "GND"),
        extra_vias=[(-0.6, -0.7, "GND", 0.55, 0.3), (0.6, -0.7, "GND", 0.55, 0.3), (-0.6, 0.7, "GND", 0.55, 0.3), (0.6, 0.7, "GND", 0.55, 0.3)],
        desc="Always-on 3.3V buck (6-100V, 1A, 10.5uA Iq)"
    ))
    parts.append(Part(
        ref="L2", val="22uH_1.8A", fp_name="L_6x6mm_Shielded",
        mpn="SRR0604-220ML_EQ", mfr="Bourns", block="E_Aux_Power", x=62.5, y=69.5,
        body_w=6.6, body_h=6.6, courtyard_pad=0.35,
        pads=pads_2pin(5.0, 2.2, 3.6, ("U5_SW", "+3V3")), desc="3.3V buck shielded inductor"
    ))
    # LM5164 #2 (10.0V DRV_SUP, MCU gated)
    parts.append(Part(
        ref="U6", val="LM5164DDAR_10V", fp_name="HSOIC-8-1EP_DDA_PowerPAD",
        mpn="LM5164DDAR", mfr="TI", block="E_Aux_Power", x=74.5, y=60.5,
        body_w=7.0, body_h=5.2, courtyard_pad=0.35,
        pads=pads_soic8_epad({1: "GND", 2: "VIN_OR", 3: "DRV_EN", 4: "U6_FB", 5: "U6_SW", 6: "PG_10V", 7: "U6_BST", 8: "U6_RON"}, "GND"),
        extra_vias=[(-0.6, -0.7, "GND", 0.55, 0.3), (0.6, -0.7, "GND", 0.55, 0.3), (-0.6, 0.7, "GND", 0.55, 0.3), (0.6, 0.7, "GND", 0.55, 0.3)],
        desc="Switchable 10.0V DRV_SUP buck (MCU-gated to save standby draw)"
    ))
    parts.append(Part(
        ref="L3", val="22uH_1.8A", fp_name="L_6x6mm_Shielded",
        mpn="SRR0604-220ML_EQ", mfr="Bourns", block="E_Aux_Power", x=74.5, y=69.5,
        body_w=6.6, body_h=6.6, courtyard_pad=0.35,
        pads=pads_2pin(5.0, 2.2, 3.6, ("U6_SW", "+10V_DRV")), desc="10.0V DRV_SUP buck shielded inductor"
    ))
    aux_pass = [
        ("R32", "174k_1%",  "R_0603", "RC0603FR-07174KL", 62.5, 54.6, 0, ("+3V3", "U5_FB"), "3.3V FB top (3.29V)"),
        ("R33", "100k_1%",  "R_0603", "RC0603FR-07100KL", 62.5, 56.4, 0, ("U5_FB", "GND"), "3.3V FB bot"),
        ("R34", "27.4k_1%", "R_0603", "RC0603FR-0727K4L", 62.5, 64.9, 0, ("U5_RON", "GND"), "3.3V ~300kHz RON"),
        ("C17", "2.2nF_50V","C_0603", "CL10B222KB8NNNC",  67.4, 58.8, 90, ("U5_BST", "U5_SW"), "LM5164 #1 BST cap"),
        ("R35", "909k_1%",  "R_0603", "RC0603FR-07909KL", 57.6, 59.5, 90, ("VIN_OR", "U5_EN"), "U5 UVLO top (15.1V on)"),
        ("R36", "100k_1%",  "R_0603", "RC0603FR-07100KL", 57.6, 63.0, 90, ("U5_EN", "GND"), "U5 UVLO bot"),
        ("C18", "22uF_10V", "C_0805", "CL21A226MPQNNNE",  62.5, 74.8, 0, ("+3V3", "GND"), "3.3V output bulk"),
        ("R37", "732k_1%",  "R_0603", "RC0603FR-07732KL", 74.5, 54.6, 0, ("+10V_DRV", "U6_FB"), "10V FB top (9.98V)"),
        ("R38", "100k_1%",  "R_0603", "RC0603FR-07100KL", 74.5, 56.4, 0, ("U6_FB", "GND"), "10V FB bot"),
        ("R39", "82.5k_1%", "R_0603", "RC0603FR-0782K5L", 74.5, 64.9, 0, ("U6_RON", "GND"), "10V ~303kHz RON"),
        ("C19", "2.2nF_50V","C_0603", "CL10B222KB8NNNC",  79.8, 60.5, 90, ("U6_BST", "U6_SW"), "LM5164 #2 BST cap"),
        ("R40", "100k",     "R_0603", "RC0603FR-07100KL", 69.3, 62.2, 90, ("DRV_EN", "GND"), "DRV_EN default OFF pull-down"),
        ("C20", "10uF_25V", "C_0805", "CL21A106KAYNNNE",  74.5, 74.8, 0, ("+10V_DRV", "GND"), "10V output bulk"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in aux_pass:
        bw, bh = (2.5, 1.2) if "0603" in fp else (3.1, 1.6)
        pf = pads_0603 if "0603" in fp else pads_0805
        parts.append(Part(ref, val, fp, mpn, "Yageo/Samsung", "E_Aux_Power", px, py, rot, "F.Cu", bw, bh, 0.22, pf(nets[0], nets[1]), desc=desc))

    # ---- Block F: STM32G0B1CBT6 Supervisor MCU + FDCAN + Headers ----
    # VERIFIED Standard GP LQFP48 pinout (NO -N suffix! Pin 30=PC6, Pin 31=PC7, Pin 6=VDD/VDDA, Pin 7=VSS/VSSA)
    mcu_nets = {
        1: "LED_PV", 2: "", 3: "", 4: "+3V3", 5: "+3V3_A",
        6: "+3V3", 7: "GND", 8: "NRST", 9: "DRV_EN", 10: "LOAD_EN_INV",
        11: "ADC_IMON", 12: "ADC_VBAT", 13: "ADC_VPV", 14: "ADC_NTC_PCB",
        15: "CHG_CE", 16: "CHG_INT", 17: "CHG_PG", 18: "CHG_STAT1",
        19: "CHG_STAT2", 20: "LOAD_FLT_I", 21: "LED_BAT", 22: "LED_LOAD",
        23: "PG_3V3", 24: "PG_10V", 25: "", 26: "", 27: "", 28: "",
        29: "UART1_TX", 30: "INA_ALERT", 31: "LOAD_FLT_T", 32: "UART1_RX",
        33: "", 34: "", 35: "SWDIO", 36: "SWCLK_BOOT0", 37: "",
        38: "FDCAN1_RX", 39: "FDCAN1_TX", 40: "", 41: "", 42: "",
        43: "", 44: "LED_ALERT", 45: "I2C1_SCL", 46: "I2C1_SDA", 47: "LED_ALARM", 48: "LED_FAULT",
    }
    parts.append(Part(
        ref="U2", val="STM32G0B1CBT6", fp_name="LQFP-48_7x7mm_P0.5mm",
        mpn="STM32G0B1CBT6", mfr="ST", block="F_MCU_Comms", x=92.5, y=60.5,
        body_w=9.8, body_h=9.8, courtyard_pad=0.35,
        pads=pads_lqfp48(mcu_nets),
        desc="Supervisor MCU (64MHz M0+, 128KB, 144KB RAM, 2x FDCAN, 3x I2C; GP non-N pkg!)"
    ))
    parts.append(Part(
        ref="U8", val="TCAN332GDR", fp_name="SOIC-8_P1.27mm",
        mpn="TCAN332GDR", mfr="TI", block="F_MCU_Comms", x=84.5, y=73.5,
        body_w=6.8, body_h=5.2, courtyard_pad=0.35,
        pads=pads_soic8_epad({1: "FDCAN1_TX", 2: "GND", 3: "+3V3", 4: "FDCAN1_RX", 5: "", 6: "CANL", 7: "CANH", 8: ""}, epad_net=None),
        desc="3.3V CAN FD transceiver (5 Mbps, SOIC-8) for smart BMS comms"
    ))
    mcu_pass = [
        ("C21", "100nF_16V", "C_0603", "CL10B104KB8NNNC",  86.0, 56.5, 90, ("+3V3", "GND"), "MCU VDD decoupling"),
        ("C22", "4.7uF_10V", "C_0603", "CL10A475KP8NNNC",  86.0, 60.5, 90, ("+3V3", "GND"), "MCU VDD bulk"),
        ("FB1", "600R_100M", "L_0603", "BLM18PG601SN1D",   86.0, 53.0, 0, ("+3V3", "+3V3_A"), "VDDA/VREF+ ferrite"),
        ("C23", "100nF_16V", "C_0603", "CL10B104KB8NNNC",  83.0, 53.0, 90, ("+3V3_A", "GND"), "VREF+ decoupling"),
        ("R41", "4.7k",      "R_0603", "RC0603FR-074K7L",  91.0, 51.0, 0, ("+3V3", "I2C1_SCL"), "I2C1 SCL pull-up"),
        ("R42", "4.7k",      "R_0603", "RC0603FR-074K7L",  94.5, 51.0, 0, ("+3V3", "I2C1_SDA"), "I2C1 SDA pull-up"),
        ("R43", "100k_1%",   "R_0603", "RC0603FR-07100KL", 92.0, 68.5, 0, ("VBAT_BUS", "ADC_VBAT"), "VBAT ADC divider top"),
        ("R44", "10k_1%",    "R_0603", "RC0603FR-0710KL",  92.0, 70.6, 0, ("ADC_VBAT", "GND"), "VBAT ADC divider bot"),
        ("R45", "150k_1%",   "R_0603", "RC0603FR-07150KL", 96.5, 68.5, 0, ("VAC_BUS", "ADC_VPV"), "VPV ADC divider top"),
        ("R46", "10k_1%",    "R_0603", "RC0603FR-0710KL",  96.5, 70.6, 0, ("ADC_VPV", "GND"), "VPV ADC divider bot"),
        ("R47", "10k_1%",    "R_0603", "RC0603FR-0710KL",  89.0, 53.5, 0, ("+3V3", "ADC_NTC_PCB"), "Board NTC pull-up"),
        ("TH2", "10k_NTC",   "R_0603", "NCP18XH103F03RB",  92.5, 53.5, 0, ("ADC_NTC_PCB", "GND"), "PCB thermal derate NTC"),
        ("R48", "120R_1%",   "R_0603", "RC0603FR-07120RL", 90.0, 74.5, 0, ("CANH", "CANL"), "CAN 120R termination (DNP opt)"),
        ("C24", "100nF_16V", "C_0603", "CL10B104KB8NNNC",  84.5, 69.0, 0, ("+3V3", "GND"), "TCAN332G bypass"),
        ("C25", "100nF_16V", "C_0603", "CL10B104KB8NNNC",  88.0, 68.6, 0, ("NRST", "GND"), "NRST filter cap"),
        ("R49", "10k",       "R_0603", "RC0603FR-0710KL",  88.0, 66.8, 0, ("+3V3", "NRST"), "NRST pull-up"),
        ("R50", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 49.0, 0, ("LED_PV", "LED_PV_A"), "LED PV resistor"),
        ("R51", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 51.5, 0, ("LED_BAT", "LED_BAT_A"), "LED BAT resistor"),
        ("R52", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 54.0, 0, ("LED_LOAD", "LED_LOAD_A"), "LED LOAD resistor"),
        ("LED1", "GREEN",    "LED_0603", "KT-0603G",       104.8, 49.0, 0, ("LED_PV_A", "GND"), "CHG/PV charging status LED"),
        ("LED2", "BLUE",     "LED_0603", "KT-0603B",       104.8, 51.5, 0, ("LED_BAT_A", "GND"), "BAT/OK status LED"),
        ("LED3", "AMBER",    "LED_0603", "KT-0603Y",       104.8, 54.0, 0, ("LED_LOAD_A", "GND"), "LOAD status LED"),
        ("R53", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 56.5, 0, ("LED_ALERT", "LED_ALERT_A"), "LED ALERT resistor"),
        ("R54", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 59.0, 0, ("LED_ALARM", "LED_ALARM_A"), "LED ALARM resistor"),
        ("R55", "1k",        "R_0603", "RC0603FR-071KL",   101.0, 61.5, 0, ("LED_FAULT", "LED_FAULT_A"), "LED FAULT resistor"),
        ("LED4", "YELLOW",   "LED_0603", "KT-0603Y",       104.8, 56.5, 0, ("LED_ALERT_A", "GND"), "ALERT status LED (PB5: derate/shed/warn)"),
        ("LED5", "ORANGE",   "LED_0603", "KT-0603O",       104.8, 59.0, 0, ("LED_ALARM_A", "GND"), "ALARM status LED (PB8: LVD/temp/OV warn)"),
        ("LED6", "RED",      "LED_0603", "KT-0603R",       104.8, 61.5, 0, ("LED_FAULT_A", "GND"), "FAULT status LED (PB9: SCP/OCP/thermal/I2C)"),
    ]
    for ref, val, fp, mpn, px, py, rot, nets, desc in mcu_pass:
        parts.append(Part(ref, val, fp, mpn, "Various", "F_MCU_Comms", px, py, rot, "F.Cu", 2.5, 1.2, 0.22, pads_0603(nets[0], nets[1]), desc=desc))

    # Headers cleanly lined along right & bottom edges (clear of H3/H4!)
    parts.append(Part("J4", "SWD_5P", "PinHeader_1x05_P2.54mm", "HDR-1X5", "Generic", "F_MCU_Comms", 110.5, 63.0, 0, "F.Cu", 2.8, 12.8, 0.35,
                      pads=pads_hdr_1xN(5, ["+3V3", "SWDIO", "GND", "SWCLK_BOOT0", "NRST"]), desc="SWD debug header"))
    parts.append(Part("J5", "UART1_4P", "PinHeader_1x04_P2.54mm", "HDR-1X4", "Generic", "F_MCU_Comms", 104.0, 74.5, 0, "F.Cu", 2.8, 10.3, 0.35,
                      pads=pads_hdr_1xN(4, ["+3V3", "UART1_TX", "UART1_RX", "GND"]), desc="USART1 telemetry / CLI header"))
    parts.append(Part("J6", "CAN_3P", "PinHeader_1x03_P2.54mm", "HDR-1X3", "Generic", "F_MCU_Comms", 85.0, 96.0, 90, "F.Cu", 2.8, 7.8, 0.35,
                      pads=pads_hdr_1xN(3, ["CANH", "CANL", "GND"]), desc="FDCAN1 header (smart LiFePO4 BMS)"))
    parts.append(Part("J7", "I2C_OLED_4P", "PinHeader_1x04_P2.54mm", "HDR-1X4", "Generic", "F_MCU_Comms", 67.5, 96.0, 90, "F.Cu", 2.8, 10.3, 0.35,
                      pads=pads_hdr_1xN(4, ["+3V3", "GND", "I2C1_SCL", "I2C1_SDA"]), desc="I2C1 OLED / sensor expansion header"))
    parts.append(Part("J8", "NTC_BAT_2P", "PinHeader_1x02_P2.54mm", "HDR-1X2", "Generic", "B_MPPT_Charger", 53.0, 96.0, 90, "F.Cu", 2.8, 5.4, 0.35,
                      pads=pads_hdr_1xN(2, ["BQ_TS", "PGND"]), desc="External 10k NTC probe strapped to 8S LiFePO4 pack"))

    # ---- Block D3: Dedicated 24.80V (<=26.0V MAX!) 10A Regulated Output Buck (LM5145RGYR) ----
    add_lm5145_24v8_stage(parts, 11.5, 84.5, in_net="VBAT_BUS", out_net="VLOAD_24V", block="D3_OutReg_24V8")

    # ---- Single-Point Star-Ground Tie (In1.Cu GND <-> B.Cu PGND via 0R 1206 jumper) ----
    parts.append(Part("R_NT1", "0R_1206_STAR", "R_1206_StarTie", "RC1206JR-070RL", "Yageo", "E_Aux_Power", 51.0, 45.0, 0, "F.Cu", 4.6, 2.2, 0.25,
                      pads=[PadDef("1", -1.5, 0.0, 1.2, 1.8, shape="roundrect", net="GND"),
                            PadDef("2", +1.5, 0.0, 1.2, 1.8, shape="roundrect", net="PGND")],
                      extra_vias=[(-3.0, 0.0, "GND", 0.7, 0.35), (+3.0, 0.0, "PGND", 0.7, 0.35)],
                      desc="Single-point star-ground tie linking In1.Cu GND and B.Cu PGND"))

    return parts


def check_drc(parts: List[Part]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Courtyard overlap check
    for i in range(len(parts)):
        a = parts[i]
        ax0, ay0, ax1, ay1 = a.courtyard_bbox()
        # Edge bounds
        if not a.allow_edge:
            if ax0 < 0.8 or ay0 < 0.8 or ax1 > BOARD_W - 0.8 or ay1 > BOARD_H - 0.8:
                errors.append(f"EDGE: {a.ref} bbox ({ax0:.1f},{ay0:.1f})-({ax1:.1f},{ay1:.1f}) too close to edge ({BOARD_W}x{BOARD_H})")
        for j in range(i + 1, len(parts)):
            b = parts[j]
            bx0, by0, bx1, by1 = b.courtyard_bbox()
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                # Ignore zero-area edge touch
                ox = min(ax1, bx1) - max(ax0, bx0)
                oy = min(ay1, by1) - max(ay0, by0)
                if ox > 0.05 and oy > 0.05:
                    errors.append(f"OVERLAP: {a.ref} <-> {b.ref} ({ox:.2f} x {oy:.2f} mm)")

    # 2. Net connectivity check
    net_map: Dict[str, List[str]] = {}
    for p in parts:
        for pd in p.pads:
            if pd.net:
                net_map.setdefault(pd.net, []).append(f"{p.ref}.{pd.num}")
    for net, refs in sorted(net_map.items()):
        if len(refs) < 2:
            warnings.append(f"SINGLE-PIN NET: {net} -> {refs}")

    return errors, warnings


# --- KiCad 8 Copper Routing Definitions (clean, wide power tracks + inner bus/signal routes) ---

def build_tracks_and_vias(parts: List[Part]):
    by_ref = {p.ref: p for p in parts}

    def pad_xy(ref: str, num: str) -> Tuple[float, float]:
        p = by_ref[ref]
        for pd in p.pads:
            if pd.num == num:
                return p.world_pad(pd)
        raise KeyError(f"{ref}.{num}")

    tracks = []  # (x1,y1,x2,y2,w,layer,net)
    vias = []    # (x,y,size,drill,net)

    def seg(pts: List[Tuple[float, float]], w: float, layer: str, net: str):
        for i in range(len(pts) - 1):
            tracks.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, layer, net))

    # Component thermal/stitching vias
    for p in parts:
        for dx, dy, vnet, sz, dr in p.extra_vias:
            rad = math.radians(-p.rot)
            vx = p.x + dx * math.cos(rad) - dy * math.sin(rad)
            vy = p.y + dx * math.sin(rad) + dy * math.cos(rad)
            vias.append((vx, vy, sz, dr, vnet))

    # High-current Power F.Cu tracks (10-15A continuous on 2 oz outer copper)
    seg([pad_xy("J1", "1"), pad_xy("F1", "1")], 3.6, "F.Cu", "PV_RAW")
    seg([pad_xy("F1", "2"), (39.5, 21.0), pad_xy("D1", "1")], 3.4, "F.Cu", "PV_FUSED")
    seg([(39.5, 21.0), (43.5, 21.0), pad_xy("Q1", "1")], 3.4, "F.Cu", "PV_FUSED")
    seg([pad_xy("Q1", "5"), pad_xy("R1", "1")], 3.6, "F.Cu", "VAC_PRE")
    seg([pad_xy("R1", "2"), (63.0, 15.0), (63.0, 9.5), (69.5, 9.5), pad_xy("Q2", "5")], 3.6, "F.Cu", "VAC_BUS")
    seg([(52.5 - 2.5, 28.0), (59.5, 28.0), (59.5, 15.0)], 2.8, "F.Cu", "VAC_BUS")
    seg([pad_xy("Q2", "2"), (69.5, 18.0), pad_xy("Q3", "5")], 3.8, "F.Cu", "SW1")
    seg([(69.5, 18.0), pad_xy("L1", "1")], 4.0, "F.Cu", "SW1")
    seg([pad_xy("L1", "2"), (95.5, 18.0), pad_xy("Q4", "5")], 4.0, "F.Cu", "SW2")
    seg([(95.5, 18.0), pad_xy("Q5", "2")], 3.8, "F.Cu", "SW2")
    seg([pad_xy("Q5", "5"), (102.5, 12.5), (104.5, 12.5), pad_xy("R2", "1")], 3.6, "F.Cu", "VBAT_PRE")
    seg([pad_xy("R2", "2"), (104.5, 31.0), pad_xy("C_E2", "1")], 3.6, "F.Cu", "VBAT_BUS")

    # VBAT_BUS distribution on B.Cu heavy copper (connects Battery J2/F2 -> C_E2, Q6, D2, D_OR2)
    seg([pad_xy("J2", "1"), pad_xy("F2", "1")], 3.8, "F.Cu", "BAT_RAW")
    seg([pad_xy("F2", "2"), pad_xy("D2", "1")], 3.8, "F.Cu", "VBAT_BUS")
    vias.append((39.5, 42.0, 1.0, 0.5, "VBAT_BUS"))
    vias.append((102.0, 35.0, 1.0, 0.5, "VBAT_BUS"))
    vias.append((36.5, 58.0, 1.0, 0.5, "VBAT_BUS"))
    vias.append((76.8, 48.0, 0.9, 0.45, "VBAT_BUS"))
    seg([pad_xy("D2", "1"), (39.5, 42.0)], 3.2, "F.Cu", "VBAT_BUS")
    seg([(39.5, 42.0), (102.0, 42.0), (102.0, 35.0)], 3.6, "B.Cu", "VBAT_BUS")
    seg([(39.5, 42.0), (36.5, 42.0), (36.5, 58.0)], 3.4, "B.Cu", "VBAT_BUS")
    seg([(36.5, 58.0), pad_xy("Q6", "5")], 3.2, "F.Cu", "VBAT_BUS")
    seg([(76.8, 42.0), (76.8, 48.0)], 1.2, "B.Cu", "VBAT_BUS")

    # Load output path
    seg([pad_xy("Q6", "2"), pad_xy("R19", "2")], 3.6, "F.Cu", "LOAD_SW_OUT")
    seg([pad_xy("R19", "1"), (16.5, 64.0), pad_xy("J3", "1")], 3.6, "F.Cu", "VLOAD_OUT")
    seg([pad_xy("R19", "1"), (22.2, 69.5), pad_xy("D_FW", "1")], 2.5, "F.Cu", "VLOAD_OUT")

    # Aux VIN_OR bus
    seg([pad_xy("D_OR1", "1"), pad_xy("C16", "1"), pad_xy("D_OR2", "1")], 1.2, "F.Cu", "VIN_OR")
    seg([pad_xy("C16", "1"), (66.0, 58.0), (59.8, 58.0), pad_xy("U5", "2")], 0.8, "F.Cu", "VIN_OR")
    seg([pad_xy("C16", "1"), (70.5, 58.0), (71.8, 58.0), pad_xy("U6", "2")], 0.8, "F.Cu", "VIN_OR")
    vias.append((59.2, 48.0, 0.8, 0.4, "VAC_BUS"))
    seg([(59.2, 48.0), (59.2, 15.0)], 1.0, "In2.Cu", "VAC_BUS")

    # +3V3 rail (In2.Cu spine)
    seg([pad_xy("U5", "5"), pad_xy("L2", "1")], 1.0, "F.Cu", "U5_SW")
    seg([pad_xy("L2", "2"), pad_xy("C18", "1")], 1.2, "F.Cu", "+3V3")
    vias.append((65.0, 74.8, 0.8, 0.4, "+3V3"))
    vias.append((86.0, 55.2, 0.8, 0.4, "+3V3"))
    vias.append((108.0, 62.0, 0.7, 0.35, "+3V3"))
    seg([(65.0, 74.8), (83.0, 74.8), (83.0, 55.2), (86.0, 55.2)], 0.7, "In2.Cu", "+3V3")
    seg([(86.0, 55.2), (108.0, 55.2), (108.0, 62.0)], 0.6, "In2.Cu", "+3V3")

    # +10V_DRV rail (In2.Cu from L3 -> U1.21)
    seg([pad_xy("U6", "5"), pad_xy("L3", "1")], 1.0, "F.Cu", "U6_SW")
    seg([pad_xy("L3", "2"), pad_xy("C20", "1")], 1.0, "F.Cu", "+10V_DRV")
    vias.append((77.0, 74.8, 0.7, 0.35, "+10V_DRV"))
    vias.append((87.5, 37.5, 0.7, 0.35, "+10V_DRV"))
    seg([(77.0, 74.8), (77.0, 44.0), (87.5, 44.0), (87.5, 37.5)], 0.6, "In2.Cu", "+10V_DRV")

    # I2C1 bus (In2.Cu cleanly linking U1, U2, U7, J7)
    seg([pad_xy("U2", "45"), (91.0, 51.0)], 0.25, "F.Cu", "I2C1_SCL")
    seg([pad_xy("U2", "46"), (94.5, 51.0)], 0.25, "F.Cu", "I2C1_SDA")
    vias.append((80.0, 33.2, 0.55, 0.3, "I2C1_SCL"))
    vias.append((78.5, 33.7, 0.55, 0.3, "I2C1_SDA"))
    vias.append((91.0, 49.5, 0.55, 0.3, "I2C1_SCL"))
    vias.append((94.5, 49.5, 0.55, 0.3, "I2C1_SDA"))
    seg([(91.0, 49.5), (80.0, 49.5), (80.0, 33.2)], 0.25, "In2.Cu", "I2C1_SCL")
    seg([(94.5, 49.5), (78.5, 49.5), (78.5, 33.7)], 0.25, "In2.Cu", "I2C1_SDA")

    # GND plane stitching vias around board perimeter & power grounds
    stitch_pts = [
        (18, 12), (18, 33), (18, 56), (18, 78),
        (34, 10), (34, 34), (34, 54), (34, 80),
        (60, 41), (66, 26), (76, 46), (88, 46),
        (98, 46), (110, 46), (110, 12), (110, 78),
        (45, 78), (60, 79), (75, 79), (98, 82),
    ]
    for sx, sy in stitch_pts:
        vias.append((sx, sy, 0.7, 0.35, "GND"))

    # Tie PGND and GND at single star point under U1/C_E1 power return
    vias.append((74.0, 44.5, 0.9, 0.45, "PGND"))
    seg([(74.0, 44.5), (74.0, 46.5)], 1.2, "B.Cu", "GND")

    # Gate drive routes (short on F.Cu)
    seg([pad_xy("U1", "19"), pad_xy("RG1", "1")], 0.4, "F.Cu", "HIDRV1")
    seg([pad_xy("RG1", "2"), pad_xy("Q2", "4")], 0.4, "F.Cu", "HG1_G")
    seg([pad_xy("U1", "28"), pad_xy("RG2", "1")], 0.4, "F.Cu", "LODRV1")
    seg([pad_xy("RG2", "2"), pad_xy("Q3", "4")], 0.4, "F.Cu", "LG1_G")
    seg([pad_xy("U1", "26"), pad_xy("RG3", "1")], 0.4, "F.Cu", "LODRV2")
    seg([pad_xy("RG3", "2"), pad_xy("Q4", "4")], 0.4, "F.Cu", "LG2_G")
    seg([pad_xy("U1", "24"), pad_xy("RG4", "1")], 0.4, "F.Cu", "HIDRV2")
    seg([pad_xy("RG4", "2"), pad_xy("Q5", "4")], 0.4, "F.Cu", "HG2_G")

    # Kelvin sense pairs (differential, narrow 0.2mm)
    seg([pad_xy("R1", "1"), (54.5, 19.0), (54.5, 32.0), pad_xy("R11", "1")], 0.2, "In2.Cu", "VAC_PRE")
    seg([pad_xy("R1", "2"), (59.5, 19.0), (59.5, 34.2), pad_xy("R12", "1")], 0.2, "In2.Cu", "VAC_BUS")
    seg([pad_xy("R19", "2"), (30.0, 51.0), pad_xy("R28", "1")], 0.2, "In2.Cu", "LOAD_SW_OUT")
    seg([pad_xy("R19", "1"), (28.0, 53.2), pad_xy("R29", "1")], 0.2, "In2.Cu", "VLOAD_OUT")

    return tracks, vias


# --- Writers ---

def write_kicad_pro():
    pro = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {"board_outline_line_width": 0.15, "copper_line_width": 0.2, "copper_text_size_h": 1.2, "copper_text_size_v": 1.2},
                "rules": {"min_clearance": 0.15, "min_copper_edge_clearance": 0.5, "min_track_width": 0.15, "min_via_annular_width": 0.125, "min_via_diameter": 0.5},
            },
        },
        "meta": {"filename": "stm32_solar_pmb.kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_width": 0.2, "name": "Default", "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3},
                {"clearance": 0.5, "name": "HV_Power_10A", "track_width": 3.2, "via_diameter": 0.9, "via_drill": 0.45},
                {"clearance": 0.5, "name": "HV_Power_15A", "track_width": 4.0, "via_diameter": 1.0, "via_drill": 0.5},
                {"clearance": 0.25, "name": "Kelvin_Sense", "track_width": 0.2, "via_diameter": 0.55, "via_drill": 0.3},
            ],
            "netclass_assignments": {
                "PV_RAW": "HV_Power_15A", "PV_FUSED": "HV_Power_15A", "VAC_PRE": "HV_Power_15A",
                "VAC_BUS": "HV_Power_15A", "SW1": "HV_Power_15A", "SW2": "HV_Power_15A",
                "VBAT_PRE": "HV_Power_10A", "VBAT_BUS": "HV_Power_10A", "BAT_RAW": "HV_Power_10A",
                "LOAD_SW_OUT": "HV_Power_10A", "VLOAD_OUT": "HV_Power_10A",
                "BQ_ACP": "Kelvin_Sense", "BQ_ACN": "Kelvin_Sense",
                "BQ_SRP": "Kelvin_Sense", "BQ_SRN": "Kelvin_Sense",
                "INA_INP": "Kelvin_Sense", "INA_INM": "Kelvin_Sense",
            },
        },
        "schematic": {"drawing": {"default_line_thickness": 6.0, "default_text_size": 50.0}},
    }
    with open(os.path.join(OUT_DIR, "stm32_solar_pmb.kicad_pro"), "w") as f:
        json.dump(pro, f, indent=2)


def rounded_rect_outline(w: float, h: float, r: float) -> List[str]:
    # Edge.Cuts segments + arcs (KiCad 8 gr_line / gr_arc)
    segs = [
        ((r, 0), (w - r, 0)),
        ((w, r), (w, h - r)),
        ((w - r, h), (r, h)),
        ((0, h - r), (0, r)),
    ]
    arcs = [
        # (start, mid, end)
        ((w - r, 0), (w - r + r * 0.7071, r - r * 0.7071), (w, r)),
        ((w, h - r), (w - r + r * 0.7071, h - r + r * 0.7071), (w - r, h)),
        ((r, h), (r - r * 0.7071, h - r + r * 0.7071), (0, h - r)),
        ((0, r), (r - r * 0.7071, r - r * 0.7071), (r, 0)),
    ]
    out = []
    for (x1, y1), (x2, y2) in segs:
        out.append(f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{next_uid("ec")}"))')
    for (sx, sy), (mx, my), (ex, ey) in arcs:
        out.append(f'  (gr_arc (start {sx:.3f} {sy:.3f}) (mid {mx:.3f} {my:.3f}) (end {ex:.3f} {ey:.3f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{next_uid("ea")}"))')
    return out


def write_kicad_pcb(parts: List[Part], tracks, vias):
    nets = sorted({pd.net for p in parts for pd in p.pads if pd.net} | {"GND", "PGND"})
    net_id = {"": 0}
    for idx, n in enumerate(nets, 1):
        net_id[n] = idx

    lines = [
        '(kicad_pcb',
        '  (version 20240108)',
        '  (generator "build_pcb.py")',
        '  (generator_version "8.0")',
        '  (general (thickness 1.6) (legacy_teardrops no))',
        '  (paper "A4")',
        '  (title_block',
        '    (title "STM32G0B1 8S LiFePO4 Solar MPPT Power Management Board")',
        '    (date "2026-12-29")',
        '    (rev "1.0")',
        '    (comment 1 "PV: 18-36V Voc (MAX 40V cold), 100-250W | BAT: 8S LiFePO4 25.6V (28.8V CV)")',
        '    (comment 2 "LOAD: 20-29.2V 10A Smart High-Side | Stackup: 4L 2oz/1oz/1oz/2oz FR-4")',
        '  )',
        '  (layers',
        '    (0 "F.Cu" signal)',
        '    (1 "In1.Cu" power "GND_PLANE")',
        '    (2 "In2.Cu" signal "AUX_SIG")',
        '    (31 "B.Cu" signal)',
        '    (32 "B.Adhes" user "B.Adhesive")',
        '    (33 "F.Adhes" user "F.Adhesive")',
        '    (34 "B.Paste" user)',
        '    (35 "F.Paste" user)',
        '    (36 "B.SilkS" user "B.Silkscreen")',
        '    (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user)',
        '    (39 "F.Mask" user)',
        '    (44 "Edge.Cuts" user)',
        '    (46 "B.CrtYd" user "B.Courtyard")',
        '    (47 "F.CrtYd" user "F.Courtyard")',
        '    (48 "B.Fab" user)',
        '    (49 "F.Fab" user)',
        '  )',
        '  (setup',
        '    (stackup',
        '      (layer "F.SilkS" (type "Top Silk Screen"))',
        '      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.015))',
        '      (layer "F.Cu" (type "copper") (thickness 0.070))',
        '      (layer "dielectric 1" (type "prepreg") (thickness 0.21) (material "FR4") (epsilon_r 4.5))',
        '      (layer "In1.Cu" (type "copper") (thickness 0.035))',
        '      (layer "dielectric 2" (type "core") (thickness 1.00) (material "FR4") (epsilon_r 4.5))',
        '      (layer "In2.Cu" (type "copper") (thickness 0.035))',
        '      (layer "dielectric 3" (type "prepreg") (thickness 0.21) (material "FR4") (epsilon_r 4.5))',
        '      (layer "B.Cu" (type "copper") (thickness 0.070))',
        '      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.015))',
        '      (layer "B.SilkS" (type "Bottom Silk Screen"))',
        '      (copper_finish "ENIG")',
        '    )',
        '    (pad_to_mask_clearance 0.05)',
        '    (pcbplotparams (layerselection 0x00010fc_ffffffff) (plot_on_all_layers_selection 0x0000000_00000000))',
        '  )',
        '  (net 0 "")',
    ]
    for n in nets:
        lines.append(f'  (net {net_id[n]} "{n}")')

    # Footprints
    for p in parts:
        attr = "smd" if all(pd.ptype == "smd" for pd in p.pads) else "through_hole"
        dnp_str = " dnp" if p.dnp else ""
        lines.append(f'  (footprint "STM32_PMB:{p.fp_name}" (layer "{p.layer}") (uuid "{next_uid("fp")}")')
        lines.append(f'    (at {p.x:.3f} {p.y:.3f} {p.rot:.1f})')
        lines.append(f'    (property "Reference" "{p.ref}" (at 0 {-p.body_h/2 - 0.9:.2f} 0) (layer "F.SilkS") (uuid "{next_uid("pr")}") (effects (font (size 0.85 0.85) (thickness 0.14))))')
        lines.append(f'    (property "Value" "{p.val}" (at 0 {p.body_h/2 + 0.9:.2f} 0) (layer "F.Fab") (uuid "{next_uid("pv")}") (effects (font (size 0.7 0.7) (thickness 0.12))))')
        lines.append(f'    (property "MPN" "{p.mpn}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{next_uid("pm")}") (effects (font (size 0.6 0.6))))')
        lines.append(f'    (attr {attr}{dnp_str})')
        hw, hh = p.body_w / 2, p.body_h / 2
        lines.append(f'    (fp_rect (start {-hw:.2f} {-hh:.2f}) (end {hw:.2f} {hh:.2f}) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab") (uuid "{next_uid("fb")}"))')
        cw, ch = hw + p.courtyard_pad, hh + p.courtyard_pad
        lines.append(f'    (fp_rect (start {-cw:.2f} {-ch:.2f}) (end {cw:.2f} {ch:.2f}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (uuid "{next_uid("cy")}"))')
        # Silkscreen outline corners + pin-1 dot
        lines.append(f'    (fp_rect (start {-hw:.2f} {-hh:.2f}) (end {hw:.2f} {hh:.2f}) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") (uuid "{next_uid("sk")}"))')
        if len(p.pads) >= 4:
            p1 = p.pads[0]
            lines.append(f'    (fp_circle (center {p1.x:.2f} {p1.y - max(p1.h,0.8):.2f}) (end {p1.x + 0.25:.2f} {p1.y - max(p1.h,0.8):.2f}) (stroke (width 0.2) (type solid)) (fill solid) (layer "F.SilkS") (uuid "{next_uid("p1")}"))')
        for pd in p.pads:
            dr = f' (drill {pd.drill:.3f})' if pd.drill > 0 else ""
            rr = f' (roundrect_rratio {pd.rratio:.2f})' if pd.shape == "roundrect" else ""
            nt = f' (net {net_id[pd.net]} "{pd.net}")' if pd.net else ""
            lines.append(f'    (pad "{pd.num}" {pd.ptype} {pd.shape} (at {pd.x:.3f} {pd.y:.3f} {p.rot:.1f}) (size {pd.w:.3f} {pd.h:.3f}){dr} (layers {pd.layers}){rr}{nt} (uuid "{next_uid("pd")}"))')
        lines.append('  )')

    # Board outline
    lines.extend(rounded_rect_outline(BOARD_W, BOARD_H, CORNER_R))

    # Silkscreen title & ratings
    silk_texts = [
        (58.0, 4.2, "STM32G0B1 8S LiFePO4 (25.6V) SOLAR MPPT PMB  v1.0", 1.5, 0.24),
        (24.0, 11.5, "PV IN: 24-60V Voc COLD MAX  10A", 0.9, 0.16),
        (24.0, 38.0, "BAT: 8S LiFePO4 25.6V (6/12/18/24Ah)", 0.85, 0.15),
        (24.0, 58.2, "LOAD OUT: 24.8V REG (MAX 26V) 10A", 0.85, 0.15),
        (67.5, 85.8, "I2C1/OLED", 0.85, 0.14),
        (85.0, 85.8, "FDCAN BMS", 0.85, 0.14),
        (53.0, 85.8, "BAT NTC", 0.85, 0.14),
        (110.5, 53.5, "SWD", 0.85, 0.14),
        (104.0, 82.0, "UART1", 0.85, 0.14),
    ]
    for sx, sy, txt, sz, th in silk_texts:
        lines.append(f'  (gr_text "{txt}" (at {sx:.2f} {sy:.2f} 0) (layer "F.SilkS") (uuid "{next_uid("tx")}") (effects (font (size {sz:.2f} {sz:.2f}) (thickness {th:.2f}))))')

    # Copper tracks
    for x1, y1, x2, y2, w, lyr, net in tracks:
        lines.append(f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (width {w:.3f}) (layer "{lyr}") (net {net_id[net]}) (uuid "{next_uid("sg")}"))')

    # Vias
    for vx, vy, sz, dr, net in vias:
        lines.append(f'  (via (at {vx:.3f} {vy:.3f}) (size {sz:.3f}) (drill {dr:.3f}) (layers "F.Cu" "B.Cu") (net {net_id[net]}) (uuid "{next_uid("vi")}"))')

    # Copper zones (In1.Cu unbroken GND plane + B.Cu power ground thermal pour)
    for lyr, znet in [("In1.Cu", "GND"), ("B.Cu", "PGND")]:
        lines.append(f'  (zone (net {net_id[znet]}) (net_name "{znet}") (layer "{lyr}") (uuid "{next_uid("zn")}") (name "{znet}_{lyr}")')
        lines.append('    (hatch edge 0.5)')
        lines.append('    (connect_pads (clearance 0.3))')
        lines.append('    (min_thickness 0.25)')
        lines.append('    (fill yes (thermal_gap 0.35) (thermal_bridge_width 0.45))')
        lines.append('    (polygon (pts')
        lines.append(f'      (xy 1.500 1.500) (xy {BOARD_W-1.5:.3f} 1.500) (xy {BOARD_W-1.5:.3f} {BOARD_H-1.5:.3f}) (xy 1.500 {BOARD_H-1.5:.3f})')
        lines.append('    ))')
        lines.append('  )')

    lines.append(')')
    with open(os.path.join(OUT_DIR, "stm32_solar_pmb.kicad_pcb"), "w") as f:
        f.write("\n".join(lines) + "\n")


def write_kicad_sch(parts: List[Part]):
    """
    Valid KiCad 8 schematic with functional block frames (A-F), embedded generic
    symbols for every placed part, properties (Ref, Value, Footprint, MPN), and net labels
    attached directly to every pin so net connectivity matches the PCB 1:1.
    """
    block_origin = {
        "A_PV_Input":     (20.0,  22.0),
        "B_MPPT_Charger": (118.0, 22.0),
        "B_Sync_Buck_MPPT": (118.0, 22.0),
        "C_Battery":      (20.0, 128.0),
        "D_Load":         (118.0, 128.0),
        "E_Aux_Power":    (225.0,  22.0),
        "F_MCU_Comms":    (225.0, 118.0),
        "D2_Load_CH2":    (118.0, 260.0),
        "D3_OutReg_24V8": (330.0, 260.0),
        "G_USBC_ESP32":   (225.0, 260.0),
        "G_RS485_COM":    (225.0, 260.0),
        "Mechanical":     (20.0, 180.0),
    }

    # Build lib_symbols dynamically (one clean rectangular symbol per unique Part ref-type or ref)
    lib_defs = []
    seen_sym = set()
    for p in parts:
        sym_name = f"Sym_{p.ref}"
        if sym_name in seen_sym:
            continue
        seen_sym.add(sym_name)
        left_pins = p.pads[: (len(p.pads) + 1) // 2]
        right_pins = p.pads[(len(p.pads) + 1) // 2 :]
        n_rows = max(len(left_pins), len(right_pins), 1)
        pin_pitch = 2.54
        bh = max(5.08, (n_rows + 1) * pin_pitch)
        bw = 15.24 if len(p.pads) <= 6 else 22.86
        y_top = (n_rows - 1) * pin_pitch / 2
        s = [
            f'    (symbol "STM32_PMB:{sym_name}" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)',
            f'      (property "Reference" "{p.ref[0]}" (at 0 {bh/2 + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))',
            f'      (property "Value" "{p.val}" (at 0 {-bh/2 - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))',
            f'      (symbol "{sym_name}_0_1"',
            f'        (rectangle (start {-bw/2:.2f} {bh/2:.2f}) (end {bw/2:.2f} {-bh/2:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      )',
            f'      (symbol "{sym_name}_1_1"',
        ]
        for idx, pd in enumerate(left_pins):
            py = y_top - idx * pin_pitch
            lbl = pd.net if pd.net else f"NC_{pd.num}"
            s.append(f'        (pin passive line (at {-bw/2 - 2.54:.2f} {py:.2f} 0) (length 2.54) (name "{lbl}" (effects (font (size 0.8 0.8)))) (number "{pd.num}" (effects (font (size 0.8 0.8)))))')
        for idx, pd in enumerate(right_pins):
            py = y_top - idx * pin_pitch
            lbl = pd.net if pd.net else f"NC_{pd.num}"
            s.append(f'        (pin passive line (at {bw/2 + 2.54:.2f} {py:.2f} 180) (length 2.54) (name "{lbl}" (effects (font (size 0.8 0.8)))) (number "{pd.num}" (effects (font (size 0.8 0.8)))))')
        s.append('      )')
        s.append('    )')
        lib_defs.append("\n".join(s))

    lines = [
        '(kicad_sch',
        '  (version 20231120)',
        '  (generator "build_pcb.py")',
        '  (generator_version "8.0")',
        f'  (uuid "{next_uid("sch")}")',
        '  (paper "A3")',
        '  (title_block',
        '    (title "STM32G0B1 8S LiFePO4 Solar MPPT Power Management Board")',
        '    (date "2026-12-29")',
        '    (rev "1.0")',
        '    (comment 1 "PV: 18-36V Voc (MAX 40V) | BAT: 8S LiFePO4 25.6V (28.8V CV) | LOAD: 10A")',
        '  )',
        '  (lib_symbols',
        "\n".join(lib_defs),
        '  )',
    ]

    # Block header boxes & layout
    block_titles = {
        "A_PV_Input":     "BLOCK A: SOLAR INPUT, TVS & IDEAL DIODE (LM74700-Q1)",
        "B_MPPT_Charger": "BLOCK B: 4-SWITCH BUCK-BOOST MPPT CHARGER (BQ25756)",
        "B_Sync_Buck_MPPT": "BLOCK B: 100V SYNC BUCK MPPT (UCC27211 + TIM1)",
        "C_Battery":      "BLOCK C: 8S LiFePO4 BATTERY PORT & PROTECTION",
        "D_Load":         "BLOCK D: SMART LOAD SWITCH (TPS48110-Q1) + INA228",
        "E_Aux_Power":    "BLOCK E: DIODE-OR AUX BUCKS (3.3V & 10V DRV_SUP)",
        "F_MCU_Comms":    "BLOCK F: STM32G0B1CBT6 SUPERVISOR, FDCAN & HEADERS",
        "D2_Load_CH2":    "BLOCK D2: LOAD CH2 SHEDDABLE (TPS48110-Q1 + INA228 0x41)",
        "D3_OutReg_24V8": "BLOCK D3: 24.8V REG BUCK OUTPUT STAGE (LM5145RGYR, MAX 26V)",
        "G_USBC_ESP32":   "BLOCK G: USB-C DEBUG/5V + ESP32-S3 TELEMETRY HEADER",
        "G_RS485_COM":    "BLOCK G: TRACER COM PORT (RS485 MODBUS + 5V/200mA)",
        "Mechanical":     "MECHANICAL MOUNTING HOLES",
    }
    by_block: Dict[str, List[Part]] = {}
    for p in parts:
        by_block.setdefault(p.block, []).append(p)

    for blk, bparts in by_block.items():
        ox, oy = block_origin[blk]
        lines.append(f'  (text "{block_titles[blk]}" (at {ox:.2f} {oy - 6.0:.2f} 0) (effects (font (size 1.9 1.9) bold) (justify left)) (uuid "{next_uid("bt")}"))')
        cx, cy = ox + 15.0, oy + 12.0
        col_w = 48.0
        max_col = 2
        row_h_max = 0.0
        col = 0
        for p in bparts:
            left_pins = p.pads[: (len(p.pads) + 1) // 2]
            right_pins = p.pads[(len(p.pads) + 1) // 2 :]
            n_rows = max(len(left_pins), len(right_pins), 1)
            bh = max(5.08, (n_rows + 1) * 2.54)
            bw = 15.24 if len(p.pads) <= 6 else 22.86
            y_top = (n_rows - 1) * 2.54 / 2

            # Start tall IC at a fresh row if needed
            if col > 0 and n_rows > 6:
                cx = ox + 15.0
                cy += row_h_max + 16.0
                row_h_max = 0.0
                col = 0

            lines.append(f'  (symbol (lib_id "STM32_PMB:Sym_{p.ref}") (at {cx:.2f} {cy:.2f} 0) (unit 1) (in_bom {"no" if p.dnp else "yes"}) (on_board yes) (dnp {"yes" if p.dnp else "no"}) (uuid "{next_uid("si")}")')
            lines.append(f'    (property "Reference" "{p.ref}" (at {cx:.2f} {cy - bh/2 - 2.0:.2f} 0) (effects (font (size 1.27 1.27))))')
            lines.append(f'    (property "Value" "{p.val}" (at {cx:.2f} {cy + bh/2 + 2.0:.2f} 0) (effects (font (size 1.0 1.0))))')
            lines.append(f'    (property "Footprint" "STM32_PMB:{p.fp_name}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 0.8 0.8)) hide))')
            lines.append(f'    (property "MPN" "{p.mpn}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 0.8 0.8)) hide))')
            for pd in p.pads:
                lines.append(f'    (pin "{pd.num}" (uuid "{next_uid("sp")}"))')
            lines.append('  )')

            # Attach global net labels cleanly at every pin end
            for idx, pd in enumerate(left_pins):
                if pd.net:
                    px = cx - bw / 2 - 2.54
                    py = cy - (y_top - idx * 2.54)
                    lines.append(f'  (global_label "{pd.net}" (shape passive) (at {px:.2f} {py:.2f} 180) (effects (font (size 0.8 0.8)) (justify right)) (uuid "{next_uid("gl")}"))')
            for idx, pd in enumerate(right_pins):
                if pd.net:
                    px = cx + bw / 2 + 2.54
                    py = cy - (y_top - idx * 2.54)
                    lines.append(f'  (global_label "{pd.net}" (shape passive) (at {px:.2f} {py:.2f} 0) (effects (font (size 0.8 0.8)) (justify left)) (uuid "{next_uid("gl")}"))')

            row_h_max = max(row_h_max, bh)
            col += 1
            if col >= max_col:
                col = 0
                cx = ox + 15.0
                cy += row_h_max + 10.0
                row_h_max = 0.0
            else:
                cx += col_w

    lines.append(')')
    with open(os.path.join(OUT_DIR, "stm32_solar_pmb.kicad_sch"), "w") as f:
        f.write("\n".join(lines) + "\n")


def write_bom_and_cpl(parts: List[Part]):
    # Group BOM by (val, fp_name, mpn, dnp)
    groups: Dict[Tuple[str, str, str, bool], Dict] = {}
    for p in parts:
        if p.ref.startswith("H"):
            continue
        k = (p.val, p.fp_name, p.mpn, p.dnp)
        if k not in groups:
            groups[k] = {"refs": [], "val": p.val, "fp": p.fp_name, "mpn": p.mpn, "mfr": p.mfr, "desc": p.desc, "dnp": p.dnp}
        groups[k]["refs"].append(p.ref)

    with open(os.path.join(OUT_DIR, "bom_jlcpcb.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "MPN", "Manufacturer", "Qty", "DNP", "Notes"])
        for g in sorted(groups.values(), key=lambda x: x["refs"][0]):
            w.writerow([g["val"], ",".join(g["refs"]), g["fp"], g["mpn"], g["mfr"], len(g["refs"]), "DNP" if g["dnp"] else "", g["desc"]])

    with open(os.path.join(OUT_DIR, "cpl_jlcpcb.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
        for p in parts:
            if p.ref.startswith("H") or p.dnp:
                continue
            w.writerow([p.ref, p.val, p.fp_name, f"{p.x:.3f}mm", f"{p.y:.3f}mm", f"{p.rot:.1f}", "Top" if p.layer == "F.Cu" else "Bottom"])


def write_preview_html(parts: List[Part], tracks, vias, errors, warnings):
    payload = {
        "board_w": BOARD_W,
        "board_h": BOARD_H,
        "corner_r": CORNER_R,
        "errors": errors,
        "warnings": warnings,
        "parts": [
            {
                "ref": p.ref, "val": p.val, "fp": p.fp_name, "mpn": p.mpn, "mfr": p.mfr,
                "block": p.block, "x": p.x, "y": p.y, "rot": p.rot,
                "bw": p.body_w, "bh": p.body_h, "dnp": p.dnp, "desc": p.desc,
                "pads": [
                    {"num": pd.num, "wx": p.world_pad(pd)[0], "wy": p.world_pad(pd)[1],
                     "w": pd.w, "h": pd.h, "shape": pd.shape, "ptype": pd.ptype,
                     "drill": pd.drill, "net": pd.net, "rot": p.rot}
                    for pd in p.pads
                ],
            }
            for p in parts
        ],
        "tracks": [{"x1": t[0], "y1": t[1], "x2": t[2], "y2": t[3], "w": t[4], "layer": t[5], "net": t[6]} for t in tracks],
        "vias": [{"x": v[0], "y": v[1], "sz": v[2], "dr": v[3], "net": v[4]} for v in vias],
    }

    data_json = json.dumps(payload)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>STM32 Solar PMB — PCB & BOM Preview</title>
<style>
  :root {{
    --bg: #0f141b; --panel: #161d27; --border: #283344; --text: #e6edf3;
    --muted: #8b9bb0; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; --err: #ef4444;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); display:flex; flex-direction:column; height:100vh; overflow:hidden; }}
  header {{ display:flex; align-items:center; justify-content:space-between; padding:10px 14px; background:var(--panel); border-bottom:1px solid var(--border); gap:10px; flex-wrap:wrap; }}
  .title {{ font-weight:700; font-size:14px; }}
  .sub {{ font-size:11px; color:var(--muted); }}
  .tabs {{ display:flex; gap:6px; }}
  button {{ background:#1f2a38; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:5px 10px; font-size:12px; cursor:pointer; }}
  button.active {{ background:#0ea5e9; border-color:#38bdf8; color:#06121e; font-weight:600; }}
  .bar {{ display:flex; flex-wrap:wrap; gap:10px; padding:8px 14px; background:#121821; border-bottom:1px solid var(--border); font-size:12px; align-items:center; }}
  label {{ display:flex; align-items:center; gap:5px; cursor:pointer; color:var(--muted); }}
  .sw {{ width:10px; height:10px; border-radius:2px; display:inline-block; }}
  main {{ flex:1; display:flex; min-height:0; }}
  #canvasWrap {{ flex:1; position:relative; overflow:hidden; background:#090d12; }}
  svg {{ width:100%; height:100%; display:block; user-select:none; touch-action:none; }}
  aside {{ width:270px; background:var(--panel); border-left:1px solid var(--border); padding:12px; overflow:auto; font-size:12px; }}
  .card {{ background:#10161e; border:1px solid var(--border); border-radius:8px; padding:10px; margin-bottom:10px; }}
  .card h4 {{ margin:0 0 6px; font-size:11px; text-transform:uppercase; letter-spacing:.05em; color:var(--accent); }}
  .kv {{ display:flex; justify-content:space-between; margin:3px 0; gap:8px; }}
  .kv span:first-child {{ color:var(--muted); }}
  .badge {{ display:inline-block; padding:2px 6px; border-radius:4px; font-size:11px; font-weight:600; }}
  .ok {{ background:#14532d; color:#86efac; }}
  .warn {{ background:#78350f; color:#fde68a; }}
  .err {{ background:#7f1d1d; color:#fca5a5; }}
  #bomView, #blocksView {{ flex:1; overflow:auto; padding:14px; display:none; }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th, td {{ text-align:left; padding:6px 8px; border-bottom:1px solid var(--border); }}
  th {{ position:sticky; top:0; background:var(--panel); color:var(--accent); }}
  .net-btn {{ padding:2px 6px; font-size:11px; margin:2px; background:#182230; border:1px solid #2b3a4f; color:#cbd5e1; border-radius:4px; cursor:pointer; }}
  .net-btn.sel {{ background:#facc15; color:#0a0a0a; font-weight:700; }}
  @media(max-width:720px){{ aside {{ width:100%; height:180px; border-left:0; border-top:1px solid var(--border); }} main {{ flex-direction:column; }} }}
</style>
</head>
<body>
<header>
  <div>
    <div class="title">STM32G0B1 8S LiFePO4 Solar MPPT PMB (v1.0)</div>
    <div class="sub">116 x 88 mm • 4-Layer (2 oz / 1 oz / 1 oz / 2 oz) • PV 18-36 V Voc (max 40 V) • 25.6 V LiFePO4 • 10 A Load</div>
  </div>
  <div class="tabs">
    <button class="active" onclick="showTab('pcb',this)">PCB Layout</button>
    <button onclick="showTab('blocks',this)">Blocks & Specs</button>
    <button onclick="showTab('bom',this)">BOM ({len([p for p in parts if not p.ref.startswith('H')])} parts)</button>
  </div>
</header>
<div class="bar" id="layerBar">
  <label><input type="checkbox" id="lyFCu" checked><span class="sw" style="background:#ef4444"></span>F.Cu</label>
  <label><input type="checkbox" id="lyIn1" checked><span class="sw" style="background:#1e3a5f"></span>In1 GND</label>
  <label><input type="checkbox" id="lyIn2" checked><span class="sw" style="background:#38bdf8"></span>In2 Aux/Sig</label>
  <label><input type="checkbox" id="lyBCu" checked><span class="sw" style="background:#2563eb"></span>B.Cu</label>
  <label><input type="checkbox" id="lySilk" checked><span class="sw" style="background:#f8fafc"></span>Silk</label>
  <label><input type="checkbox" id="lyCrt" checked><span class="sw" style="background:#a855f7"></span>Courtyard</label>
  <button onclick="resetView()">Reset View</button>
  <button onclick="clearNet()">Clear Net</button>
</div>
<main>
  <div id="canvasWrap"><svg id="svg" viewBox="-6 -6 128 100"></svg></div>
  <div id="blocksView"></div>
  <div id="bomView"></div>
  <aside>
    <div class="card">
      <h4>Automated Check</h4>
      <div class="kv"><span>Courtyard Overlaps</span><span class="badge { 'ok' if not errors else 'err' }">{len(errors)}</span></div>
      <div class="kv"><span>Single-Pin Nets</span><span class="badge { 'ok' if not warnings else 'warn' }">{len(warnings)}</span></div>
      <div class="kv"><span>Tracks / Vias</span><span>{len(tracks)} / {len(vias)}</span></div>
    </div>
    <div class="card" id="inspector">
      <h4>Inspector</h4>
      <div style="color:var(--muted)">Tap or hover any component or pad to inspect specs, MPN, and highlight its net.</div>
    </div>
    <div class="card">
      <h4>Highlight Power / Bus Net</h4>
      <div id="netChips"></div>
    </div>
  </aside>
</main>
<script>
const D = {data_json};
const svg = document.getElementById('svg');
const NS = "http://www.w3.org/2000/svg";
let activeNet = null;
let vb = {{x:-6, y:-6, w:128, h:100}};

function el(tag, attrs, parent=svg) {{
  const e = document.createElementNS(NS, tag);
  for (const [k,v] of Object.entries(attrs)) e.setAttribute(k, v);
  parent.appendChild(e);
  return e;
}}

function layerColor(l) {{
  return l==='F.Cu'?'#ef4444':l==='In2.Cu'?'#38bdf8':l==='B.Cu'?'#3b82f6':'#94a3b8';
}}

function renderPCB() {{
  svg.innerHTML = '';
  const show = id => document.getElementById(id).checked;
  // FR-4 substrate
  el('rect', {{x:0, y:0, width:D.board_w, height:D.board_h, rx:D.corner_r, fill:'#0d3326', stroke:'#10b981', 'stroke-width':0.25}});
  if (show('lyIn1')) {{
    el('rect', {{x:1.5, y:1.5, width:D.board_w-3, height:D.board_h-3, fill:'#0c2a42', opacity:0.55}});
  }}
  // Tracks by layer
  ['B.Cu','In2.Cu','F.Cu'].forEach(lyr => {{
    if ((lyr==='F.Cu'&&!show('lyFCu'))||(lyr==='In2.Cu'&&!show('lyIn2'))||(lyr==='B.Cu'&&!show('lyBCu'))) return;
    D.tracks.filter(t=>t.layer===lyr).forEach(t => {{
      const hi = activeNet && t.net===activeNet;
      el('line', {{x1:t.x1,y1:t.y1,x2:t.x2,y2:t.y2,stroke:hi?'#facc15':layerColor(lyr),'stroke-width':hi?Math.max(t.w,0.7):t.w,'stroke-linecap':'round',opacity:activeNet?(hi?1:0.2):0.78}});
    }});
  }});
  // Parts bodies & pads
  D.parts.forEach(p => {{
    const g = el('g', {{cursor:'pointer'}});
    g.addEventListener('click', ev => {{ ev.stopPropagation(); inspectPart(p); }});
    g.addEventListener('mouseenter', () => inspectPart(p, true));
    if (show('lyCrt')) {{
      el('rect', {{x:-p.bw/2-0.3,y:-p.bh/2-0.3,width:p.bw+0.6,height:p.bh+0.6,fill:'none',stroke:'#a855f7','stroke-width':0.08,'stroke-dasharray':'0.4,0.3',transform:`translate(${{p.x}},${{p.y}}) rotate(${{-p.rot}})`}}, g);
    }}
    if (show('lySilk')) {{
      el('rect', {{x:-p.bw/2,y:-p.bh/2,width:p.bw,height:p.bh,fill:p.dnp?'rgba(100,116,139,0.2)':'rgba(15,23,42,0.72)',stroke:p.dnp?'#64748b':'#e2e8f0','stroke-width':0.14,transform:`translate(${{p.x}},${{p.y}}) rotate(${{-p.rot}})`}}, g);
    }}
    p.pads.forEach(pd => {{
      const hi = activeNet && pd.net===activeNet;
      const fill = hi ? '#facc15' : pd.ptype==='thru_hole' ? '#eab308' : '#d4a84f';
      const op = activeNet ? (hi?1:0.25) : 0.95;
      if (pd.shape==='circle') {{
        el('circle', {{cx:pd.wx,cy:pd.wy,r:pd.w/2,fill,opacity:op}}, g);
      }} else {{
        el('rect', {{x:-pd.w/2,y:-pd.h/2,width:pd.w,height:pd.h,rx:pd.shape==='roundrect'?0.18:0,fill,opacity:op,transform:`translate(${{pd.wx}},${{pd.wy}}) rotate(${{-pd.rot}})`}}, g);
      }}
      if (pd.drill>0) el('circle', {{cx:pd.wx,cy:pd.wy,r:pd.drill/2,fill:'#090d12'}}, g);
    }});
    if (show('lySilk') && (p.bw>=3 || p.bh>=3 || ['U1','U2','U3','U4','U5','U6','U7','U8'].includes(p.ref))) {{
      const t = el('text', {{x:p.x,y:p.y+0.4,'text-anchor':'middle',fill:'#f8fafc','font-size':p.ref.length<=2?2.1:1.6,'font-weight':'700','pointer-events':'none'}}, g);
      t.textContent = p.ref;
    }}
  }});
  // Vias
  D.vias.forEach(v => {{
    const hi = activeNet && v.net===activeNet;
    el('circle', {{cx:v.x,cy:v.y,r:v.sz/2,fill:hi?'#facc15':'#cbd5e1',opacity:activeNet?(hi?1:0.25):0.85}});
    el('circle', {{cx:v.x,cy:v.y,r:v.dr/2,fill:'#090d12'}});
  }});
  // Edge silk banners
  if (show('lySilk')) {{
    const banners = [
      [58,3.8,'STM32G0B1 8S LiFePO4 SOLAR MPPT PMB v1.0',2.2],
      [27,12,'PV IN 18-36V Voc (MAX 40V)',1.6],
      [27,37,'BAT 8S LiFePO4 (28.8V CV)',1.6],
      [27,57,'LOAD OUT 10A SMART OCP',1.6],
      [110.5,52,'SWD',1.4],[104,82,'UART1',1.4],[85,86,'FDCAN',1.4],[67.5,86,'I2C/OLED',1.4],[53,86,'NTC',1.4]
    ];
    banners.forEach(([x,y,s,fs]) => {{
      const t = el('text', {{x,y,'text-anchor':'middle',fill:'#f1f5f9','font-size':fs,'font-weight':'600','pointer-events':'none'}});
      t.textContent = s;
    }});
  }}
  svg.setAttribute('viewBox', `${{vb.x}} ${{vb.y}} ${{vb.w}} ${{vb.h}}`);
}}

function inspectPart(p, soft=false) {{
  if (!soft && p.pads.some(pd=>pd.net&&pd.net!=='GND'&&pd.net!=='PGND')) {{
    // keep activeNet unless user picks chip
  }}
  document.getElementById('inspector').innerHTML = `
    <h4>${{p.ref}} — ${{p.val}}</h4>
    <div class="kv"><span>MPN</span><span>${{p.mpn}}</span></div>
    <div class="kv"><span>Package</span><span>${{p.fp}}</span></div>
    <div class="kv"><span>Pos (mm)</span><span>${{p.x.toFixed(1)}}, ${{p.y.toFixed(1)}} @ ${{p.rot}}°</span></div>
    <div class="kv"><span>Block</span><span>${{p.block}}</span></div>
    ${{p.dnp ? '<div class="badge warn" style="margin:4px 0">DNP (Optional)</div>':''}}
    <p style="color:#cbd5e1;margin:6px 0 4px">${{p.desc}}</p>
    <div style="margin-top:6px;color:var(--muted)">Pads (${{p.pads.length}}):</div>
    <div style="max-height:110px;overflow:auto;font-family:monospace;font-size:11px;line-height:1.5">
      ${{p.pads.map(pd=>`<div>Pin ${{pd.num}}: <a href="#" style="color:#38bdf8" onclick="setNet('${{pd.net}}');return false">${{pd.net||'NC'}}</a></div>`).join('')}}
    </div>`;
}}

const keyNets = ['PV_RAW','PV_FUSED','VAC_BUS','SW1','SW2','VBAT_PRE','VBAT_BUS','LOAD_SW_OUT','VLOAD_OUT','VIN_OR','+10V_DRV','+3V3','I2C1_SCL','I2C1_SDA','CANH','CANL','GND','PGND'];
const chips = document.getElementById('netChips');
keyNets.forEach(n => {{
  const b = document.createElement('button');
  b.className = 'net-btn'; b.textContent = n;
  b.onclick = () => setNet(activeNet===n ? null : n);
  chips.appendChild(b);
}});
function setNet(n) {{
  activeNet = n || null;
  document.querySelectorAll('.net-btn').forEach(b=>b.classList.toggle('sel', b.textContent===activeNet));
  renderPCB();
}}
function clearNet() {{ setNet(null); }}
function resetView() {{ vb={{x:-6,y:-6,w:128,h:100}}; renderPCB(); }}

// Pan & zoom
let drag = null;
svg.addEventListener('pointerdown', e => {{ drag={{x:e.clientX,y:e.clientY,vx:vb.x,vy:vb.y}}; svg.setPointerCapture(e.pointerId); }});
svg.addEventListener('pointermove', e => {{
  if (!drag) return;
  const r = svg.getBoundingClientRect();
  vb.x = drag.vx - (e.clientX-drag.x) * (vb.w/r.width);
  vb.y = drag.vy - (e.clientY-drag.y) * (vb.h/r.height);
  svg.setAttribute('viewBox', `${{vb.x}} ${{vb.y}} ${{vb.w}} ${{vb.h}}`);
}});
svg.addEventListener('pointerup', () => drag=null);
svg.addEventListener('wheel', e => {{
  e.preventDefault();
  const s = e.deltaY>0 ? 1.12 : 0.89;
  const cx = vb.x + vb.w/2, cy = vb.y + vb.h/2;
  vb.w = Math.min(220, Math.max(18, vb.w*s));
  vb.h = vb.w * (100/128);
  vb.x = cx - vb.w/2; vb.y = cy - vb.h/2;
  svg.setAttribute('viewBox', `${{vb.x}} ${{vb.y}} ${{vb.w}} ${{vb.h}}`);
}}, {{passive:false}});

['lyFCu','lyIn1','lyIn2','lyBCu','lySilk','lyCrt'].forEach(id => document.getElementById(id).addEventListener('change', renderPCB));

function showTab(tab, btn) {{
  document.querySelectorAll('.tabs button').forEach(b=>b.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('canvasWrap').style.display = tab==='pcb'?'block':'none';
  document.getElementById('layerBar').style.display = tab==='pcb'?'flex':'none';
  document.getElementById('blocksView').style.display = tab==='blocks'?'block':'none';
  document.getElementById('bomView').style.display = tab==='bom'?'block':'none';
}}

// Build BOM table
const bomGroups = {{}};
D.parts.filter(p=>!p.ref.startsWith('H')).forEach(p => {{
  const k = p.val+'|'+p.mpn+'|'+p.dnp;
  if (!bomGroups[k]) bomGroups[k] = {{refs:[],val:p.val,fp:p.fp,mpn:p.mpn,dnp:p.dnp,desc:p.desc}};
  bomGroups[k].refs.push(p.ref);
}});
document.getElementById('bomView').innerHTML = `<table><thead><tr><th>Refs</th><th>Qty</th><th>Value</th><th>MPN</th><th>Package</th><th>Notes</th></tr></thead><tbody>` +
  Object.values(bomGroups).sort((a,b)=>a.refs[0].localeCompare(b.refs[0])).map(g=>`<tr><td>${{g.refs.join(', ')}}</td><td>${{g.refs.length}}</td><td>${{g.val}}${{g.dnp?' (DNP)':''}}</td><td><code>${{g.mpn}}</code></td><td>${{g.fp}}</td><td>${{g.desc}}</td></tr>`).join('') + `</tbody></table>`;

// Build Blocks view
const blocks = [
  ['A — Solar Input & Ideal Diode','J1 (XT60PW-M) -> F1 (15 A 58VDC) -> D1 (SMCJ40A) -> U3 (LM74700-Q1) + Q1 (BSC040N08NS5). Protects to -65 V reverse polarity & blocks night back-feed (<0.75 µs).'],
  ['B — 4-Switch Buck-Boost MPPT','U1 (BQ25756RRVR, I2C 0x6B) + Q2–Q5 (4× 80 V 4.0 mΩ) + L1 (10 µH, Isat>=22 A) + 2× 2 mΩ 3 W shunts. Auto MPPT; 29.18 V hw ceiling, 28.8 V SW CV, 10 A charge, JEITA NTC.'],
  ['C — 8S LiFePO4 Battery Port','J2 (XT60PW-M) -> F2 (20 A 58VDC) -> D2 (SMCJ33A) -> 220 µF bulk. Pack MUST include an external 8S cell-balancing BMS.'],
  ['D — Smart High-Side Load Switch + Meter','U4 (TPS48110-Q1, DGX-19) + Q6 (+ Q6B DNP) + R19 (2 mΩ) + D_FW (SS510) + U7 (INA228, I2C 0x40, 20-bit Coulomb counter). Hardware UVLO ~19.8 V, OV ~32.7 V, IMON 15 A -> ~2.7 V.'],
  ['E — Diode-OR Aux Power','D_OR1/D_OR2 (SS310) -> U5 (LM5164, 3.3 V always-on, ~10.5 µA Iq) & U6 (LM5164, 10.0 V DRV_SUP MCU-gated). Works from Solar OR Battery.'],
  ['F — Supervisor MCU & Comms','U2 (STM32G0B1CBT6, GP non-N LQFP-48!) + U8 (TCAN332G 3.3 V CAN FD) + SWD, UART1, I2C1/OLED, CAN, and external BAT NTC headers.']
];
document.getElementById('blocksView').innerHTML = blocks.map(([t,d])=>`<div class="card"><h4>${{t}}</h4><p style="margin:0;color:#cbd5e1;line-height:1.5">${{d}}</p></div>`).join('') +
  (errors.length||warnings.length ? `<div class="card"><h4>Check Log</h4><pre style="margin:0;white-space:pre-wrap;color:#fde68a">${{D.errors.concat(D.warnings).join('\\n')}}</pre></div>` : '');

renderPCB();
</script>
</body>
</html>"""
    with open(os.path.join(OUT_DIR, "preview.html"), "w") as f:
        f.write(html)


def write_readme(errors, warnings):
    md = f"""# STM32G0B1 8S LiFePO4 Solar MPPT Power Management Board (v1.0)

**Selected Architecture (Best-Option Build):**
- **Battery:** 8S LiFePO4 (25.6 V nominal, **28.8 V normal CV** via I2C, **29.18 V** hardware FB ceiling). *External 8S cell-level balancing BMS required.*
- **Solar Input:** 18–36 V `Voc` (**strictly <= 40 V cold-weather max**), 100–250 W, 5–10 A.
- **Charger:** TI **`BQ25756RRVR`** 4-switch synchronous buck-boost MPPT (`0x6B`), 4× **`BSC040N08NS5`** (80 V, 4.0 mΩ), 10 µH shielded inductor (`Isat >= 22 A`), external switchable **10.0 V `DRV_SUP`**.
- **Load Output:** Switched battery bus (20–29.2 V, **10 A continuous**), TI **`TPS48110-Q1`** smart high-side driver + `BSC040N08NS5` (+ DNP parallel `Q6B`) + `SS510` freewheel + TI **`INA228`** 20-bit I2C Coulomb/energy counter (`0x40`).
- **Supervisor MCU:** ST **`STM32G0B1CBT6`** (standard GP **non-`N`** LQFP-48! Pin 30=`PC6`, Pin 31=`PC7`) + TI **`TCAN332GDR`** 3.3 V CAN FD transceiver for smart BMS comms.
- **PCB:** **116 × 88 mm**, 4-layer FR-4 (**2 oz outer / 1 oz inner**, ENIG), keyed `XT60PW-M` (PV/BAT) & `XT60PW-F` (Load).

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
This PCB was generated programmatically as a complete structural & routed starter layout (**automated overlap errors: {len(errors)}**, **single-pin warnings: {len(warnings)}**). **Before ordering fabrication**, open `stm32_solar_pmb.kicad_pro` in KiCad and complete:
1. **Finish remaining signal routing & run full DRC/ERC:** All high-current spines, gate drives, `In2.Cu` rails, and primary `I2C1`/Kelvin routes are placed; complete remaining low-current GPIO/ADC/header nets with KiCad's interactive router or freerouting, then refill zones (`B`).
2. **Verify exact datasheet footprints & resistor tables:**
   - `U1` (`BQ25756RRVR`): Confirm `R_FSW` (`R3 = 110k`) vs. latest TI `FSW_SYNC` resistor curve for 300 kHz, and `K_ILIM` factor for `R_AC = 2 mΩ`.
   - `U4` (`TPS48110-Q1`): Confirm exact orderable `DGX-19` footprint/pin-16 gap and verify `R26`/`R27` (`IWRN`/`ISCP`) for ~12 A warning / ~28 A fast SCP.
   - `U2` (`STM32G0B1CBT6`): Order **non-`N`** suffix so pins 30/31 are `PC6`/`PC7` (not `VDDIO2`/`VSS`).
   - `L1` (`10 µH`), `L2`/`L3` (`22 µH`): Replace `_EQ` placeholder MPNs with stocked LCSC/JLCPCB exact MPNs matching `Isat` & footprint pads.
   - `J1–J3` (`XT60PW-M/F`): Cross-check Amass PCB mechanical drawing drill sizes (`3.0 mm` power pins, `7.2 mm` pitch) and anchor slot locations.
3. **Add silkscreen polarity (`+` / `-`) check next to `J1–J3`, `C_E1`, `C_E2`, and `D1`/`D2`**, plus optional `ESD` diodes on CAN (`PESD1CAN`) and test points for `SW1`, `SW2`, `3V3`, `10V_DRV`, `VBAT`, `VAC`.
4. **First Bring-Up:** Power initially from a current-limited bench supply (24 V, 0.5 A limit) **without** battery or solar; verify `3.3 V`, `DRV_EN -> 10.0 V`, I2C ACK on `0x6B` & `0x40`, then test load switch & CV voltage ceiling (`28.8 V`) before connecting live 8S LiFePO4 cells.
"""
    with open(os.path.join(OUT_DIR, "README.md"), "w") as f:
        f.write(md)


def main():
    parts = build_parts()
    errors, warnings = check_drc(parts)
    tracks, vias = build_tracks_and_vias(parts)

    write_kicad_pro()
    write_kicad_pcb(parts, tracks, vias)
    write_kicad_sch(parts)
    write_bom_and_cpl(parts)
    write_preview_html(parts, tracks, vias, errors, warnings)
    write_readme(errors, warnings)

    # Sanity-check balanced parentheses on KiCad S-expression outputs
    for fn in ("stm32_solar_pmb.kicad_pcb", "stm32_solar_pmb.kicad_sch"):
        txt = open(os.path.join(OUT_DIR, fn)).read()
        bal = txt.count("(") - txt.count(")")
        assert bal == 0, f"Unbalanced parens in {fn}: {bal}"

    print(f"Generated {len(parts)} parts, {len(tracks)} tracks, {len(vias)} vias into {OUT_DIR}")
    print(f"Automated checks -> Overlaps/Edge Errors: {len(errors)}, Single-pin Net Warnings: {len(warnings)}")
    for e in errors:
        print("  ERR :", e)
    for w in warnings:
        print("  WARN:", w)


if __name__ == "__main__":
    main()
