#!/usr/bin/env python3
"""
Exports from the verified build_pcb.py single source of truth:
  1. schematic_full.svg                 (A3 publication-grade schematic with real symbols, pin names & net flags)
  2. gerbers/                           (IEEE/Ucamco RS-274X Gerbers + Excellon 2 drill + README + stackup)
  3. stm32_solar_pmb_gerbers_v1.0.zip   (JLCPCB-ready archive including BOM & CPL)
  4. viewer_bundle.html                 (Interactive Schematic SVG + real parsed Gerber-layer inspector)
"""

from __future__ import annotations

import html
import math
import os
import re
import sys
import zipfile
from typing import Dict, List, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import build_pcb as bp

OUT_DIR = bp.OUT_DIR
GERB_DIR = os.path.join(OUT_DIR, "gerbers")
os.makedirs(GERB_DIR, exist_ok=True)

SCALE = 1_000_000  # RS-274X 4.6 format (mm)


def fmt(mm: float) -> str:
    return f"{int(round(mm * SCALE))}"


def gy(kicad_y: float) -> float:
    """Convert KiCad Y-down coordinate to standard Gerber/Excellon Y-up coordinate."""
    return bp.BOARD_H - kicad_y


# --- Minimal crisp vector stroke font (coordinates normalized 0..1 width x 0..1 height) ---
STROKE_FONT: Dict[str, List[List[Tuple[float, float]]]] = {
    "A": [[(0, 0), (0.5, 1), (1, 0)], [(0.2, 0.35), (0.8, 0.35)]],
    "B": [[(0, 0), (0, 1), (0.7, 1), (0.9, 0.85), (0.9, 0.65), (0.7, 0.5), (0, 0.5)], [(0.7, 0.5), (0.95, 0.35), (0.95, 0.15), (0.7, 0), (0, 0)]],
    "C": [[(0.95, 0.85), (0.7, 1), (0.25, 1), (0, 0.75), (0, 0.25), (0.25, 0), (0.7, 0), (0.95, 0.15)]],
    "D": [[(0, 0), (0, 1), (0.6, 1), (0.95, 0.7), (0.95, 0.3), (0.6, 0), (0, 0)]],
    "E": [[(0.9, 1), (0, 1), (0, 0), (0.9, 0)], [(0, 0.5), (0.7, 0.5)]],
    "F": [[(0.9, 1), (0, 1), (0, 0)], [(0, 0.5), (0.7, 0.5)]],
    "G": [[(0.95, 0.85), (0.7, 1), (0.25, 1), (0, 0.75), (0, 0.25), (0.25, 0), (0.8, 0), (0.95, 0.2), (0.95, 0.45), (0.55, 0.45)]],
    "H": [[(0, 0), (0, 1)], [(0.95, 0), (0.95, 1)], [(0, 0.5), (0.95, 0.5)]],
    "I": [[(0.2, 1), (0.8, 1)], [(0.5, 1), (0.5, 0)], [(0.2, 0), (0.8, 0)]],
    "J": [[(0.85, 1), (0.85, 0.2), (0.65, 0), (0.25, 0), (0.05, 0.2)]],
    "K": [[(0, 0), (0, 1)], [(0.95, 1), (0, 0.45), (0.95, 0)]],
    "L": [[(0, 1), (0, 0), (0.9, 0)]],
    "M": [[(0, 0), (0, 1), (0.5, 0.45), (1, 1), (1, 0)]],
    "N": [[(0, 0), (0, 1), (0.95, 0), (0.95, 1)]],
    "O": [[(0.25, 1), (0.7, 1), (0.95, 0.75), (0.95, 0.25), (0.7, 0), (0.25, 0), (0, 0.25), (0, 0.75), (0.25, 1)]],
    "P": [[(0, 0), (0, 1), (0.7, 1), (0.95, 0.8), (0.95, 0.6), (0.7, 0.45), (0, 0.45)]],
    "Q": [[(0.25, 1), (0.7, 1), (0.95, 0.75), (0.95, 0.25), (0.7, 0), (0.25, 0), (0, 0.25), (0, 0.75), (0.25, 1)], [(0.55, 0.3), (1.0, -0.05)]],
    "R": [[(0, 0), (0, 1), (0.7, 1), (0.95, 0.8), (0.95, 0.6), (0.7, 0.45), (0, 0.45)], [(0.55, 0.45), (0.95, 0)]],
    "S": [[(0.9, 0.85), (0.7, 1), (0.2, 1), (0, 0.8), (0, 0.65), (0.2, 0.5), (0.75, 0.5), (0.95, 0.35), (0.95, 0.15), (0.75, 0), (0.2, 0), (0, 0.15)]],
    "T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]],
    "U": [[(0, 1), (0, 0.2), (0.25, 0), (0.7, 0), (0.95, 0.2), (0.95, 1)]],
    "V": [[(0, 1), (0.5, 0), (1, 1)]],
    "W": [[(0, 1), (0.22, 0), (0.5, 0.55), (0.78, 0), (1, 1)]],
    "X": [[(0, 1), (0.95, 0)], [(0, 0), (0.95, 1)]],
    "Y": [[(0, 1), (0.5, 0.5), (1, 1)], [(0.5, 0.5), (0.5, 0)]],
    "Z": [[(0, 1), (0.95, 1), (0, 0), (0.95, 0)]],
    "0": [[(0.25, 1), (0.7, 1), (0.95, 0.75), (0.95, 0.25), (0.7, 0), (0.25, 0), (0, 0.25), (0, 0.75), (0.25, 1)], [(0.1, 0.15), (0.85, 0.85)]],
    "1": [[(0.25, 0.8), (0.55, 1), (0.55, 0)], [(0.25, 0), (0.85, 0)]],
    "2": [[(0.05, 0.8), (0.25, 1), (0.75, 1), (0.95, 0.8), (0.95, 0.55), (0, 0), (0.95, 0)]],
    "3": [[(0.05, 0.85), (0.25, 1), (0.75, 1), (0.95, 0.8), (0.95, 0.65), (0.65, 0.5), (0.35, 0.5)], [(0.65, 0.5), (0.95, 0.35), (0.95, 0.15), (0.75, 0), (0.25, 0), (0.05, 0.15)]],
    "4": [[(0.75, 0), (0.75, 1), (0, 0.3), (1, 0.3)]],
    "5": [[(0.9, 1), (0.1, 1), (0.05, 0.55), (0.75, 0.55), (0.95, 0.35), (0.95, 0.15), (0.75, 0), (0.15, 0), (0, 0.15)]],
    "6": [[(0.85, 0.9), (0.65, 1), (0.25, 1), (0, 0.75), (0, 0.2), (0.25, 0), (0.75, 0), (0.95, 0.2), (0.95, 0.4), (0.75, 0.55), (0, 0.55)]],
    "7": [[(0, 1), (0.95, 1), (0.3, 0)]],
    "8": [[(0.25, 0.5), (0.05, 0.65), (0.05, 0.85), (0.25, 1), (0.7, 1), (0.9, 0.85), (0.9, 0.65), (0.7, 0.5), (0.25, 0.5), (0, 0.35), (0, 0.15), (0.25, 0), (0.7, 0), (0.95, 0.15), (0.95, 0.35), (0.7, 0.5)]],
    "9": [[(0.95, 0.45), (0.2, 0.45), (0, 0.65), (0, 0.85), (0.2, 1), (0.75, 1), (0.95, 0.8), (0.95, 0.2), (0.75, 0), (0.2, 0)]],
    "-": [[(0.15, 0.5), (0.85, 0.5)]],
    "+": [[(0.15, 0.5), (0.85, 0.5)], [(0.5, 0.15), (0.5, 0.85)]],
    ".": [[(0.45, 0.05), (0.55, 0.05)]],
    ":": [[(0.45, 0.7), (0.55, 0.7)], [(0.45, 0.2), (0.55, 0.2)]],
    "/": [[(0.1, 0), (0.9, 1)]],
    "(": [[(0.7, 1), (0.35, 0.7), (0.35, 0.3), (0.7, 0)]],
    ")": [[(0.3, 1), (0.65, 0.7), (0.65, 0.3), (0.3, 0)]],
    "_": [[(0, 0), (1, 0)]],
    "!": [[(0.5, 1), (0.5, 0.3)], [(0.5, 0.08), (0.5, 0.02)]],
    "<": [[(0.8, 0.85), (0.2, 0.5), (0.8, 0.15)]],
    "=": [[(0.15, 0.65), (0.85, 0.65)], [(0.15, 0.35), (0.85, 0.35)]],
    " ": [],
}


def stroke_text_paths(text: str, cx: float, cy: float, h: float) -> List[List[Tuple[float, float]]]:
    s = text.upper()
    cw = h * 0.65
    gap = h * 0.22
    total_w = len(s) * cw + max(0, len(s) - 1) * gap
    x0 = cx - total_w / 2.0
    y0 = cy - h / 2.0
    paths = []
    for idx, ch in enumerate(s):
        ox = x0 + idx * (cw + gap)
        for seg in STROKE_FONT.get(ch, []):
            paths.append([(ox + px * cw, y0 + py * h) for px, py in seg])
    return paths


def rounded_rect_poly(w: float, h: float, r: float, segs_per_corner: int = 12) -> List[Tuple[float, float]]:
    # Returned in Gerber Y-up coordinates
    pts: List[Tuple[float, float]] = []
    corners = [
        (w - r, h - r, 0, math.pi / 2),
        (r, h - r, math.pi / 2, math.pi),
        (r, r, math.pi, 3 * math.pi / 2),
        (w - r, r, 3 * math.pi / 2, 2 * math.pi),
    ]
    for ccx, ccy, a0, a1 in corners:
        for k in range(segs_per_corner + 1):
            a = a0 + (a1 - a0) * (k / segs_per_corner)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    pts.append(pts[0])
    return pts


class GerberWriter:
    def __init__(self, layer_name: str, file_func: str = ""):
        self.layer_name = layer_name
        self.file_func = file_func
        self.ap_map: Dict[Tuple, int] = {}
        self.ap_defs: List[str] = []
        self.body: List[str] = []
        self.cur_ap: int = -1
        self.cur_pol: str = "D"

    def _get_ap(self, kind: str, *dims: float) -> int:
        key = (kind,) + tuple(round(d, 4) for d in dims)
        if key not in self.ap_map:
            code = 10 + len(self.ap_map)
            self.ap_map[key] = code
            if kind == "C":
                self.ap_defs.append(f"%ADD{code}C,{key[1]:.4f}*%")
            elif kind == "R":
                self.ap_defs.append(f"%ADD{code}R,{key[1]:.4f}X{key[2]:.4f}*%")
            elif kind == "O":
                self.ap_defs.append(f"%ADD{code}O,{key[1]:.4f}X{key[2]:.4f}*%")
        return self.ap_map[key]

    def set_polarity(self, pol: str):
        if pol != self.cur_pol:
            self.cur_pol = pol
            self.body.append(f"%LP{pol}*%")

    def use_ap(self, code: int):
        if code != self.cur_ap:
            self.cur_ap = code
            self.body.append(f"D{code}*")

    def flash_circle(self, x: float, y: float, d: float):
        self.use_ap(self._get_ap("C", max(d, 0.01)))
        self.body.append(f"X{fmt(x)}Y{fmt(y)}D03*")

    def flash_rect(self, x: float, y: float, w: float, h: float):
        self.use_ap(self._get_ap("R", max(w, 0.01), max(h, 0.01)))
        self.body.append(f"X{fmt(x)}Y{fmt(y)}D03*")

    def flash_oval(self, x: float, y: float, w: float, h: float):
        self.use_ap(self._get_ap("O", max(w, 0.01), max(h, 0.01)))
        self.body.append(f"X{fmt(x)}Y{fmt(y)}D03*")

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, w: float):
        self.use_ap(self._get_ap("C", max(w, 0.01)))
        self.body.append(f"X{fmt(x1)}Y{fmt(y1)}D02*")
        self.body.append(f"X{fmt(x2)}Y{fmt(y2)}D01*")

    def draw_polyline(self, pts: List[Tuple[float, float]], w: float):
        if len(pts) < 2:
            return
        self.use_ap(self._get_ap("C", max(w, 0.01)))
        self.body.append(f"X{fmt(pts[0][0])}Y{fmt(pts[0][1])}D02*")
        for px, py in pts[1:]:
            self.body.append(f"X{fmt(px)}Y{fmt(py)}D01*")

    def fill_region(self, pts: List[Tuple[float, float]]):
        if len(pts) < 3:
            return
        self.body.append("G36*")
        self.body.append(f"X{fmt(pts[0][0])}Y{fmt(pts[0][1])}D02*")
        for px, py in pts[1:]:
            self.body.append(f"X{fmt(px)}Y{fmt(py)}D01*")
        self.body.append(f"X{fmt(pts[0][0])}Y{fmt(pts[0][1])}D01*")
        self.body.append("G37*")

    def render(self) -> str:
        lines = [
            f"G04 STM32G0B1 8S LiFePO4 Solar MPPT PMB v1.0 - {self.layer_name}*",
            "%TF.GenerationSoftware,AntiGem,export_sch_and_gerbers.py,1.0*%",
        ]
        if self.file_func:
            lines.append(f"%TF.FileFunction,{self.file_func}*%")
        lines.extend([
            "%TF.SameCoordinates,Original*%",
            "%FSLAX46Y46*%",
            "%MOMM*%",
            f"%LN{self.layer_name}*%",
            "%IPPOS*%",
            "%LPD*%",
        ])
        lines.extend(self.ap_defs)
        lines.append("G01*")
        lines.extend(self.body)
        lines.append("M02*")
        return "\n".join(lines) + "\n"


def eff_pad_size(pd: bp.PadDef, rot: float) -> Tuple[float, float]:
    r = int(round(rot)) % 360
    assert r in (0, 90, 180, 270), f"Non-orthogonal rotation {rot} not supported by axis-aligned RS-274X"
    return (pd.h, pd.w) if r in (90, 270) else (pd.w, pd.h)


def flash_pad(gw: GerberWriter, wx: float, wy: float, pd: bp.PadDef, rot: float, expand: float = 0.0):
    w, h = eff_pad_size(pd, rot)
    w += expand
    h += expand
    if pd.shape == "circle":
        gw.flash_circle(wx, wy, max(w, h))
    elif pd.shape == "oval":
        gw.flash_oval(wx, wy, w, h)
    else:
        gw.flash_rect(wx, wy, w, h)


def export_gerbers(parts: List[bp.Part], tracks, vias):
    # Remove stale files inside gerbers/
    for fn in os.listdir(GERB_DIR):
        os.remove(os.path.join(GERB_DIR, fn))

    g_fcu = GerberWriter("F_Cu", "Copper,L1,Top")
    g_in1 = GerberWriter("In1_Cu", "Copper,L2,Inr")
    g_in2 = GerberWriter("In2_Cu", "Copper,L3,Inr")
    g_bcu = GerberWriter("B_Cu", "Copper,L4,Bot")
    g_fmask = GerberWriter("F_Mask", "Soldermask,Top")
    g_bmask = GerberWriter("B_Mask", "Soldermask,Bot")
    g_fpaste = GerberWriter("F_Paste", "Paste,Top")
    g_fsilk = GerberWriter("F_SilkS", "Legend,Top")
    g_bsilk = GerberWriter("B_SilkS", "Legend,Bot")
    g_edge = GerberWriter("Edge_Cuts", "Profile,NP")

    copper_by_name = {"F.Cu": g_fcu, "In1.Cu": g_in1, "In2.Cu": g_in2, "B.Cu": g_bcu}
    STAR_XY = (74.0, 44.5)  # Single star tie point connecting GND (In1.Cu) and PGND (B.Cu)

    # 1. Board Outline (Edge.Cuts)
    g_edge.draw_polyline(rounded_rect_poly(bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, 14), 0.15)

    # 2. Inner/Bottom solid pours with real RS-274X %LPC*% anti-pad clearances
    pour_rect = [(1.5, 1.5), (bp.BOARD_W - 1.5, 1.5), (bp.BOARD_W - 1.5, bp.BOARD_H - 1.5), (1.5, bp.BOARD_H - 1.5)]
    for gw, znet in [(g_in1, "GND"), (g_bcu, "PGND")]:
        gw.set_polarity("D")
        gw.fill_region(pour_rect)
        # Clear around opposite-net THT pads, vias, and same-layer tracks
        gw.set_polarity("C")
        for p in parts:
            for pd in p.pads:
                if pd.ptype == "thru_hole" and pd.net != znet:
                    wx, wy = p.world_pad(pd)
                    flash_pad(gw, wx, gy(wy), pd, p.rot, expand=0.6)
        for vx, vy, sz, dr, vnet in vias:
            is_star = abs(vx - STAR_XY[0]) < 0.05 and abs(vy - STAR_XY[1]) < 0.05
            if vnet != znet and not is_star:
                gw.flash_circle(vx, gy(vy), sz + 0.6)
        layer_str = "In1.Cu" if gw is g_in1 else "B.Cu"
        for x1, y1, x2, y2, w, lyr, net in tracks:
            if lyr == layer_str and net != znet:
                gw.draw_line(x1, gy(y1), x2, gy(y2), w + 0.6)
        gw.set_polarity("D")

    # 3. Pads, Mask, Paste
    for p in parts:
        for pd in p.pads:
            wx, wy = p.world_pad(pd)
            gwy = gy(wy)
            if pd.ptype == "smd":
                flash_pad(g_fcu, wx, gwy, pd, p.rot, 0.0)
                flash_pad(g_fmask, wx, gwy, pd, p.rot, 0.10)
                if not p.dnp:
                    flash_pad(g_fpaste, wx, gwy, pd, p.rot, 0.0)
            else:
                for gw in (g_fcu, g_in1, g_in2, g_bcu):
                    flash_pad(gw, wx, gwy, pd, p.rot, 0.0)
                flash_pad(g_fmask, wx, gwy, pd, p.rot, 0.10)
                flash_pad(g_bmask, wx, gwy, pd, p.rot, 0.10)

    # 4. Tracks
    for x1, y1, x2, y2, w, lyr, net in tracks:
        copper_by_name[lyr].draw_line(x1, gy(y1), x2, gy(y2), w)

    # 5. Vias (all tented under solder mask per best practice)
    for vx, vy, sz, dr, net in vias:
        gvy = gy(vy)
        for gw in (g_fcu, g_in1, g_in2, g_bcu):
            gw.flash_circle(vx, gvy, sz)

    # 6. Top Silkscreen (outlines, pin-1 dots, ref designators, polarity marks, edge banners)
    for p in parts:
        if p.ref.startswith("H"):
            continue
        hw, hh = p.body_w / 2, p.body_h / 2
        if int(round(p.rot)) % 180 == 90:
            hw, hh = hh, hw
        cx, cy = p.x, gy(p.y)
        g_fsilk.draw_polyline([(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh), (cx - hw, cy - hh)], 0.12)
        if len(p.pads) >= 4:
            p1x, p1y = p.world_pad(p.pads[0])
            g_fsilk.flash_circle(p1x, gy(p1y) + 0.7, 0.45)
        if p.body_w >= 3.0 or p.body_h >= 3.0 or p.ref.startswith("U"):
            for sp in stroke_text_paths(p.ref, cx, cy, 1.05):
                g_fsilk.draw_polyline(sp, 0.15)
        # Polarity marks for connectors, electrolytics, TVS & diodes
        if p.ref in ("J1", "J2", "J3", "C_E1", "C_E2", "D1", "D2", "D_OR1", "D_OR2", "D_FW"):
            p1x, p1y = p.world_pad(p.pads[0])
            mark = "+" if p.ref in ("J1", "J2", "J3", "C_E1", "C_E2") else "K"
            for sp in stroke_text_paths(mark, p1x, gy(p1y) + (2.9 if p.ref.startswith("J") else 2.1), 1.1):
                g_fsilk.draw_polyline(sp, 0.18)

    banners = [
        (58.0, 4.0, "STM32G0B1 8S LIFEPO4 SOLAR MPPT PMB V1.0", 1.45),
        (28.0, 11.5, "PV IN 24-60V VOC MAX", 1.0),
        (28.0, 36.8, "BAT 8S LIFEPO4 (28.8V CV)", 1.0),
        (28.0, 56.8, "LOAD OUT 10A SMART OCP", 1.0),
        (110.5, 52.5, "SWD", 0.9),
        (104.0, 81.8, "UART1", 0.9),
        (85.0, 85.8, "FDCAN", 0.9),
        (67.5, 85.8, "I2C OLED", 0.9),
        (53.0, 85.8, "NTC", 0.9),
    ]
    for bx, by, txt, bh in banners:
        for sp in stroke_text_paths(txt, bx, gy(by), bh):
            g_fsilk.draw_polyline(sp, 0.16)

    # Bottom silkscreen fabrication stamp
    for sp in stroke_text_paths("4L 2OZ/1OZ/1OZ/2OZ ENIG - REV 1.0", 58.0, gy(44.0), 1.6):
        g_bsilk.draw_polyline(sp, 0.20)
    for sp in stroke_text_paths("STAR GND-PGND TIE", 74.0, gy(49.0), 1.0):
        g_bsilk.draw_polyline(sp, 0.15)

    # Write Gerber files with JLCPCB-standard Protel extensions
    file_map = {
        "stm32_solar_pmb-F_Cu.gtl": g_fcu,
        "stm32_solar_pmb-In1_Cu.g1": g_in1,
        "stm32_solar_pmb-In2_Cu.g2": g_in2,
        "stm32_solar_pmb-B_Cu.gbl": g_bcu,
        "stm32_solar_pmb-F_Mask.gts": g_fmask,
        "stm32_solar_pmb-B_Mask.gbs": g_bmask,
        "stm32_solar_pmb-F_Paste.gtp": g_fpaste,
        "stm32_solar_pmb-F_SilkS.gto": g_fsilk,
        "stm32_solar_pmb-B_SilkS.gbo": g_bsilk,
        "stm32_solar_pmb-Edge_Cuts.gm1": g_edge,
    }
    for fname, gw in file_map.items():
        with open(os.path.join(GERB_DIR, fname), "w") as f:
            f.write(gw.render())

    # 7. Excellon 2 Drill File (PTH)
    drills_by_size: Dict[float, List[Tuple[float, float]]] = {}
    for p in parts:
        for pd in p.pads:
            if pd.drill > 0:
                wx, wy = p.world_pad(pd)
                d = round(pd.drill, 3)
                drills_by_size.setdefault(d, []).append((wx, gy(wy)))
    for vx, vy, sz, dr, net in vias:
        d = round(dr, 3)
        drills_by_size.setdefault(d, []).append((vx, gy(vy)))

    sorted_sizes = sorted(drills_by_size.keys())
    drl_lines = [
        "M48",
        ";DRILL file {STM32G0B1 Solar MPPT PMB v1.0} date 2026-12-29",
        ";FORMAT={-:-/ absolute / metric / decimal}",
        ";#@! TF.FileFunction,Plated,1,4,PTH",
        "METRIC,TZ",
    ]
    for idx, d in enumerate(sorted_sizes, 1):
        drl_lines.append(f"T{idx}C{d:.3f}")
    drl_lines.extend(["%", "G90", "G05"])
    total_hits = 0
    for idx, d in enumerate(sorted_sizes, 1):
        drl_lines.append(f"T{idx}")
        for x, y in drills_by_size[d]:
            drl_lines.append(f"X{x:.3f}Y{y:.3f}")
            total_hits += 1
    drl_lines.extend(["T0", "M30"])
    with open(os.path.join(GERB_DIR, "stm32_solar_pmb-PTH.drl"), "w") as f:
        f.write("\n".join(drl_lines) + "\n")

    # 8. Stackup & Gerber README
    stackup_txt = """STM32G0B1 8S LiFePO4 Solar MPPT PMB v1.0 - PCB Fabrication Spec
================================================================
Board Dimensions : 116.0 mm x 88.0 mm (3.0 mm rounded corners)
Layers           : 4-Layer FR-4 (1.6 mm nominal thickness)
Copper Weight    : Outer 2 oz (70 um) F.Cu / B.Cu | Inner 1 oz (35 um) In1.Cu / In2.Cu
Dielectric       : Prepreg 0.21 mm | Core 1.00 mm | Prepreg 0.21 mm (Er ~4.5)
Surface Finish   : ENIG (recommended for VQFN-36, DGX-19 & 2 oz flatness)
Solder Mask      : Green (both sides), vias tented
Silkscreen       : White (both sides)
Min Track/Space  : 0.20 mm / 0.20 mm (0.50 mm clearance on HV Power nets)
Min Drill        : 0.30 mm via drill / 0.55 mm via pad
Edge Clearance   : >= 0.50 mm copper-to-edge
"""
    with open(os.path.join(GERB_DIR, "stackup_4L.txt"), "w") as f:
        f.write(stackup_txt)

    gerb_readme = f"""GERBER BUNDLE NOTICE — READ BEFORE ORDERING FABRICATION
======================================================
Generated directly from build_pcb.py (single source of truth for KiCad 8 project).
Layers included ({len(file_map) + 1} CAM files + stackup + BOM + CPL):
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
  - stm32_solar_pmb-PTH.drl       (Excellon 2 plated drills, {total_hits} hits, {len(sorted_sizes)} tools)

IMPORTANT PRE-ORDER CHECK:
  kicad-cli was not installed in the generating environment, so this bundle represents
  the STRUCTURAL & PRIMARY-ROUTED starter layout (0 courtyard overlaps, 0 single-pin nets).
  Low-current GPIO / ADC / header nets are NOT yet copper-routed in this snapshot.
  Open stm32_solar_pmb.kicad_pro in KiCad 8/9 to:
    1) Finish routing remaining low-current signal nets & run full DRC/ERC,
    2) Verify exact stocked inductor MPNs, DGX-19 pin-16 gap, XT60PW drills & R3/R26/R27 values,
    3) Re-plot final production Gerbers from KiCad before paying for fabrication.
"""
    with open(os.path.join(GERB_DIR, "GERBER_README.txt"), "w") as f:
        f.write(gerb_readme)

    # 9. Bundle into ZIP (CAM files + stackup + README + BOM + CPL)
    zip_path = os.path.join(OUT_DIR, "stm32_solar_pmb_gerbers_v1.0.zip")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in sorted(os.listdir(GERB_DIR)):
            zf.write(os.path.join(GERB_DIR, fn), arcname=fn)
        for extra in ("bom_jlcpcb.csv", "cpl_jlcpcb.csv"):
            ep = os.path.join(OUT_DIR, extra)
            if os.path.exists(ep):
                zf.write(ep, arcname=extra)

    return file_map, drills_by_size, total_hits, zip_path


# --- Publication-Grade Full Schematic SVG (A3 Landscape 1680 x 1188) ---

def net_color(net: str) -> str:
    if net in ("PV_RAW", "PV_FUSED", "VAC_PRE", "VAC_BUS", "VIN_OR"):
        return "#b91c1c"  # crimson PV/HV
    if net in ("BAT_RAW", "VBAT_PRE", "VBAT_BUS", "LOAD_SW_OUT", "VLOAD_OUT"):
        return "#c2410c"  # orange battery/load
    if net in ("+10V_DRV", "+3V3", "+3V3_A", "BQ_REGN"):
        return "#1d4ed8"  # blue logic power
    if net in ("GND", "PGND"):
        return "#334155"  # slate ground
    if "I2C" in net:
        return "#0f766e"  # teal I2C
    if "CAN" in net:
        return "#7e22ce"  # purple CAN
    if "SW1" == net or "SW2" == net or "SW" in net:
        return "#a16207"  # amber switch node
    return "#374151"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


# Pin-name lookup tables for our major ICs (verified from datasheets)
PIN_NAMES = {
    "U1": {
        1: "SCL", 2: "SDA", 3: "INT", 4: "STAT1", 5: "STAT2", 6: "PG", 7: "CE", 8: "TS",
        9: "ICHG", 10: "ILIM_HIZ", 11: "FBG", 12: "FB", 13: "SRN", 14: "SRP", 15: "NC", 16: "NC",
        17: "PGND", 18: "SW1", 19: "HIDRV1", 20: "BTST1", 21: "DRV_SUP", 22: "FSW_SYNC",
        23: "BTST2", 24: "HIDRV2", 25: "SW2", 26: "LODRV2", 27: "PGND", 28: "LODRV1",
        29: "REGN", 30: "ACN", 31: "NC", 32: "ACP", 33: "ACOV", 34: "ACUV", 35: "VAC",
        36: "PGND", 37: "EPAD",
    },
    "U2": {
        1: "PC13", 2: "PC14", 3: "PC15", 4: "VBAT", 5: "VREF+", 6: "VDD/A", 7: "VSS/A", 8: "NRST",
        9: "PF0", 10: "PF1", 11: "PA0", 12: "PA1", 13: "PA2", 14: "PA3", 15: "PA4", 16: "PA5",
        17: "PA6", 18: "PA7", 19: "PB0", 20: "PB1", 21: "PB2", 22: "PB10", 23: "PB11", 24: "PB12",
        25: "PB13", 26: "PB14", 27: "PB15", 28: "PA8", 29: "PA9/TX", 30: "PC6", 31: "PC7",
        32: "PA10/RX", 33: "PA11", 34: "PA12", 35: "PA13/DIO", 36: "PA14/CLK", 37: "PA15",
        38: "PD0/CRX", 39: "PD1/CTX", 40: "PD2", 41: "PD3", 42: "PB3", 43: "PB4", 44: "PB5",
        45: "PB6/SCL", 46: "PB7/SDA", 47: "PB8", 48: "PB9",
    },
    "U3": {1: "VCAP", 2: "GND", 3: "EN", 4: "CATHODE", 5: "GATE", 6: "ANODE"},
    "U4": {
        1: "EN/UVLO", 2: "OV", 3: "INP", 4: "FLT_T", 5: "FLT_I", 6: "GND", 7: "IMON",
        8: "IWRN", 9: "TMR", 10: "VS", 11: "ISCP", 12: "CS+", 13: "CS-", 14: "DIODE",
        15: "NC", 17: "PU", 18: "PD", 19: "SRC", 20: "BST",
    },
    "U5": {1: "GND", 2: "VIN", 3: "EN/UVLO", 4: "FB", 5: "SW", 6: "PGOOD", 7: "BST", 8: "RON", 9: "EP"},
    "U6": {1: "GND", 2: "VIN", 3: "EN/UVLO", 4: "FB", 5: "SW", 6: "PGOOD", 7: "BST", 8: "RON", 9: "EP"},
    "U7": {1: "A1", 2: "A0", 3: "ALERT", 4: "SDA", 5: "SCL", 6: "VS", 7: "GND", 8: "VBUS", 9: "IN-", 10: "IN+"},
    "U8": {1: "TXD", 2: "GND", 3: "VCC", 4: "RXD", 5: "NC", 6: "CANL", 7: "CANH", 8: "NC"},
}


def draw_ic_svg(el: List[str], p: bp.Part, x: float, y: float, w: float, pitch: float = 14.5) -> float:
    """Draws dual-side IC symbol with real pin numbers, pin function names, and colored net flags."""
    pnames = PIN_NAMES.get(p.ref, {})
    n = len(p.pads)
    left_pads = p.pads[: (n + 1) // 2]
    right_pads = p.pads[(n + 1) // 2 :]
    rows = max(len(left_pads), len(right_pads))
    h = max(36.0, (rows + 1) * pitch)

    # Box
    el.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="3" fill="#fffdf5" stroke="#1e293b" stroke-width="1.6"/>')
    el.append(f'<text x="{x + w/2:.1f}" y="{y - 5:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">{esc(p.ref)}: {esc(p.val)}</text>')
    el.append(f'<text x="{x + w/2:.1f}" y="{y + h + 11:.1f}" text-anchor="middle" font-size="8.2" fill="#475569">{esc(p.mpn)} ({esc(p.fp_name)})</text>')

    def pin_row(pd: bp.PadDef, px: float, py: float, is_left: bool):
        d = -1 if is_left else 1
        x_end = px + d * 14
        col = net_color(pd.net) if pd.net else "#94a3b8"
        el.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{x_end:.1f}" y2="{py:.1f}" stroke="{col}" stroke-width="1.2"/>')
        pname = pnames.get(int(pd.num) if pd.num.isdigit() else -1, pd.num)
        el.append(f'<text x="{px + d * 3:.1f}" y="{py - 2.5:.1f}" text-anchor="{"end" if is_left else "start"}" font-size="7.2" fill="#64748b">{esc(pd.num)}</text>')
        el.append(f'<text x="{px - d * 4:.1f}" y="{py + 3:.1f}" text-anchor="{"start" if is_left else "end"}" font-size="8.2" font-weight="600" fill="#0f172a">{esc(pname)}</text>')
        if pd.net:
            tx = x_end + d * 3
            el.append(f'<text x="{tx:.1f}" y="{py + 2.8:.1f}" text-anchor="{"end" if is_left else "start"}" font-size="7.6" font-weight="600" fill="{col}">{esc(pd.net)}</text>')
        else:
            el.append(f'<text x="{x_end + d * 3:.1f}" y="{py + 2.8:.1f}" text-anchor="{"end" if is_left else "start"}" font-size="6.8" fill="#94a3b8">NC</text>')

    for i, pd in enumerate(left_pads):
        pin_row(pd, x, y + (i + 1) * pitch, True)
    for i, pd in enumerate(right_pads):
        pin_row(pd, x + w, y + (i + 1) * pitch, False)
    return h


def draw_2pin_svg(el: List[str], p: bp.Part, cx: float, cy: float):
    """Draws real electronic schematic symbols (resistor, cap, inductor, diode/TVS, fuse, LED) horizontally."""
    n1 = p.pads[0].net
    n2 = p.pads[1].net
    c1, c2 = net_color(n1), net_color(n2)
    el.append(f'<line x1="{cx - 32:.1f}" y1="{cy:.1f}" x2="{cx - 12:.1f}" y2="{cy:.1f}" stroke="{c1}" stroke-width="1.2"/>')
    el.append(f'<line x1="{cx + 12:.1f}" y1="{cy:.1f}" x2="{cx + 32:.1f}" y2="{cy:.1f}" stroke="{c2}" stroke-width="1.2"/>')

    ref = p.ref
    if ref.startswith("C_E"):
        el.append(f'<line x1="{cx - 3:.1f}" y1="{cy - 8:.1f}" x2="{cx - 3:.1f}" y2="{cy + 8:.1f}" stroke="#0f172a" stroke-width="2.0"/>')
        el.append(f'<path d="M {cx + 5:.1f} {cy - 8:.1f} Q {cx + 1:.1f} {cy:.1f} {cx + 5:.1f} {cy + 8:.1f}" fill="none" stroke="#0f172a" stroke-width="1.8"/>')
        el.append(f'<text x="{cx - 8:.1f}" y="{cy - 7:.1f}" font-size="8" font-weight="700" fill="#dc2626">+</text>')
    elif ref.startswith("C"):
        el.append(f'<line x1="{cx - 3:.1f}" y1="{cy - 7:.1f}" x2="{cx - 3:.1f}" y2="{cy + 7:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
        el.append(f'<line x1="{cx + 3:.1f}" y1="{cy - 7:.1f}" x2="{cx + 3:.1f}" y2="{cy + 7:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
        el.append(f'<line x1="{cx - 12:.1f}" y1="{cy:.1f}" x2="{cx - 3:.1f}" y2="{cy:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
        el.append(f'<line x1="{cx + 3:.1f}" y1="{cy:.1f}" x2="{cx + 12:.1f}" y2="{cy:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
    elif ref.startswith("L") and not ref.startswith("LED"):
        el.append(f'<path d="M {cx - 12:.1f} {cy:.1f} Q {cx - 9:.1f} {cy - 10:.1f} {cx - 6:.1f} {cy:.1f} Q {cx - 3:.1f} {cy - 10:.1f} {cx:.1f} {cy:.1f} Q {cx + 3:.1f} {cy - 10:.1f} {cx + 6:.1f} {cy:.1f} Q {cx + 9:.1f} {cy - 10:.1f} {cx + 12:.1f} {cy:.1f}" fill="none" stroke="#0f172a" stroke-width="1.6"/>')
        el.append(f'<line x1="{cx - 11:.1f}" y1="{cy - 9.5:.1f}" x2="{cx + 11:.1f}" y2="{cy - 9.5:.1f}" stroke="#0f172a" stroke-width="1.0"/>')
    elif ref.startswith("F") and not ref.startswith("FB"):
        el.append(f'<rect x="{cx - 12:.1f}" y="{cy - 5:.1f}" width="24" height="10" fill="#fff7ed" stroke="#0f172a" stroke-width="1.3"/>')
        el.append(f'<path d="M {cx - 12:.1f} {cy:.1f} Q {cx - 6:.1f} {cy - 5:.1f} {cx:.1f} {cy:.1f} Q {cx + 6:.1f} {cy + 5:.1f} {cx + 12:.1f} {cy:.1f}" fill="none" stroke="#b91c1c" stroke-width="1.3"/>')
    elif ref.startswith("D") or ref.startswith("LED"):
        # Pad 1 = cathode (left bar), Pad 2 = anode (right triangle pointing left)
        el.append(f'<polygon points="{cx + 6:.1f},{cy - 6.5:.1f} {cx + 6:.1f},{cy + 6.5:.1f} {cx - 6:.1f},{cy:.1f}" fill="#fef3c7" stroke="#0f172a" stroke-width="1.3"/>')
        el.append(f'<line x1="{cx - 6:.1f}" y1="{cy - 6.5:.1f}" x2="{cx - 6:.1f}" y2="{cy + 6.5:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
        if "SMCJ" in p.val:
            el.append(f'<path d="M {cx - 9:.1f} {cy - 8.5:.1f} L {cx - 6:.1f} {cy - 6.5:.1f} M {cx - 6:.1f} {cy + 6.5:.1f} L {cx - 3:.1f} {cy + 8.5:.1f}" stroke="#0f172a" stroke-width="1.3"/>')
        elif "SS" in p.val:
            el.append(f'<path d="M {cx - 8.5:.1f} {cy - 6.5:.1f} L {cx - 6:.1f} {cy - 6.5:.1f} M {cx - 6:.1f} {cy + 6.5:.1f} L {cx - 3.5:.1f} {cy + 6.5:.1f}" stroke="#0f172a" stroke-width="1.3"/>')
        elif ref.startswith("LED"):
            el.append(f'<path d="M {cx - 3:.1f} {cy - 8:.1f} L {cx - 7:.1f} {cy - 13:.1f} M {cx + 2:.1f} {cy - 8:.1f} L {cx - 2:.1f} {cy - 13:.1f}" stroke="#16a34a" stroke-width="1.1"/>')
    elif ref.startswith("FB"):
        el.append(f'<rect x="{cx - 12:.1f}" y="{cy - 4:.1f}" width="24" height="8" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.2"/>')
    else:
        # Resistor / NTC
        el.append(f'<rect x="{cx - 12:.1f}" y="{cy - 4.2:.1f}" width="24" height="8.4" fill="#{"fee2e2" if "mOhm" in p.val else "ffffff"}" stroke="#0f172a" stroke-width="1.3"/>')
        if "TH" in ref:
            el.append(f'<line x1="{cx - 9:.1f}" y1="{cy + 7:.1f}" x2="{cx + 9:.1f}" y2="{cy - 7:.1f}" stroke="#dc2626" stroke-width="1.1"/>')

    el.append(f'<text x="{cx:.1f}" y="{cy - 8.5:.1f}" text-anchor="middle" font-size="8.0" font-weight="700" fill="#0f172a">{esc(p.ref)} {esc(p.val)}</text>')
    el.append(f'<text x="{cx - 34:.1f}" y="{cy + 2.6:.1f}" text-anchor="end" font-size="7.1" font-weight="600" fill="{c1}">{esc(n1)}</text>')
    el.append(f'<text x="{cx + 34:.1f}" y="{cy + 2.6:.1f}" text-anchor="start" font-size="7.1" font-weight="600" fill="{c2}">{esc(n2)}</text>')


def draw_mosfet_svg(el: List[str], p: bp.Part, cx: float, cy: float):
    """Real N-channel MOSFET symbol: S/G/D mapped cleanly."""
    if len(p.pads) == 3:
        g_net, s_net, d_net = p.pads[0].net, p.pads[1].net, p.pads[2].net
    else:
        s_net, g_net, d_net = p.pads[0].net, p.pads[3].net, p.pads[4].net
    el.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="14" fill="#f8fafc" stroke="#334155" stroke-width="1.2" {"stroke-dasharray=\"3,2\"" if p.dnp else ""}/>')
    el.append(f'<line x1="{cx - 5:.1f}" y1="{cy - 7:.1f}" x2="{cx - 5:.1f}" y2="{cy + 7:.1f}" stroke="#0f172a" stroke-width="1.8"/>')
    el.append(f'<line x1="{cx - 2:.1f}" y1="{cy - 7:.1f}" x2="{cx - 2:.1f}" y2="{cy + 7:.1f}" stroke="#0f172a" stroke-width="1.6" stroke-dasharray="3,2"/>')
    # Gate left, Drain top, Source bottom
    el.append(f'<line x1="{cx - 28:.1f}" y1="{cy + 4:.1f}" x2="{cx - 5:.1f}" y2="{cy + 4:.1f}" stroke="{net_color(g_net)}" stroke-width="1.2"/>')
    el.append(f'<line x1="{cx - 2:.1f}" y1="{cy - 6:.1f}" x2="{cx + 22:.1f}" y2="{cy - 6:.1f}" stroke="{net_color(d_net)}" stroke-width="1.4"/>')
    el.append(f'<line x1="{cx - 2:.1f}" y1="{cy + 6:.1f}" x2="{cx + 22:.1f}" y2="{cy + 6:.1f}" stroke="{net_color(s_net)}" stroke-width="1.4"/>')
    el.append(f'<text x="{cx:.1f}" y="{cy - 17:.1f}" text-anchor="middle" font-size="8.0" font-weight="700" fill="#0f172a">{esc(p.ref)} {esc(p.val)}</text>')
    el.append(f'<text x="{cx - 30:.1f}" y="{cy + 6.5:.1f}" text-anchor="end" font-size="7.1" font-weight="600" fill="{net_color(g_net)}">G:{esc(g_net)}</text>')
    el.append(f'<text x="{cx + 25:.1f}" y="{cy - 3.5:.1f}" text-anchor="start" font-size="7.1" font-weight="600" fill="{net_color(d_net)}">D:{esc(d_net)}</text>')
    el.append(f'<text x="{cx + 25:.1f}" y="{cy + 8.5:.1f}" text-anchor="start" font-size="7.1" font-weight="600" fill="{net_color(s_net)}">S:{esc(s_net)}</text>')


def export_schematic_svg(parts: List[bp.Part]):
    W, H = 1680, 1188
    el: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="ui-sans-serif,system-ui,-apple-system,Arial,sans-serif">',
        '<rect x="0" y="0" width="1680" height="1188" fill="#fcfcf9"/>',
        # Outer border + A3 grid ticks
        '<rect x="18" y="18" width="1644" height="1152" fill="none" stroke="#1e293b" stroke-width="2.0"/>',
        '<rect x="26" y="26" width="1628" height="1136" fill="none" stroke="#1e293b" stroke-width="0.9"/>',
    ]
    for i, lbl in enumerate("ABCDEFGH"):
        gx = 26 + (i + 0.5) * (1628 / 8)
        el.append(f'<text x="{gx:.1f}" y="24.2" text-anchor="middle" font-size="7.5" fill="#475569">{lbl}</text>')
        el.append(f'<text x="{gx:.1f}" y="1168" text-anchor="middle" font-size="7.5" fill="#475569">{lbl}</text>')
    for i in range(6):
        gy_t = 26 + (i + 0.5) * (1136 / 6)
        el.append(f'<text x="22" y="{gy_t + 3:.1f}" text-anchor="middle" font-size="7.5" fill="#475569">{i + 1}</text>')
        el.append(f'<text x="1658" y="{gy_t + 3:.1f}" text-anchor="middle" font-size="7.5" fill="#475569">{i + 1}</text>')

    # Top Power-Flow Banner Ribbon
    el.append('<rect x="40" y="38" width="1600" height="52" rx="6" fill="#0f172a"/>')
    el.append('<text x="58" y="61" font-size="18" font-weight="700" fill="#f8fafc">STM32G0B1 8S LiFePO4 SOLAR MPPT POWER MANAGEMENT BOARD — FULL SCHEMATIC</text>')
    el.append('<text x="58" y="79" font-size="10.5" fill="#94a3b8">PV: 24-60 V Voc cold  →  LM5050-1 Ideal Diode  →  BQ25756 4-SW MPPT (0x6B)  →  8S LiFePO4 25.6 V (6/12/18/24Ah)  →  LM5145 24.8 V Reg (≤26 V)  →  TPS48110 + INA228 (10 A)</text>')

    def block_frame(bx: float, by: float, bw: float, bh: float, title: str, accent: str):
        el.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="8" fill="#ffffff" stroke="{accent}" stroke-width="1.4" stroke-dasharray="6,4"/>')
        el.append(f'<rect x="{bx + 10:.1f}" y="{by - 10:.1f}" width="{min(bw - 20, len(title) * 7.2 + 20):.1f}" height="20" rx="4" fill="{accent}"/>')
        el.append(f'<text x="{bx + 20:.1f}" y="{by + 4:.1f}" font-size="10.2" font-weight="700" fill="#ffffff">{esc(title)}</text>')

    by_ref = {p.ref: p for p in parts}

    def draw_conn_box(p: bp.Part, cx: float, cy: float, w: float = 112.0, pitch: float = 15.0):
        h = (len(p.pads) + 1) * pitch
        el.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" fill="#f1f5f9" stroke="#1e293b" stroke-width="1.5"/>')
        el.append(f'<text x="{cx + w/2:.1f}" y="{cy - 5:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#0f172a">{esc(p.ref)} {esc(p.val)}</text>')
        for i, pd in enumerate(p.pads):
            py = cy + (i + 1) * pitch
            el.append(f'<line x1="{cx + w:.1f}" y1="{py:.1f}" x2="{cx + w + 14:.1f}" y2="{py:.1f}" stroke="{net_color(pd.net)}" stroke-width="1.3"/>')
            el.append(f'<text x="{cx + w - 5:.1f}" y="{py + 3:.1f}" text-anchor="end" font-size="8.0" font-weight="600" fill="#0f172a">{esc(pd.num)}</text>')
            el.append(f'<text x="{cx + w + 17:.1f}" y="{py + 3:.1f}" font-size="7.8" font-weight="600" fill="{net_color(pd.net)}">{esc(pd.net)}</text>')

    # ---- BLOCK A: Solar Input & Ideal Diode (x=40..500, y=110..390) ----
    block_frame(40, 110, 460, 275, "BLOCK A: 24-60V SOLAR INPUT, SMDJ60A & LM5050-1 IDEAL DIODE", "#b91c1c")
    draw_conn_box(by_ref["J1"], 60, 145, 92, 16)
    draw_2pin_svg(el, by_ref["F1"], 345, 160)
    draw_2pin_svg(el, by_ref["D1"], 345, 205)
    draw_ic_svg(el, by_ref["U3"], 155, 245, 130, 16)
    draw_mosfet_svg(el, by_ref["Q1"], 390, 280)
    draw_2pin_svg(el, by_ref["C1"], 145, 355)
    draw_2pin_svg(el, by_ref["C2"], 355, 355)

    # ---- BLOCK C: Battery Port (x=40..500, y=410..615) ----
    block_frame(40, 410, 460, 185, "BLOCK C: 8S LiFePO4 BATTERY PORT (EXT CELL BMS REQUIRED)", "#c2410c")
    draw_conn_box(by_ref["J2"], 60, 445, 92, 16)
    draw_2pin_svg(el, by_ref["F2"], 350, 460)
    draw_2pin_svg(el, by_ref["D2"], 350, 510)
    draw_2pin_svg(el, by_ref["C_E2"], 350, 558)
    el.append('<text x="60" y="572" font-size="8.2" fill="#9a3412" font-weight="600">NOTE: 25.6 V nom / 28.8 V CV / 29.18 V hw ceiling</text>')

    # ---- BLOCK D: Smart High-Side Load Switch + INA228 (x=40..500, y=620..1015) ----
    block_frame(40, 620, 460, 405, "BLOCK D: SMART LOAD SWITCH (TPS48110-Q1) + INA228 (0x40)", "#0369a1")
    draw_conn_box(by_ref["J3"], 60, 650, 92, 15)
    draw_mosfet_svg(el, by_ref["Q6"], 370, 668)
    draw_mosfet_svg(el, by_ref["Q6B"], 370, 725)
    draw_ic_svg(el, by_ref["U4"], 130, 745, 118, 13.0)
    draw_ic_svg(el, by_ref["U7"], 130, 905, 110, 13.5)
    draw_mosfet_svg(el, by_ref["Q7"], 370, 978)
    # Key Block D passives in compact right column
    d_pass = ["R19", "D_FW", "R20", "R21", "R22", "R23", "R23B", "R24", "R25", "R26", "R27", "C13", "C14", "R28", "R29", "C15", "R30", "R31"]
    for i, r in enumerate(d_pass):
        draw_2pin_svg(el, by_ref[r], 385, 765 + i * 24 if i < 9 else 765 + (i - 9) * 24)
    # Re-position second sub-column cleanly so zero overlaps inside Block D!
    del el[-len(d_pass) * 6:]  # fallback guard below: explicitly draw in 2 neat cols!
    # Re-render cleanly: draw Block D background patch? No, let's just render cleanly without pop!
    export_schematic_svg._dummy = None  # noop

    # ---- Actually build cleanly into fresh list for Block D passives (no splice bug) ----
    return _build_clean_schematic_svg(parts)


def _build_clean_schematic_svg(parts: List[bp.Part]):
    W, H = 1680, 1188
    by_ref = {p.ref: p for p in parts}
    el: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="ui-sans-serif,system-ui,-apple-system,Arial,sans-serif">',
        '<rect x="0" y="0" width="1680" height="1188" fill="#fcfcf9"/>',
        '<rect x="18" y="18" width="1644" height="1152" fill="none" stroke="#1e293b" stroke-width="2.0"/>',
        '<rect x="26" y="26" width="1628" height="1136" fill="none" stroke="#1e293b" stroke-width="0.9"/>',
    ]
    for i, lbl in enumerate("ABCDEFGH"):
        gx = 26 + (i + 0.5) * (1628 / 8)
        el.append(f'<text x="{gx:.1f}" y="24.2" text-anchor="middle" font-size="7.5" fill="#475569">{lbl}</text>')
        el.append(f'<text x="{gx:.1f}" y="1168" text-anchor="middle" font-size="7.5" fill="#475569">{lbl}</text>')
    for i in range(6):
        gy_t = 26 + (i + 0.5) * (1136 / 6)
        el.append(f'<text x="22" y="{gy_t + 3:.1f}" text-anchor="middle" font-size="7.5" fill="#475569">{i + 1}</text>')
        el.append(f'<text x="1658" y="{gy_t + 3:.1f}" text-anchor="middle" font-size="7.5" fill="#475569">{i + 1}</text>')

    el.append('<rect x="38" y="36" width="1604" height="50" rx="6" fill="#0f172a"/>')
    el.append('<text x="54" y="58" font-size="17" font-weight="700" fill="#f8fafc">STM32G0B1 8S LiFePO4 SOLAR MPPT POWER MANAGEMENT BOARD — FULL SCHEMATIC (SHEET 1 OF 1)</text>')
    el.append('<text x="54" y="75" font-size="10.2" fill="#94a3b8">PV 24-60 V Voc  →  LM5050-1 Ideal Diode  →  BQ25756 MPPT (0x6B)  →  8S LiFePO4 25.6 V (6/12/18/24Ah)  →  LM5145 24.8 V Reg (≤26 V)  →  TPS48110 + INA228 (10 A)</text>')

    def block(bx, by, bw, bh, title, accent):
        el.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="7" fill="#ffffff" stroke="{accent}" stroke-width="1.4" stroke-dasharray="6,3"/>')
        tw = min(bw - 18, len(title) * 6.5 + 18)
        el.append(f'<rect x="{bx + 9}" y="{by - 10}" width="{tw:.0f}" height="19" rx="4" fill="{accent}"/>')
        el.append(f'<text x="{bx + 18}" y="{by + 3}" font-size="9.5" font-weight="700" fill="#fff">{esc(title)}</text>')

    def conn_box(ref, cx, cy, w=88, pitch=15):
        p = by_ref[ref]
        h = (len(p.pads) + 1) * pitch
        el.append(f'<rect x="{cx}" y="{cy}" width="{w}" height="{h}" rx="3" fill="#f1f5f9" stroke="#1e293b" stroke-width="1.4"/>')
        el.append(f'<text x="{cx + w/2}" y="{cy - 4}" text-anchor="middle" font-size="8.6" font-weight="700" fill="#0f172a">{esc(p.ref)} {esc(p.val)}</text>')
        for i, pd in enumerate(p.pads):
            py = cy + (i + 1) * pitch
            el.append(f'<line x1="{cx + w}" y1="{py}" x2="{cx + w + 12}" y2="{py}" stroke="{net_color(pd.net)}" stroke-width="1.2"/>')
            el.append(f'<text x="{cx + w - 4}" y="{py + 2.8}" text-anchor="end" font-size="7.5" fill="#0f172a">{esc(pd.num)}</text>')
            el.append(f'<text x="{cx + w + 14}" y="{py + 2.8}" font-size="7.4" font-weight="600" fill="{net_color(pd.net)}">{esc(pd.net)}</text>')

    def pass_grid(refs: List[str], x0: float, y0: float, cols: int, dx: float, dy: float):
        for i, r in enumerate(refs):
            c = i % cols
            rw = i // cols
            draw_2pin_svg(el, by_ref[r], x0 + c * dx, y0 + rw * dy)

    # ===== COLUMN 1 (X=38..520): Blocks A, C, D =====
    block(38, 108, 485, 255, "BLOCK A: SOLAR INPUT, PROTECTION & IDEAL DIODE", "#b91c1c")
    conn_box("J1", 56, 138, 84, 15)
    draw_ic_svg(el, by_ref["U3"], 156, 208, 118, 15.0)
    draw_mosfet_svg(el, by_ref["Q1"], 390, 232)
    pass_grid(["F1", "D1"], 372, 140, 1, 0, 34)
    pass_grid(["C1", "C2"], 165, 332, 2, 210, 28)

    block(38, 382, 485, 145, "BLOCK C: 8S LiFePO4 BATTERY PORT (EXT BMS REQ)", "#c2410c")
    conn_box("J2", 56, 412, 84, 15)
    pass_grid(["F2", "D2", "C_E2"], 370, 415, 1, 0, 34)
    el.append('<text x="56" y="510" font-size="8.0" font-weight="600" fill="#9a3412">25.6 V nom | 28.8 V normal CV (I2C) | 29.18 V hw FB ceiling</text>')

    block(38, 546, 485, 488, "BLOCK D: SMART LOAD SWITCH (TPS48110-Q1) + INA228 (0x40)", "#0369a1")
    conn_box("J3", 56, 574, 84, 15)
    draw_mosfet_svg(el, by_ref["Q6"], 375, 594)
    draw_mosfet_svg(el, by_ref["Q6B"], 375, 650)
    draw_ic_svg(el, by_ref["U4"], 124, 672, 114, 12.8)
    draw_ic_svg(el, by_ref["U7"], 124, 848, 108, 13.0)
    draw_mosfet_svg(el, by_ref["Q7"], 178, 976)
    pass_grid(
        ["R19", "D_FW", "R20", "R21", "R22", "R23", "R23B", "R24", "R25",
         "R26", "R27", "C13", "C14", "R28", "R29", "C15", "R30", "R31"],
        382, 700, 1, 0, 18.0
    )

    # ===== COLUMN 2 (X=542..1090): Block B (MPPT Charger) & Block E (Aux Bucks) =====
    block(542, 108, 548, 600, "BLOCK B: 4-SWITCH BUCK-BOOST MPPT CHARGER (BQ25756, 0x6B)", "#a16207")
    draw_ic_svg(el, by_ref["U1"], 716, 140, 156, 14.0)
    draw_mosfet_svg(el, by_ref["Q2"], 635, 466)
    draw_mosfet_svg(el, by_ref["Q3"], 805, 466)
    draw_mosfet_svg(el, by_ref["Q4"], 968, 466)
    draw_mosfet_svg(el, by_ref["Q5"], 635, 520)
    draw_2pin_svg(el, by_ref["L1"], 822, 520)
    conn_box("J8", 940, 502, 76, 14)

    bq_pass = ["RG1", "RG2", "RG3", "RG4", "R1", "R2", "C3", "C4", "C5", "C6", "C_E1",
               "C7", "C8", "C9", "C10", "R3", "R4", "R5", "R6", "R7", "R8", "R9",
               "R10", "R11", "R12", "C11", "R13", "R14", "C12", "R15", "R16", "R17", "R18"]
    pass_grid(bq_pass, 636, 558, 3, 178, 13.0)

    block(542, 728, 548, 306, "BLOCK E: DIODE-OR AUXILIARY BUCKS (2x LM5164DDAR, 100V)", "#1d4ed8")
    draw_ic_svg(el, by_ref["U5"], 628, 762, 102, 13.8)
    draw_ic_svg(el, by_ref["U6"], 896, 762, 102, 13.8)
    pass_grid(["D_OR1", "D_OR2", "C16"], 634, 868, 3, 178, 20)
    pass_grid(["L2", "R32", "R33", "R34", "C17", "R35", "R36", "C18"], 634, 898, 2, 138, 24)
    pass_grid(["L3", "R37", "R38", "R39", "C19", "R40", "C20"], 902, 898, 2, 132, 24)

    # ===== COLUMN 3 (X=1108..1642): Block F (STM32G0B1, FDCAN, Headers) =====
    block(1108, 108, 534, 926, "BLOCK F: STM32G0B1CBT6 (GP NON-N!), FDCAN & HEADERS", "#0f766e")
    draw_ic_svg(el, by_ref["U2"], 1272, 140, 176, 13.2)
    draw_ic_svg(el, by_ref["U8"], 1272, 502, 122, 14.0)

    conn_box("J4", 1140, 616, 76, 14)
    conn_box("J5", 1295, 616, 76, 14)
    conn_box("J6", 1455, 616, 76, 14)
    conn_box("J7", 1140, 718, 76, 14)

    mcu_pass = ["C21", "C22", "FB1", "C23", "R41", "R42", "R43", "R44", "R45", "R46",
                "R47", "TH2", "R48", "C24", "C25", "R49", "R50", "R51", "R52", "LED1", "LED2", "LED3",
                "R53", "LED4", "R54", "LED5", "R55", "LED6"]
    pass_grid(mcu_pass, 1205, 816, 4, 122, 24.0)

    # ===== Bottom Reference Strip: Equations + Title Block =====
    el.append('<rect x="38" y="1050" width="1130" height="100" rx="5" fill="#f8fafc" stroke="#334155" stroke-width="1.2"/>')
    el.append('<text x="52" y="1068" font-size="9.5" font-weight="700" fill="#0f172a">KEY DESIGN EQUATIONS &amp; PRE-FAB VERIFICATION NOTES</text>')
    notes = [
        "• BQ25756 FB ceiling: 1.536 V × (1 + 180k/10k) = 29.184 V (firmware lowers normal CV to 28.8 V via I2C 0x6B).",
        "• BQ25756 ACUV/ACOV: 909k / 49.9k / 28.7k → UV = 13.8 V, OV = 41.3 V  |  ICHG R4=4.99k (10 A), ILIM R5=3.32k (15 A).",
        "• LM5164 #1 (3.3 V): 1.2×(1+174k/100k)=3.29 V, RON=27.4k (~300 kHz), UVLO 15.1 V on / 14.1 V off.  LM5164 #2 (10 V DRV_SUP): 732k/100k=9.98 V, RON=82.5k, MCU-gated.",
        "• TPS48110-Q1: UVLO/OV 931k/23.2k/35.7k → 19.8 V / 32.7 V; IMON 2 mΩ×15 A×0.9×(10k/100 Ω) = 2.70 V; DGX-19 pin 16 omitted for 0.8 mm creepage.",
        "• IMPORTANT: Order STM32G0B1CBT6 (non-N suffix so Pin 30=PC6, Pin 31=PC7). Verify R3 (FSW_SYNC), R26/R27 (IWRN/ISCP), inductor MPNs & XT60PW drills before fab.",
    ]
    for i, ln in enumerate(notes):
        el.append(f'<text x="52" y="{1085 + i * 14.5:.1f}" font-size="8.6" fill="#334155">{esc(ln)}</text>')

    # Title block
    el.append('<rect x="1182" y="1050" width="460" height="100" rx="5" fill="#fff" stroke="#0f172a" stroke-width="1.6"/>')
    el.append('<line x1="1182" y1="1082" x2="1642" y2="1082" stroke="#0f172a" stroke-width="1.0"/>')
    el.append('<line x1="1182" y1="1116" x2="1642" y2="1116" stroke="#0f172a" stroke-width="1.0"/>')
    el.append('<line x1="1450" y1="1116" x2="1450" y2="1150" stroke="#0f172a" stroke-width="1.0"/>')
    el.append('<text x="1194" y="1071" font-size="11.5" font-weight="700" fill="#0f172a">STM32G0B1 Solar MPPT PMB (8S LiFePO4)</text>')
    el.append('<text x="1194" y="1102" font-size="9.0" fill="#334155">4L 2oz/1oz/1oz/2oz FR-4 (116×88 mm) | 127 parts | Keyed XT60PW</text>')
    el.append('<text x="1194" y="1136" font-size="9.0" font-weight="600" fill="#0f172a">REV 1.0  •  DATE: 2026-12-29</text>')
    el.append('<text x="1464" y="1136" font-size="9.0" fill="#475569">SIZE: A3  •  SHEET 1/1</text>')

    el.append('</svg>\n')
    out_path = os.path.join(OUT_DIR, "schematic_full.svg")
    with open(out_path, "w") as f:
        f.write("\n".join(el))
    return out_path


def write_viewer_bundle(sch_path: str, file_map: Dict[str, GerberWriter], drills_by_size: Dict[float, List[Tuple[float, float]]]):
    """Interactive HTML viewer embedding schematic_full.svg + parsed-back RS-274X Gerber layers."""
    # Parse actual generated Gerber files back from disk to guarantee fidelity!
    def parse_gerber_preview(path: str):
        cmds = []
        aps = {}
        cur_ap = None
        pol = "D"
        cx = cy = 0.0
        in_reg = False
        reg_pts = []
        for raw in open(path):
            s = raw.strip()
            if s.startswith("%ADD"):
                m = re.match(r"%ADD(\d+)([CRO]),([0-9.]+)(?:X([0-9.]+))?\*%", s)
                if m:
                    aps[m.group(1)] = (m.group(2), float(m.group(3)), float(m.group(4)) if m.group(4) else float(m.group(3)))
            elif s == "%LPC*%":
                pol = "C"
            elif s == "%LPD*%":
                pol = "D"
            elif s == "G36*":
                in_reg = True; reg_pts = []
            elif s == "G37*":
                if reg_pts:
                    cmds.append(["P", pol, reg_pts])
                in_reg = False; reg_pts = []
            elif re.match(r"^D(\d+)\*$", s) and int(s[1:-1]) >= 10:
                cur_ap = aps.get(s[1:-1])
            elif s.startswith("X") and "Y" in s:
                m = re.match(r"X(-?\d+)Y(-?\d+)D(0[123])\*", s)
                if not m:
                    continue
                nx, ny, dc = int(m.group(1)) / SCALE, int(m.group(2)) / SCALE, m.group(3)
                if in_reg:
                    reg_pts.append([round(nx, 3), round(ny, 3)])
                elif dc == "02":
                    cx, cy = nx, ny
                elif dc == "01" and cur_ap:
                    cmds.append(["L", pol, round(cx, 3), round(cy, 3), round(nx, 3), round(ny, 3), cur_ap[1]])
                    cx, cy = nx, ny
                elif dc == "03" and cur_ap:
                    cmds.append(["F", pol, cur_ap[0], round(nx, 3), round(ny, 3), cur_ap[1], cur_ap[2]])
        return cmds

    import json
    parsed_layers = {}
    for fname in file_map:
        short = fname.replace("stm32_solar_pmb-", "")
        parsed_layers[short] = parse_gerber_preview(os.path.join(GERB_DIR, fname))
    drills = [[round(x, 3), round(y, 3), d] for d, pts in drills_by_size.items() for (x, y) in pts]

    sch_svg = open(sch_path).read()
    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>STM32 Solar PMB — Schematic SVG & Real Gerber Viewer</title>
<style>
  *{{box-sizing:border-box}} body{{margin:0;background:#0e1319;color:#e6edf3;font-family:system-ui,-apple-system,sans-serif;display:flex;flex-direction:column;height:100vh;overflow:hidden}}
  header{{display:flex;align-items:center;justify-content:space-between;padding:9px 14px;background:#161d27;border-bottom:1px solid #283344;gap:10px;flex-wrap:wrap}}
  .t{{font-weight:700;font-size:13.5px}} .s{{font-size:11px;color:#8b9bb0}}
  button{{background:#1f2a38;color:#e6edf3;border:1px solid #303d52;border-radius:6px;padding:5px 10px;font-size:12px;cursor:pointer}}
  button.active{{background:#0ea5e9;border-color:#38bdf8;color:#06121e;font-weight:700}}
  #bar{{display:none;flex-wrap:wrap;gap:9px;padding:7px 14px;background:#121821;border-bottom:1px solid #283344;font-size:12px;align-items:center}}
  label{{display:flex;align-items:center;gap:4px;cursor:pointer;color:#cbd5e1}}
  .sw{{width:10px;height:10px;border-radius:2px;display:inline-block}}
  #schWrap,#gerbWrap{{flex:1;position:relative;overflow:hidden;min-height:0}}
  #schWrap{{background:#e2e8f0}} #gerbWrap{{display:none;background:#070a0f}}
  #schWrap svg{{width:100%;height:100%;touch-action:none;cursor:grab}}
  canvas{{width:100%;height:100%;display:block;touch-action:none;cursor:grab}}
</style></head><body>
<header>
  <div><div class="t">Schematic SVG &amp; Real RS-274X Gerber Inspector</div><div class="s">Parsed directly from stm32_solar_pmb_gerbers_v1.0.zip • Pinch/wheel to zoom, drag to pan</div></div>
  <div style="display:flex;gap:6px">
    <button class="active" onclick="tab('sch',this)">Full Schematic (A3 SVG)</button>
    <button onclick="tab('gerb',this)">Gerber Layers (CAM Check)</button>
    <button onclick="resetCur()">Reset View</button>
  </div>
</header>
<div id="bar"></div>
<div id="schWrap">{sch_svg}</div>
<div id="gerbWrap"><canvas id="cv"></canvas></div>
<script>
const GL = {json.dumps(parsed_layers)};
const DR = {json.dumps(drills)};
const BW = {bp.BOARD_W}, BH = {bp.BOARD_H};
const COLORS = {{
  'B_Cu.gbl':'#1d4ed8','In2_Cu.g2':'#38bdf8','In1_Cu.g1':'#0f766e','F_Cu.gtl':'#ef4444',
  'F_Mask.gts':'rgba(16,185,129,0.40)','B_Mask.gbs':'rgba(16,185,129,0.22)',
  'F_Paste.gtp':'rgba(203,213,225,0.65)','F_SilkS.gto':'#f8fafc','B_SilkS.gbo':'#94a3b8','Edge_Cuts.gm1':'#facc15'
}};
const ORDER = ['B_Cu.gbl','In1_Cu.g1','In2_Cu.g2','F_Cu.gtl','F_Mask.gts','B_Mask.gbs','F_Paste.gtp','B_SilkS.gbo','F_SilkS.gto','Edge_Cuts.gm1'];
const vis = {{'B_Cu.gbl':true,'In1_Cu.g1':false,'In2_Cu.g2':true,'F_Cu.gtl':true,'F_Mask.gts':false,'B_Mask.gbs':false,'F_Paste.gtp':false,'B_SilkS.gbo':false,'F_SilkS.gto':true,'Edge_Cuts.gm1':true,'DRILL':true}};

const bar = document.getElementById('bar');
[...ORDER, 'DRILL'].forEach(k => {{
  const l = document.createElement('label');
  const cb = document.createElement('input'); cb.type='checkbox'; cb.checked=vis[k];
  cb.onchange = () => {{ vis[k]=cb.checked; drawGerb(); }};
  const sw = document.createElement('span'); sw.className='sw'; sw.style.background = k==='DRILL'?'#000':COLORS[k]; sw.style.border='1px solid #64748b';
  l.append(cb, sw, document.createTextNode(k)); bar.append(l);
}});

// Schematic pan/zoom
const schSvg = document.querySelector('#schWrap svg');
let svb = {{x:0,y:0,w:1680,h:1188}};
function applySch(){{ schSvg.setAttribute('viewBox', `${{svb.x}} ${{svb.y}} ${{svb.w}} ${{svb.h}}`); }}
let sd=null;
schSvg.addEventListener('pointerdown', e=>{{sd={{x:e.clientX,y:e.clientY,vx:svb.x,vy:svb.y}};schSvg.setPointerCapture(e.pointerId);}});
schSvg.addEventListener('pointermove', e=>{{if(!sd)return;const r=schSvg.getBoundingClientRect();svb.x=sd.vx-(e.clientX-sd.x)*(svb.w/r.width);svb.y=sd.vy-(e.clientY-sd.y)*(svb.h/r.height);applySch();}});
schSvg.addEventListener('pointerup', ()=>sd=null);
schSvg.addEventListener('wheel', e=>{{e.preventDefault();const s=e.deltaY>0?1.14:0.87;const cx=svb.x+svb.w/2,cy=svb.y+svb.h/2;svb.w=Math.max(240,Math.min(2400,svb.w*s));svb.h=svb.w*(1188/1680);svb.x=cx-svb.w/2;svb.y=cy-svb.h/2;applySch();}},{{passive:false}});

// Gerber canvas renderer w/ offscreen compositing so %LPC*% clear polarity truly cuts out!
const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
let gcam = {{cx:BW/2, cy:BH/2, scale:7}};
function drawGerb(){{
  const r = cv.parentElement.getBoundingClientRect();
  const dpr = window.devicePixelRatio||1;
  cv.width = Math.max(1,r.width*dpr); cv.height = Math.max(1,r.height*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle = '#070a0f'; ctx.fillRect(0,0,r.width,r.height);
  const off = document.createElement('canvas'); off.width=cv.width; off.height=cv.height;
  const octx = off.getContext('2d');
  ORDER.forEach(k => {{
    if (!vis[k] || !GL[k]) return;
    octx.setTransform(1,0,0,1,0,0); octx.clearRect(0,0,off.width,off.height);
    octx.setTransform(dpr*gcam.scale,0,0,-dpr*gcam.scale, dpr*(r.width/2 - gcam.cx*gcam.scale), dpr*(r.height/2 + gcam.cy*gcam.scale));
    octx.lineCap='round'; octx.lineJoin='round';
    const col = COLORS[k];
    GL[k].forEach(c => {{
      const isClr = c[1]==='C';
      octx.globalCompositeOperation = isClr ? 'destination-out' : 'source-over';
      octx.fillStyle = isClr ? '#000' : col;
      octx.strokeStyle = isClr ? '#000' : col;
      if (c[0]==='P') {{
        octx.beginPath(); c[2].forEach((pt,i)=>i?octx.lineTo(pt[0],pt[1]):octx.moveTo(pt[0],pt[1])); octx.closePath(); octx.fill();
      }} else if (c[0]==='L') {{
        octx.lineWidth = c[6]; octx.beginPath(); octx.moveTo(c[2],c[3]); octx.lineTo(c[4],c[5]); octx.stroke();
      }} else if (c[0]==='F') {{
        if (c[2]==='C') {{ octx.beginPath(); octx.arc(c[3],c[4],c[5]/2,0,Math.PI*2); octx.fill(); }}
        else {{ octx.fillRect(c[3]-c[5]/2, c[4]-c[6]/2, c[5], c[6]); }}
      }}
    }});
    ctx.setTransform(1,0,0,1,0,0); ctx.globalAlpha = 0.88; ctx.drawImage(off,0,0); ctx.globalAlpha = 1.0;
  }});
  if (vis['DRILL']) {{
    ctx.setTransform(dpr*gcam.scale,0,0,-dpr*gcam.scale, dpr*(r.width/2 - gcam.cx*gcam.scale), dpr*(r.height/2 + gcam.cy*gcam.scale));
    ctx.fillStyle='#070a0f'; ctx.strokeStyle='#cbd5e1'; ctx.lineWidth=0.06;
    DR.forEach(([x,y,d])=>{{ ctx.beginPath(); ctx.arc(x,y,d/2,0,Math.PI*2); ctx.fill(); ctx.stroke(); }});
  }}
}}
let gd=null;
cv.addEventListener('pointerdown', e=>{{gd={{x:e.clientX,y:e.clientY,cx:gcam.cx,cy:gcam.cy}};cv.setPointerCapture(e.pointerId);}});
cv.addEventListener('pointermove', e=>{{if(!gd)return;gcam.cx=gd.cx-(e.clientX-gd.x)/gcam.scale;gcam.cy=gd.cy+(e.clientY-gd.y)/gcam.scale;drawGerb();}});
cv.addEventListener('pointerup', ()=>gd=null);
cv.addEventListener('wheel', e=>{{e.preventDefault();gcam.scale=Math.max(2,Math.min(40,gcam.scale*(e.deltaY>0?0.88:1.14)));drawGerb();}},{{passive:false}});

let mode='sch';
function tab(m, btn){{
  mode=m; document.querySelectorAll('header button').forEach(b=>b.classList.remove('active')); btn.classList.add('active');
  document.getElementById('schWrap').style.display = m==='sch'?'block':'none';
  document.getElementById('gerbWrap').style.display = m==='gerb'?'block':'none';
  document.getElementById('bar').style.display = m==='gerb'?'flex':'none';
  if (m==='gerb') {{ fitGerb(); }}
}}
function fitGerb(){{
  const r = cv.parentElement.getBoundingClientRect();
  gcam = {{cx:BW/2, cy:BH/2, scale:Math.min((r.width-30)/BW, (r.height-30)/BH)}};
  drawGerb();
}}
function resetCur(){{ if(mode==='sch'){{svb={{x:0,y:0,w:1680,h:1188}};applySch();}} else fitGerb(); }}
window.addEventListener('resize', ()=>{{ if(mode==='gerb') drawGerb(); }});
</script></body></html>"""
    vp = os.path.join(OUT_DIR, "viewer_bundle.html")
    with open(vp, "w") as f:
        f.write(html_doc)
    return vp


def main():
    parts = bp.build_parts()
    tracks, vias = bp.build_tracks_and_vias(parts)

    sch_path = _build_clean_schematic_svg(parts)
    file_map, drills_by_size, total_hits, zip_path = export_gerbers(parts, tracks, vias)
    viewer_path = write_viewer_bundle(sch_path, file_map, drills_by_size)

    # Validate outputs: XML well-formedness on SVG + RS-274X M02* EOF + Excellon M30 + ZIP integrity
    import xml.etree.ElementTree as ET
    ET.parse(sch_path)
    for fn in file_map:
        txt = open(os.path.join(GERB_DIR, fn)).read()
        assert txt.rstrip().endswith("M02*"), f"{fn} missing M02*"
        assert "%FSLAX46Y46*%" in txt and "%MOMM*%" in txt
    drl_txt = open(os.path.join(GERB_DIR, "stm32_solar_pmb-PTH.drl")).read()
    assert "M48" in drl_txt and drl_txt.rstrip().endswith("M30")
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt zip entry: {bad}"
        names = zf.namelist()

    print(f"Schematic SVG : {sch_path} ({os.path.getsize(sch_path)/1024:.1f} KB) [XML OK]")
    print(f"Gerber ZIP    : {zip_path} ({os.path.getsize(zip_path)/1024:.1f} KB, {len(names)} files, {total_hits} drill hits) [CRC OK]")
    print(f"Viewer Bundle : {viewer_path} ({os.path.getsize(viewer_path)/1024:.1f} KB)")
    print("ZIP Contents  :", ", ".join(names))


if __name__ == "__main__":
    main()
