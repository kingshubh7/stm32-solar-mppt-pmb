#!/usr/bin/env python3
"""
Clean 3-layer (F.Cu / In2.Cu / B.Cu) collision-free A* autorouter + strict geometric
connectivity & short-circuit auditor for STM32 Solar PMB v1.0, v2.0, and v3.0 Tracer60V.

Design principles:
  - Discards the rough illustrative spines in build_*.py (which had pad/track crossings).
  - Keeps In1.Cu as an UNBROKEN solid GND plane and B.Cu as PGND pour (%LPC*% anti-pads).
  - Preserves component extra_vias (verified 0 shorts).
  - Uses exact geometric clearance checks (dist_seg_seg, dist_seg_pad, dist_pt_rot_rect)
    at every placement step AND inside final strict audit.
  - Supports F.Cu direct short routing (no unnecessary vias!), In2.Cu (horiz-pref),
    and B.Cu (vert-pref), with power-net class wider widths when space permits.
  - Writes updated KiCad 8 .kicad_pcb / .kicad_sch / .kicad_pro, RS-274X Gerbers + ZIP,
    schematic_full_v3.svg, and routed_v*.json caches for the 2D/3D APK suite.
"""

from __future__ import annotations

import heapq
import json
import math
import os
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import build_pcb as bp
import build_v2_dual_load as b2
import build_v3_tracer as b3
import export_sch_and_gerbers as eg

GRID = 0.5          # mm primary routing grid
SIG_W = 0.16        # mm signal trace width (~6.3 mil, well above 3.5 mil 4L min)
ESC_W = 0.13        # mm fine-pitch pin-escape neckdown (~5.1 mil)
PWR_W = 0.80        # mm preferred power trace width (necks down safely near fine pins)
VIA_SZ = 0.42       # mm standard signal/plane-drop via outer diameter
VIA_DR = 0.22       # mm drill diameter
FINE_VIA_SZ = 0.38  # mm staggered fanout via for 0.5mm-pitch ICs
FINE_VIA_DR = 0.20  # mm drill
MIN_CLR = 0.095     # mm target minimum copper-to-copper gap (~3.7 mil, JLCPCB 4L safe)
AUDIT_CLR = 0.085   # mm strict audit threshold (~3.35 mil)

LAYER_NAMES = ("F.Cu", "In2.Cu", "B.Cu")

PWR_NETS = {
    "PV_RAW", "PV_FUSED", "VAC_PRE", "VAC_BUS", "SW1", "SW2", "SW_NODE",
    "VBAT_PRE", "VBAT_BUS", "BAT_RAW", "LOAD_SW_OUT", "VLOAD_OUT", "VLOAD_24V", "REG_SW",
    "LOAD2_SW_OUT", "VLOAD2_OUT", "U5_SW", "U6_SW", "VIN_OR",
    "+12V_DRV", "+5V_AUX", "+5V_SYS", "+3V3",
}


# ---------------------------------------------------------------------------
# Exact 2D geometric primitives
# ---------------------------------------------------------------------------

def dist_pt_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    denom = dx * dx + dy * dy
    if denom == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / denom))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def dist_seg_seg(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2) -> float:
    def cross(ox, oy, ax, ay, bx, by):
        return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)

    def on_seg(px, py, qx, qy, rx, ry):
        return min(px, rx) - 1e-9 <= qx <= max(px, rx) + 1e-9 and min(py, ry) - 1e-9 <= qy <= max(py, ry) + 1e-9

    d1 = cross(bx1, by1, bx2, by2, ax1, ay1)
    d2 = cross(bx1, by1, bx2, by2, ax2, ay2)
    d3 = cross(ax1, ay1, ax2, ay2, bx1, by1)
    d4 = cross(ax1, ay1, ax2, ay2, bx2, by2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    if d1 == 0 and on_seg(bx1, by1, ax1, ay1, bx2, by2): return 0.0
    if d2 == 0 and on_seg(bx1, by1, ax2, ay2, bx2, by2): return 0.0
    if d3 == 0 and on_seg(ax1, ay1, bx1, by1, ax2, ay2): return 0.0
    if d4 == 0 and on_seg(ax1, ay1, bx2, by2, ax2, ay2): return 0.0
    return min(
        dist_pt_seg(ax1, ay1, bx1, by1, bx2, by2),
        dist_pt_seg(ax2, ay2, bx1, by1, bx2, by2),
        dist_pt_seg(bx1, by1, ax1, ay1, ax2, ay2),
        dist_pt_seg(bx2, by2, ax1, ay1, ax2, ay2),
    )


def dist_pt_rot_rect(px, py, cx, cy, w, h, rot_deg) -> float:
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    dx, dy = px - cx, py - cy
    lx = dx * c - dy * s
    ly = dx * s + dy * c
    ox = max(0.0, abs(lx) - w / 2.0)
    oy = max(0.0, abs(ly) - h / 2.0)
    return math.hypot(ox, oy)


def dist_seg_pad(x1, y1, x2, y2, cx, cy, w, h, rot_deg, shape) -> float:
    if shape == "circle":
        return max(0.0, dist_pt_seg(cx, cy, x1, y1, x2, y2) - max(w, h) / 2.0)
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    dx1, dy1 = x1 - cx, y1 - cy
    dx2, dy2 = x2 - cx, y2 - cy
    lx1, ly1 = dx1 * c - dy1 * s, dx1 * s + dy1 * c
    lx2, ly2 = dx2 * c - dy2 * s, dx2 * s + dy2 * c
    hw, hh = w / 2.0, h / 2.0
    if (-hw <= lx1 <= hw and -hh <= ly1 <= hh) or (-hw <= lx2 <= hw and -hh <= ly2 <= hh):
        return 0.0
    corners = ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))
    best = 1e9
    for i in range(4):
        c1, c2 = corners[i], corners[(i + 1) % 4]
        d = dist_seg_seg(lx1, ly1, lx2, ly2, c1[0], c1[1], c2[0], c2[1])
        if d == 0.0:
            return 0.0
        if d < best:
            best = d
    return best


def gcoord(mm: float, grid: float = GRID) -> int:
    return int(round(mm / grid))


def mcoord(gi: int, grid: float = GRID) -> float:
    return gi * grid


# ---------------------------------------------------------------------------
# Strict Union-Find connectivity & pairwise geometric short-circuit auditors
# ---------------------------------------------------------------------------

def build_net_components(parts: List[bp.Part], tracks: list, vias: list):
    by_net: Dict[str, List[Tuple]] = {}
    for p in parts:
        for pd in p.pads:
            if not pd.net:
                continue
            wx, wy = p.world_pad(pd)
            by_net.setdefault(pd.net, []).append(
                ("PAD", f"{p.ref}.{pd.num}", wx, wy, max(pd.w, pd.h) / 2.0, pd.ptype == "thru_hole")
            )
    for idx, (vx, vy, sz, dr, vn) in enumerate(vias):
        by_net.setdefault(vn, []).append(("VIA", f"v{idx}", vx, vy, sz / 2.0, True))

    result = {}
    for net, nodes in sorted(by_net.items()):
        n = len(nodes)
        par = list(range(n))

        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]
                a = par[a]
            return a

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                par[ra] = rb

        if net in ("GND", "PGND"):
            plane_i = None
            for i, nd in enumerate(nodes):
                if nd[5]:
                    if plane_i is None:
                        plane_i = i
                    else:
                        union(plane_i, i)

        # Direct via-to-pad / via-to-via overlap
        for i in range(n):
            if nodes[i][0] != "VIA":
                continue
            _, _, ix, iy, ir, _ = nodes[i]
            for j in range(n):
                if i == j:
                    continue
                _, _, jx, jy, jr, _ = nodes[j]
                if math.hypot(ix - jx, iy - jy) <= ir + jr + 0.02:
                    union(i, j)

        segs = [t for t in tracks if t[6] == net]
        if segs:
            sp = list(range(len(segs)))

            def sfind(a):
                while sp[a] != a:
                    sp[a] = sp[sp[a]]
                    a = sp[a]
                return a

            def sunion(a, b):
                ra, rb = sfind(a), sfind(b)
                if ra != rb:
                    sp[ra] = rb

            for i in range(len(segs)):
                x1, y1, x2, y2, w, l, _ = segs[i]
                for j in range(i + 1, len(segs)):
                    a1, b1, a2, b2, w2, l2, _ = segs[j]
                    if l != l2:
                        continue
                    tol = (w + w2) / 2.0 + 0.05
                    if dist_seg_seg(x1, y1, x2, y2, a1, b1, a2, b2) <= tol:
                        sunion(i, j)

            seg_owner: Dict[int, int] = {}
            for ni, (_, _, nx, ny, nr, is_th) in enumerate(nodes):
                for si, (x1, y1, x2, y2, w, l, _) in enumerate(segs):
                    if not is_th and l != "F.Cu":
                        continue
                    if dist_pt_seg(nx, ny, x1, y1, x2, y2) <= nr + w / 2.0 + 0.08:
                        r = sfind(si)
                        if r in seg_owner:
                            union(seg_owner[r], ni)
                        else:
                            seg_owner[r] = ni

        comps: Dict[int, List[Tuple]] = {}
        for i, nd in enumerate(nodes):
            if nd[0] == "PAD":
                comps.setdefault(find(i), []).append(nd)
        result[net] = list(comps.values())
    return result


def audit_shorts(parts: List[bp.Part], tracks: list, vias: list, clr: float = AUDIT_CLR):
    shorts = []
    pads = []
    for p in parts:
        for pd in p.pads:
            wx, wy = p.world_pad(pd)
            r = math.hypot(pd.w, pd.h) / 2.0
            pads.append((wx, wy, pd.w, pd.h, p.rot, pd.shape, pd.ptype == "thru_hole",
                         pd.net or f"__NC_{p.ref}_{pd.num}", f"{p.ref}.{pd.num}",
                         wx - r, wy - r, wx + r, wy + r))

    by_lyr: Dict[str, list] = {}
    for t in tracks:
        x1, y1, x2, y2, w, l, n = t
        hw = w / 2.0
        by_lyr.setdefault(l, []).append((x1, y1, x2, y2, hw, n,
                                         min(x1, x2) - hw, min(y1, y2) - hw,
                                         max(x1, x2) + hw, max(y1, y2) + hw))

    for lyr, slist in by_lyr.items():
        slist.sort(key=lambda s: s[6])
        for a in range(len(slist)):
            ax1, ay1, ax2, ay2, ahw, an, ax0, ay0, axM, ayM = slist[a]
            for b in range(a + 1, len(slist)):
                bx1, by1, bx2, by2, bhw, bn, bx0, by0, bxM, byM = slist[b]
                if bx0 > axM + clr:
                    break
                if an == bn or by0 > ayM + clr or ay0 > byM + clr:
                    continue
                d = dist_seg_seg(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2)
                if d < ahw + bhw + clr:
                    shorts.append(("SEG-SEG", lyr, an, bn, round(d - ahw - bhw, 3), (round(ax1, 2), round(ay1, 2))))

    for lyr, slist in by_lyr.items():
        for (x1, y1, x2, y2, hw, n, sx0, sy0, sxM, syM) in slist:
            for (wx, wy, pw, ph, rot, shp, is_th, pn, plab, px0, py0, pxM, pyM) in pads:
                if (not is_th and lyr != "F.Cu") or pn == n:
                    continue
                if sxM + clr < px0 or pxM + clr < sx0 or syM + clr < py0 or pyM + clr < sy0:
                    continue
                d = dist_seg_pad(x1, y1, x2, y2, wx, wy, pw, ph, rot, shp)
                if d < hw + clr:
                    shorts.append(("SEG-PAD", lyr, n, f"{plab}:{pn}", round(d - hw, 3), (round(x1, 2), round(y1, 2))))

    for i in range(len(vias)):
        vx, vy, sz, dr, vn = vias[i]
        vr = sz / 2.0
        for j in range(i + 1, len(vias)):
            ux, uy, usz, udr, un = vias[j]
            if un == vn:
                continue
            d = math.hypot(vx - ux, vy - uy)
            if d < vr + usz / 2.0 + clr:
                shorts.append(("VIA-VIA", "ALL", vn, un, round(d - vr - usz / 2.0, 3), (round(vx, 2), round(vy, 2))))
        for (wx, wy, pw, ph, rot, shp, is_th, pn, plab, px0, py0, pxM, pyM) in pads:
            if pn == vn:
                continue
            if vx + vr + clr < px0 or pxM + clr < vx - vr or vy + vr + clr < py0 or pyM + clr < vy - vr:
                continue
            d = max(0.0, math.hypot(vx - wx, vy - wy) - max(pw, ph) / 2.0) if shp == "circle" else dist_pt_rot_rect(vx, vy, wx, wy, pw, ph, rot)
            if d < vr + clr:
                shorts.append(("VIA-PAD", "ALL", vn, f"{plab}:{pn}", round(d - vr, 3), (round(vx, 2), round(vy, 2))))
        for lyr, slist in by_lyr.items():
            for (x1, y1, x2, y2, hw, n, sx0, sy0, sxM, syM) in slist:
                if n == vn:
                    continue
                if vx + vr + clr < sx0 or sxM + clr < vx - vr or vy + vr + clr < sy0 or syM + clr < vy - vr:
                    continue
                d = dist_pt_seg(vx, vy, x1, y1, x2, y2)
                if d < vr + hw + clr:
                    shorts.append(("VIA-SEG", lyr, vn, n, round(d - vr - hw, 3), (round(vx, 2), round(vy, 2))))
    return shorts


# ---------------------------------------------------------------------------
# Fast spatially-indexed exact obstacle checker for collision-free routing
# ---------------------------------------------------------------------------

class SpatialIndex:
    BUCKET = 3.0  # mm

    def __init__(self):
        self.pad_b: Dict[Tuple[int, int], List[int]] = {}
        self.pads: List[Tuple] = []
        self.seg_b: List[Dict[Tuple[int, int], List[int]]] = [{}, {}, {}]
        self.segs: List[List[Tuple]] = [[], [], []]
        self.via_b: Dict[Tuple[int, int], List[int]] = {}
        self.vias: List[Tuple] = []

    def _keys(self, x0, y0, x1, y1):
        B = self.BUCKET
        return (
            (bx, by)
            for bx in range(int(math.floor(x0 / B)), int(math.floor(x1 / B)) + 1)
            for by in range(int(math.floor(y0 / B)), int(math.floor(y1 / B)) + 1)
        )

    def add_pad(self, wx, wy, pw, ph, rot, shape, is_th, net):
        idx = len(self.pads)
        r = math.hypot(pw, ph) / 2.0 + 0.35
        self.pads.append((wx, wy, pw, ph, rot, shape, is_th, net))
        for k in self._keys(wx - r, wy - r, wx + r, wy + r):
            self.pad_b.setdefault(k, []).append(idx)

    def add_via(self, vx, vy, sz, net):
        idx = len(self.vias)
        r = sz / 2.0 + 0.35
        self.vias.append((vx, vy, sz / 2.0, net))
        for k in self._keys(vx - r, vy - r, vx + r, vy + r):
            self.via_b.setdefault(k, []).append(idx)

    def add_seg(self, li: int, x1, y1, x2, y2, w, net):
        idx = len(self.segs[li])
        hw = w / 2.0
        self.segs[li].append((x1, y1, x2, y2, hw, net))
        m = hw + 0.35
        for k in self._keys(min(x1, x2) - m, min(y1, y2) - m, max(x1, x2) + m, max(y1, y2) + m):
            self.seg_b[li].setdefault(k, []).append(idx)

    def seg_clear(self, li: int, x1, y1, x2, y2, hw: float, net: str, clr: float = MIN_CLR) -> bool:
        seen = set()
        m = hw + clr + 0.30
        x0, y0, xM, yM = min(x1, x2) - m, min(y1, y2) - m, max(x1, x2) + m, max(y1, y2) + m
        # 1. Pads
        for k in self._keys(x0, y0, xM, yM):
            for idx in self.pad_b.get(k, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                wx, wy, pw, ph, rot, shp, is_th, pn = self.pads[idx]
                if (not is_th and li != 0) or pn == net:
                    continue
                if dist_seg_pad(x1, y1, x2, y2, wx, wy, pw, ph, rot, shp) < hw + clr:
                    return False
        # 2. Vias
        seen.clear()
        for k in self._keys(x0, y0, xM, yM):
            for idx in self.via_b.get(k, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                vx, vy, vr, vn = self.vias[idx]
                if vn == net:
                    continue
                if dist_pt_seg(vx, vy, x1, y1, x2, y2) < vr + hw + clr:
                    return False
        # 3. Same-layer segs
        seen.clear()
        for k in self._keys(x0, y0, xM, yM):
            for idx in self.seg_b[li].get(k, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                ax1, ay1, ax2, ay2, ahw, an = self.segs[li][idx]
                if an == net:
                    continue
                if dist_seg_seg(x1, y1, x2, y2, ax1, ay1, ax2, ay2) < hw + ahw + clr:
                    return False
        return True

    def via_clear(self, vx: float, vy: float, vr: float, net: str, clr: float = MIN_CLR) -> bool:
        m = vr + clr + 0.30
        seen = set()
        for k in self._keys(vx - m, vy - m, vx + m, vy + m):
            for idx in self.pad_b.get(k, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                wx, wy, pw, ph, rot, shp, is_th, pn = self.pads[idx]
                if pn == net:
                    continue
                d = max(0.0, math.hypot(vx - wx, vy - wy) - max(pw, ph) / 2.0) if shp == "circle" else dist_pt_rot_rect(vx, vy, wx, wy, pw, ph, rot)
                if d < vr + clr:
                    return False
        seen.clear()
        for k in self._keys(vx - m, vy - m, vx + m, vy + m):
            for idx in self.via_b.get(k, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                ux, uy, ur, un = self.vias[idx]
                if un == net:
                    continue
                if math.hypot(vx - ux, vy - uy) < vr + ur + clr:
                    return False
        for li in (0, 1, 2):
            seen.clear()
            for k in self._keys(vx - m, vy - m, vx + m, vy + m):
                for idx in self.seg_b[li].get(k, ()):
                    if idx in seen:
                        continue
                    seen.add(idx)
                    ax1, ay1, ax2, ay2, ahw, an = self.segs[li][idx]
                    if an == net:
                        continue
                    if dist_pt_seg(vx, vy, ax1, ay1, ax2, ay2) < vr + ahw + clr:
                        return False
        return True


def autoroute_board(name: str, bw: float, bh: float, parts: List[bp.Part]):
    t0 = time.time()
    tracks: list = []
    vias: list = []
    sp = SpatialIndex()

    # Keep component extra_vias (verified 0 shorts!)
    for p in parts:
        for dx, dy, vn, sz, dr in p.extra_vias:
            rad = math.radians(-p.rot)
            vx = p.x + dx * math.cos(rad) - dy * math.sin(rad)
            vy = p.y + dx * math.sin(rad) + dy * math.cos(rad)
            vias.append((vx, vy, sz, dr, vn))
            sp.add_via(vx, vy, sz, vn)

    for p in parts:
        for pd in p.pads:
            wx, wy = p.world_pad(pd)
            sp.add_pad(wx, wy, pd.w, pd.h, p.rot, pd.shape, pd.ptype == "thru_hole",
                       pd.net or f"__NC_{p.ref}_{pd.num}")

    def add_track(x1, y1, x2, y2, w, li, net):
        tracks.append((round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3), w, LAYER_NAMES[li], net))
        sp.add_seg(li, x1, y1, x2, y2, w, net)

    def add_via(vx, vy, sz, dr, net):
        vias.append((round(vx, 3), round(vy, 3), sz, dr, net))
        sp.add_via(vx, vy, sz, net)

    # Identify single-pin nets (skip routing)
    pad_count_by_net: Dict[str, int] = {}
    for p in parts:
        for pd in p.pads:
            if pd.net:
                pad_count_by_net[pd.net] = pad_count_by_net.get(pd.net, 0) + 1
    single_nets = {n for n, c in pad_count_by_net.items() if c < 2}

    # Build quick list of SMD pads to escape to GND/PGND or signal fanout
    def find_escape_stub(wx, wy, net, cx_body, cy_body, need_via=True, stub_w=SIG_W, via_sz=VIA_SZ, clr=MIN_CLR, stagger_odd=False, loose_via_pad=0.0):
        dx, dy = wx - cx_body, wy - cy_body
        # Snap outward vector to dominant orthogonal axis for 0.5 mm pitch ICs (clears neighbors!)
        if abs(dx) >= abs(dy):
            ux, uy = (1.0 if dx >= 0 else -1.0), 0.0
        else:
            ux, uy = 0.0, (1.0 if dy >= 0 else -1.0)
        # First check directly on pad (great for large GND/PGND pads >= 1.2 mm)
        if need_via and not stagger_odd and sp.via_clear(wx, wy, via_sz / 2.0 + loose_via_pad, net, clr):
            return [(wx, wy)]
        dists = (1.85, 2.85, 3.85, 4.9, 1.0, 0.7, 5.9) if stagger_odd else (0.95, 2.0, 3.0, 4.0, 5.0, 0.65, 6.0)
        # 1. Straight outward + fanout angles
        for dist in dists:
            for ang in (0, 12, -12, 25, -25, 40, -40, 60, -60, 80, -80, 100, -100, 130, -130, 160, -160, 180):
                ar = math.radians(ang)
                rx = ux * math.cos(ar) - uy * math.sin(ar)
                ry = ux * math.sin(ar) + uy * math.cos(ar)
                vx = round((wx + rx * dist) * 4.0) / 4.0
                vy = round((wy + ry * dist) * 4.0) / 4.0
                if not (2.0 <= vx <= bw - 2.0 and 2.0 <= vy <= bh - 2.0):
                    continue
                if need_via and not sp.via_clear(vx, vy, via_sz / 2.0 + loose_via_pad, net, clr):
                    continue
                if sp.seg_clear(0, wx, wy, vx, vy, stub_w / 2.0, net, clr):
                    return [(wx, wy), (vx, vy)]
        # 2. Two-segment dogleg: step straight perpendicular out FIRST, then fan laterally!
        px_lat, py_lat = -uy, ux
        fwds = (1.8, 2.7, 3.7, 4.8, 1.0, 0.7, 6.0) if stagger_odd else (0.85, 1.5, 2.3, 3.2, 4.1, 5.2, 6.2)
        for fwd in fwds:
            mx = round((wx + ux * fwd) * 4.0) / 4.0
            my = round((wy + uy * fwd) * 4.0) / 4.0
            if not (2.0 <= mx <= bw - 2.0 and 2.0 <= my <= bh - 2.0):
                continue
            if not sp.seg_clear(0, wx, wy, mx, my, stub_w / 2.0, net, clr):
                continue
            if need_via and sp.via_clear(mx, my, via_sz / 2.0 + loose_via_pad, net, clr):
                return [(wx, wy), (mx, my)]
            for lat in (0.5, -0.5, 1.0, -1.0, 1.5, -1.5, 2.2, -2.2, 3.0, -3.0, 4.0, -4.0, 5.2, -5.2):
                for f2 in (0.0, 0.5, 1.0, 1.8):
                    vx = round((mx + px_lat * lat + ux * f2) * 4.0) / 4.0
                    vy = round((my + py_lat * lat + uy * f2) * 4.0) / 4.0
                    if not (2.0 <= vx <= bw - 2.0 and 2.0 <= vy <= bh - 2.0):
                        continue
                    if need_via and not sp.via_clear(vx, vy, via_sz / 2.0 + loose_via_pad, net, clr):
                        continue
                    if sp.seg_clear(0, mx, my, vx, vy, stub_w / 2.0, net, clr):
                        return [(wx, wy), (mx, my), (vx, vy)]
        return None

    def commit_escape(path_pts, net, stub_w, via_sz, via_dr):
        for k in range(len(path_pts) - 1):
            add_track(path_pts[k][0], path_pts[k][1], path_pts[k+1][0], path_pts[k+1][1], stub_w, 0, net)
        vx, vy = path_pts[-1]
        add_via(vx, vy, via_sz, via_dr, net)
        return (vx, vy)

    # Step 1A: Escape ALL SMD GND and PGND pads cleanly with drop-vias to plane!
    gnd_miss = 0
    for p in parts:
        for pd in p.pads:
            if pd.net not in ("GND", "PGND") or pd.ptype != "smd":
                continue
            wx, wy = p.world_pad(pd)
            if any(vn == pd.net and math.hypot(vx - wx, vy - wy) <= max(pd.w, pd.h) / 2.0 + sz / 2.0
                   for vx, vy, sz, dr, vn in vias):
                continue
            res = find_escape_stub(wx, wy, pd.net, p.x, p.y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ)
            if res is not None:
                commit_escape(res, pd.net, ESC_W, FINE_VIA_SZ, FINE_VIA_DR)
            else:
                gnd_miss += 1

    # Also build escape map (pad_key -> (x, y, li_mask: 0=F.Cu only, -1=all layers))
    pad_anchor: Dict[Tuple[str, str], Tuple[float, float, int]] = {}

    # Step 1B: Pre-fanout ALL fine-pitch IC pins (U1, U2, U4, U7, U9, J10...) with STAGGERED rings
    # so inner pins always have wide routing channels between outer vias on In2.Cu & B.Cu!
    for p in sorted(parts, key=lambda x: -len(x.pads)):
        if len(p.pads) < 10:
            continue
        for pi_idx, pd in enumerate(p.pads):
            if not pd.net or pd.net in ("GND", "PGND") or pd.net in single_nets or pd.ptype != "smd":
                continue
            wx, wy = p.world_pad(pd)
            if any(vn == pd.net and math.hypot(vx - wx, vy - wy) <= max(pd.w, pd.h) / 2.0 + sz / 2.0
                   for vx, vy, sz, dr, vn in vias):
                continue
            odd = (pi_idx % 2 == 1)
            res = find_escape_stub(wx, wy, pd.net, p.x, p.y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ, stagger_odd=odd, loose_via_pad=0.18)
            if res is None:
                res = find_escape_stub(wx, wy, pd.net, p.x, p.y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ, stagger_odd=odd, loose_via_pad=0.0)
            if res is not None:
                vx, vy = commit_escape(res, pd.net, ESC_W, FINE_VIA_SZ, FINE_VIA_DR)
                pad_anchor[(p.ref, pd.num)] = (vx, vy, -1)

    def get_pad_entry(p: bp.Part, pd: bp.PadDef) -> Tuple[float, float, bool]:
        """Returns (x, y, is_thru_hole_or_via_backed)."""
        key = (p.ref, pd.num)
        if key in pad_anchor:
            x, y, m = pad_anchor[key]
            return (x, y, m == -1)
        wx, wy = p.world_pad(pd)
        if pd.ptype == "thru_hole":
            pad_anchor[key] = (wx, wy, -1)
            return (wx, wy, True)
        # Check if already hit by an extra_via of same net
        for vx, vy, sz, dr, vn in vias:
            if vn == pd.net and math.hypot(vx - wx, vy - wy) <= max(pd.w, pd.h) / 2.0 + sz / 2.0:
                pad_anchor[key] = (vx, vy, -1)
                return (vx, vy, True)
        pad_anchor[key] = (wx, wy, 0)
        return (wx, wy, False)

    def ensure_via_escape(p: bp.Part, pd: bp.PadDef, target_x: float, target_y: float) -> Optional[Tuple[float, float]]:
        key = (p.ref, pd.num)
        wx, wy = p.world_pad(pd)
        if pad_anchor.get(key, (0, 0, 0))[2] == -1:
            return pad_anchor[key][:2]
        res = find_escape_stub(wx, wy, pd.net, p.x, p.y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ)
        if res is None:
            res = find_escape_stub(wx, wy, pd.net, 2 * wx - target_x, 2 * wy - target_y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ)
        if res is None:
            return None
        vx, vy = commit_escape(res, pd.net, ESC_W, FINE_VIA_SZ, FINE_VIA_DR)
        pad_anchor[key] = (vx, vy, -1)
        return (vx, vy)

    # 3-layer exact-checked A* router
    def route_pair(ax: float, ay: float, a_th: bool, bx: float, by: float, b_th: bool,
                   net: str, w: float, grid: float = GRID, max_exp: int = 24000,
                   allow_fcu_only: bool = False) -> Optional[List[Tuple[int, float, float]]]:
        hw = w / 2.0
        # Snap start/end directly onto grid with exact-checked micro-stub from exact pad coords
        W_g = int(bw / grid) + 1
        H_g = int(bh / grid) + 1

        # Build start/goal grid anchors
        def anchor_opts(px, py, is_th):
            opts = []
            layers = (0, 1, 2) if is_th else (0,)
            gx0, gy0 = gcoord(px, grid), gcoord(py, grid)
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                gx, gy = gx0 + dx, gy0 + dy
                if gx < 3 or gy < 3 or gx >= W_g - 3 or gy >= H_g - 3:
                    continue
                sx, sy = mcoord(gx, grid), mcoord(gy, grid)
                if abs(sx - px) > grid * 1.3 or abs(sy - py) > grid * 1.3:
                    continue
                for li in layers:
                    if math.hypot(sx - px, sy - py) < 0.01 or sp.seg_clear(li, px, py, sx, sy, hw, net, MIN_CLR):
                        opts.append((li, gx, gy, sx, sy))
                if opts:
                    break
            return opts

        s_opts = anchor_opts(ax, ay, a_th)
        g_opts = anchor_opts(bx, by, b_th)
        if not s_opts or not g_opts:
            return None

        goal_set = {(li, gx, gy): (sx, sy) for li, gx, gy, sx, sy in g_opts}
        gx_t, gy_t = g_opts[0][1], g_opts[0][2]

        open_q = []
        gscore = {}
        came = {}
        start_meta = {}
        for li, gx, gy, sx, sy in s_opts:
            st = (li, gx, gy)
            gscore[st] = 0.0
            start_meta[st] = (sx, sy)
            h = (abs(gx - gx_t) + abs(gy - gy_t)) * 1.08
            heapq.heappush(open_q, (h, st))

        # Memoize exact clearance checks for this single route call
        seg_ok_cache: Dict[Tuple[int, int, int, int, int], bool] = {}
        via_ok_cache: Dict[Tuple[int, int], bool] = {}

        def can_step(li, x1, y1, x2, y2):
            k = (li, x1, y1, x2, y2)
            v = seg_ok_cache.get(k)
            if v is None:
                v = sp.seg_clear(li, mcoord(x1, grid), mcoord(y1, grid), mcoord(x2, grid), mcoord(y2, grid), hw, net, MIN_CLR)
                seg_ok_cache[k] = v
            return v

        def can_via(gx, gy):
            k = (gx, gy)
            v = via_ok_cache.get(k)
            if v is None:
                v = sp.via_clear(mcoord(gx, grid), mcoord(gy, grid), VIA_SZ / 2.0, net, MIN_CLR)
                via_ok_cache[k] = v
            return v

        layers_allowed = (0,) if allow_fcu_only else (0, 1, 2)
        exp = 0
        hit = None
        while open_q and exp < max_exp:
            _, cur = heapq.heappop(open_q)
            if cur in goal_set:
                hit = cur
                break
            exp += 1
            cl, cx, cy = cur
            cg = gscore[cur]

            # 4 orthogonal planar steps
            dirs = (
                (cx + 1, cy, 1.0 if cl in (0, 1) else 1.4),
                (cx - 1, cy, 1.0 if cl in (0, 1) else 1.4),
                (cx, cy + 1, 1.0 if cl in (0, 2) else 1.4),
                (cx, cy - 1, 1.0 if cl in (0, 2) else 1.4),
            )
            for nx, ny, cost in dirs:
                if nx < 3 or ny < 3 or nx >= W_g - 3 or ny >= H_g - 3:
                    continue
                nst = (cl, nx, ny)
                ng = cg + cost
                if ng >= gscore.get(nst, 1e18):
                    continue
                if nst not in goal_set and not can_step(cl, cx, cy, nx, ny):
                    continue
                if nst in goal_set and not can_step(cl, cx, cy, nx, ny):
                    continue
                gscore[nst] = ng
                came[nst] = cur
                h = (abs(nx - gx_t) + abs(ny - gy_t)) * 1.08
                heapq.heappush(open_q, (ng + h, nst))

            # Layer transition vias
            if not allow_fcu_only:
                for nl in layers_allowed:
                    if nl == cl:
                        continue
                    nst = (nl, cx, cy)
                    ng = cg + (3.8 if cl == 0 or nl == 0 else 3.2)
                    if ng >= gscore.get(nst, 1e18):
                        continue
                    if not can_via(cx, cy):
                        continue
                    gscore[nst] = ng
                    came[nst] = cur
                    h = (abs(cx - gx_t) + abs(cy - gy_t)) * 1.08
                    heapq.heappush(open_q, (ng + h, nst))

        if hit is None:
            return None

        raw = []
        c = hit
        while c in came:
            raw.append(c)
            c = came[c]
        raw.append(c)
        raw.reverse()

        # Build exact polyline (li, x_mm, y_mm) with true pad start/end points
        pts = [(raw[0][0], ax, ay)]
        sx0, sy0 = start_meta[raw[0]]
        if math.hypot(sx0 - ax, sy0 - ay) > 0.005:
            pts.append((raw[0][0], sx0, sy0))
        for li, gx, gy in raw[1:]:
            pts.append((li, mcoord(gx, grid), mcoord(gy, grid)))
        if math.hypot(pts[-1][1] - bx, pts[-1][2] - by) > 0.005:
            pts.append((raw[-1][0], bx, by))
        return pts

    def commit_pts(pts: List[Tuple[int, float, float]], net: str, w: float):
        if len(pts) < 2:
            return
        run_l, run_x, run_y = pts[0]
        prev_l, prev_x, prev_y = run_l, run_x, run_y
        for li, x, y in pts[1:]:
            if li != prev_l:
                if math.hypot(prev_x - run_x, prev_y - run_y) > 0.005:
                    add_track(run_x, run_y, prev_x, prev_y, w, run_l, net)
                add_via(prev_x, prev_y, VIA_SZ, VIA_DR, net)
                run_l, run_x, run_y = li, prev_x, prev_y
            else:
                dx1, dy1 = prev_x - run_x, prev_y - run_y
                dx2, dy2 = x - prev_x, y - prev_y
                if (abs(dx1) > 1e-4 and abs(dy2) > 1e-4) or (abs(dy1) > 1e-4 and abs(dx2) > 1e-4):
                    if math.hypot(prev_x - run_x, prev_y - run_y) > 0.005:
                        add_track(run_x, run_y, prev_x, prev_y, w, run_l, net)
                    run_x, run_y = prev_x, prev_y
            prev_l, prev_x, prev_y = li, x, y
        if math.hypot(prev_x - run_x, prev_y - run_y) > 0.005:
            add_track(run_x, run_y, prev_x, prev_y, w, run_l, net)

    # Group non-plane, multi-pad nets and sort: short local nets first, then buses!
    net_pads: Dict[str, List[Tuple[bp.Part, bp.PadDef]]] = {}
    for p in parts:
        for pd in p.pads:
            if not pd.net or pd.net in ("GND", "PGND") or pd.net in single_nets:
                continue
            net_pads.setdefault(pd.net, []).append((p, pd))

    def net_priority(item):
        net, plist = item
        xs = [p.world_pad(pd)[0] for p, pd in plist]
        ys = [p.world_pad(pd)[1] for p, pd in plist]
        span = (max(xs) - min(xs)) + (max(ys) - min(ys))
        is_pwr = 0 if net in PWR_NETS else 1
        return (is_pwr, len(plist), span)

    ordered = sorted(net_pads.items(), key=net_priority)
    routed_links = 0
    failed_links = []

    for net, plist in ordered:
        # Build MST edges among pads of this net
        coords = [get_pad_entry(p, pd) for p, pd in plist]
        linked = {0}
        while len(linked) < len(plist):
            best = (1e18, -1, -1)
            for i in linked:
                for j in range(len(plist)):
                    if j in linked:
                        continue
                    d = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
                    if d < best[0]:
                        best = (d, i, j)
            _, i, j = best
            pi, pdi = plist[i]
            pj, pdj = plist[j]
            ax, ay, ath = coords[i]
            bx, by, bth = coords[j]

            pts = None
            chosen_w = SIG_W
            # Try wider power trace first for power nets when clear!
            widths = (PWR_W, 0.45, 0.25, SIG_W) if net in PWR_NETS else (0.22, SIG_W)
            for w in widths:
                # 1. Direct F.Cu fast path (zero vias!) for short links
                if math.hypot(bx - ax, by - ay) < 18.0:
                    pts = route_pair(ax, ay, ath, bx, by, bth, net, w, grid=GRID, max_exp=4000, allow_fcu_only=True)
                    if pts:
                        chosen_w = w
                        break
                # 2. Full 3-layer route (ensure SMD pins have clean escape vias if direct F.Cu fails)
                ea_x, ea_y, ea_th = ax, ay, ath
                eb_x, eb_y, eb_th = bx, by, bth
                pts = route_pair(ea_x, ea_y, ea_th, eb_x, eb_y, eb_th, net, w, grid=GRID, max_exp=26000)
                if pts:
                    chosen_w = w
                    break
                # Try escaping SMD endpoints to vias so In2/B.Cu become immediately accessible
                if not ea_th and w == widths[-1]:
                    esc = ensure_via_escape(pi, pdi, bx, by)
                    if esc:
                        ea_x, ea_y, ea_th = esc[0], esc[1], True
                        coords[i] = (ea_x, ea_y, True)
                if not eb_th and w == widths[-1]:
                    esc = ensure_via_escape(pj, pdj, ax, ay)
                    if esc:
                        eb_x, eb_y, eb_th = esc[0], esc[1], True
                        coords[j] = (eb_x, eb_y, True)
                if ea_th or eb_th:
                    pts = route_pair(ea_x, ea_y, ea_th, eb_x, eb_y, eb_th, net, w, grid=GRID, max_exp=32000)
                    if pts:
                        chosen_w = w
                        break

            # 3. Fine 0.25 mm grid rescue near dense LQFP-48 / VQFN-36 pins!
            if not pts:
                ea_x, ea_y, ea_th = coords[i]
                eb_x, eb_y, eb_th = coords[j]
                pts = route_pair(ea_x, ea_y, ea_th, eb_x, eb_y, eb_th, net, 0.12, grid=0.25, max_exp=120000)
                if pts:
                    chosen_w = 0.12
            # 4. Also try escaping unescaped endpoints from original pad coords on fine grid
            if not pts:
                wxa, wya = pi.world_pad(pdi)
                wxb, wyb = pj.world_pad(pdj)
                pts = route_pair(wxa, wya, pdi.ptype == "thru_hole", wxb, wyb, pdj.ptype == "thru_hole", net, 0.12, grid=0.25, max_exp=120000)
                if pts:
                    chosen_w = 0.12

            if pts:
                commit_pts(pts, net, chosen_w)
                routed_links += 1
            else:
                failed_links.append((net, f"{pi.ref}.{pdi.num}", f"{pj.ref}.{pdj.num}"))
            linked.add(j)

    # Final strict GND/PGND retry for any pad missed earlier
    comps = build_net_components(parts, tracks, vias)
    for gnet in ("GND", "PGND"):
        islands = comps.get(gnet, [])
        if len(islands) > 1:
            for isl in islands:
                if any(nd[5] for nd in isl):
                    continue
                for nd in isl:
                    ref, num = nd[1].split(".")
                    p = next(x for x in parts if x.ref == ref)
                    pd = next(x for x in p.pads if x.num == num)
                    res = find_escape_stub(nd[2], nd[3], gnet, p.x, p.y, need_via=True, stub_w=ESC_W, via_sz=FINE_VIA_SZ)
                    if res:
                        commit_escape(res, gnet, ESC_W, FINE_VIA_SZ, FINE_VIA_DR)
                        break

    # Strict final audits!
    final_comps = build_net_components(parts, tracks, vias)
    fully_ok = sum(1 for n, cl in final_comps.items() if len(cl) <= 1)
    incomplete = [(n, len(cl)) for n, cl in final_comps.items() if len(cl) > 1]
    shorts = audit_shorts(parts, tracks, vias, clr=AUDIT_CLR)
    dt = time.time() - t0
    print(f"[{name}] {dt:.1f}s | Links: {routed_links} ok, {len(failed_links)} fail (gnd_miss={gnd_miss}) | Tracks: {len(tracks)}, Vias: {len(vias)}")
    print(f"[{name}] AUDIT: {fully_ok}/{len(final_comps)} nets 100% CONNECTED | Incomplete: {len(incomplete)} | Short/Clr(<{AUDIT_CLR}mm): {len(shorts)}")
    for n, k in incomplete[:12]:
        print(f"   !! incomplete: {n} ({k} islands)")
    for fl in failed_links[:12]:
        print(f"   !! unrouted link: {fl}")
    for s in shorts[:12]:
        print(f"   !! short: {s}")
    return tracks, vias, len(final_comps), len(incomplete), len(failed_links), len(shorts)


def regenerate_all():
    configs = [
        ("v1", "v1.0_Single", bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR, "stm32_solar_pmb", "stm32_solar_pmb_gerbers_v1.0.zip", bp.build_parts),
        ("v2", "v2.0_Dual", b2.V2_W, b2.V2_H, b2.V2_R, b2.V2_DIR, b2.V2_GERB, "stm32_solar_pmb_v2", "stm32_solar_pmb_v2_gerbers.zip", b2.build_v2_parts),
        ("v3", "v3.0_Tracer60V", b3.V3_W, b3.V3_H, b3.V3_R, b3.V3_DIR, b3.V3_GERB, "stm32_solar_pmb_v3", "stm32_solar_pmb_v3_gerbers.zip", b3.build_v3_parts),
    ]
    ow, oh, orad, oout, ogerb = bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR
    only = None
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only = set(a.split("=", 1)[1].split(","))
    summary = {}
    for cid, label, w, h, r, odir, gdir, kprefix, zname, fn_parts in configs:
        if only is not None and cid not in only:
            continue
        bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = w, h, r, odir, gdir
        eg.OUT_DIR = odir
        parts = fn_parts()
        tracks, vias, tot_nets, inc_cnt, fail_cnt, short_cnt = autoroute_board(label, w, h, parts)

        cache_path = os.path.join(odir, f"routed_{cid}.json")
        with open(cache_path, "w") as f:
            json.dump({
                "tracks": tracks, "vias": vias,
                "tot_nets": tot_nets, "incomplete": inc_cnt,
                "fallback": fail_cnt, "shorts": short_cnt,
            }, f)

        bp.write_kicad_pro()
        bp.write_kicad_pcb(parts, tracks, vias)
        bp.write_kicad_sch(parts)
        bp.write_bom_and_cpl(parts)
        if kprefix != "stm32_solar_pmb":
            for ext in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
                os.replace(os.path.join(odir, f"stm32_solar_pmb{ext}"), os.path.join(odir, f"{kprefix}{ext}"))
        _, _, hits, zpath = eg.export_gerbers(parts, tracks, vias)
        dst_z = os.path.join(odir, zname)
        if os.path.abspath(zpath) != os.path.abspath(dst_z):
            os.replace(zpath, dst_z)
        if cid == "v3":
            b3.write_v3_schematic_svg(parts)
        summary[cid] = {
            "tot": tot_nets, "inc": inc_cnt, "tracks": len(tracks),
            "vias": len(vias), "drills": hits, "fb": fail_cnt, "shorts": short_cnt,
        }

    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = ow, oh, orad, oout, ogerb
    eg.OUT_DIR = oout
    print("\n=== SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v['tot']-v['inc']}/{v['tot']} nets connected | {v['tracks']} trk | {v['vias']} via | {v['drills']} drills | unrouted_links={v['fb']} | shorts={v['shorts']}")


if __name__ == "__main__":
    regenerate_all()
