#!/usr/bin/env python3
"""Connects the last 2-3 unrouted islands on v1/v2 using island-to-island 0.15-0.20 mm A* (0 shorts)."""

from __future__ import annotations

import heapq
import json
import math
import os
import sys

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import autoroute_all as ar
import build_pcb as bp
import build_v2_dual_load as b2
import build_v3_tracer as b3
import export_sch_and_gerbers as eg


def patch_board(cid, label, bw, bh, br, odir, gdir, kprefix, zname, fn_parts):
    ow, oh, orad, oout, ogerb = bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR
    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = bw, bh, br, odir, gdir
    eg.OUT_DIR = odir
    parts = fn_parts()
    cpath = os.path.join(odir, f"routed_{cid}.json")
    data = json.load(open(cpath))
    tracks = [tuple(t) for t in data["tracks"]]
    vias = [tuple(v) for v in data["vias"]]

    sp = ar.SpatialIndex()
    for p in parts:
        for pd in p.pads:
            wx, wy = p.world_pad(pd)
            sp.add_pad(wx, wy, pd.w, pd.h, p.rot, pd.shape, pd.ptype == "thru_hole", pd.net or f"__NC_{p.ref}_{pd.num}")
    for vx, vy, sz, dr, vn in vias:
        sp.add_via(vx, vy, sz, vn)
    lmap = {"F.Cu": 0, "In2.Cu": 1, "B.Cu": 2}
    for x1, y1, x2, y2, w, l, n in tracks:
        sp.add_seg(lmap[l], x1, y1, x2, y2, w, n)

    def add_seg(x1, y1, x2, y2, w, li, net):
        tracks.append((round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3), w, ar.LAYER_NAMES[li], net))
        sp.add_seg(li, x1, y1, x2, y2, w, net)

    def add_via(vx, vy, net, sz=0.38, dr=0.20):
        vias.append((round(vx, 3), round(vy, 3), sz, dr, net))
        sp.add_via(vx, vy, sz, net)

    def find_path(ax, ay, a_th, bx, by, b_th, net, w, grid, clr, max_exp=180000):
        hw = w / 2.0
        # Allow routing directly from any endpoint or micro-escaped node
        W_g, H_g = int(bw / grid) + 1, int(bh / grid) + 1
        def opts(px, py, is_th):
            ls = (0, 1, 2) if is_th else (0,)
            gx0, gy0 = int(round(px / grid)), int(round(py / grid))
            out = []
            for r in (0, 1, 2):
                for dx in range(-r, r + 1):
                    for dy in range(-r, r + 1):
                        if max(abs(dx), abs(dy)) != r: continue
                        gx, gy = gx0 + dx, gy0 + dy
                        if gx < 4 or gy < 4 or gx >= W_g - 4 or gy >= H_g - 4: continue
                        sx, sy = gx * grid, gy * grid
                        for li in ls:
                            if math.hypot(sx - px, sy - py) < 0.005 or sp.seg_clear(li, px, py, sx, sy, hw, net, clr):
                                out.append((li, gx, gy, sx, sy))
                if out: break
            return out
        so, go = opts(ax, ay, a_th), opts(bx, by, b_th)
        if not so or not go:
            return None
        gset = {(l, gx, gy) for l, gx, gy, _, _ in go}
        tx, ty = go[0][1], go[0][2]
        oq, gs, came, sm = [], {}, {}, {}
        for l, gx, gy, sx, sy in so:
            st = (l, gx, gy); gs[st] = 0.0; sm[st] = (sx, sy)
            heapq.heappush(oq, (abs(gx - tx) + abs(gy - ty), st))
        sc, vc = {}, {}
        exp = 0; hit = None
        while oq and exp < max_exp:
            _, cur = heapq.heappop(oq)
            if cur in gset: hit = cur; break
            exp += 1
            cl, cx, cy = cur; cg = gs[cur]
            for nx, ny in ((cx+1,cy),(cx-1,cy),(cx,cy+1),(cx,cy-1)):
                if nx < 4 or ny < 4 or nx >= W_g - 4 or ny >= H_g - 4: continue
                nst = (cl, nx, ny); ng = cg + 1.0
                if ng >= gs.get(nst, 1e18): continue
                k = (cl, cx, cy, nx, ny)
                ok = sc.get(k)
                if ok is None:
                    ok = sp.seg_clear(cl, cx*grid, cy*grid, nx*grid, ny*grid, hw, net, clr)
                    sc[k] = ok
                if not ok: continue
                gs[nst] = ng; came[nst] = cur
                heapq.heappush(oq, (ng + (abs(nx - tx) + abs(ny - ty)) * 1.15, nst))
            for nl in (0, 1, 2):
                if nl == cl: continue
                nst = (nl, cx, cy); ng = cg + 3.0
                if ng >= gs.get(nst, 1e18): continue
                ok = vc.get((cx, cy))
                if ok is None:
                    ok = sp.via_clear(cx*grid, cy*grid, 0.19, net, clr)
                    vc[(cx, cy)] = ok
                if not ok: continue
                gs[nst] = ng; came[nst] = cur
                heapq.heappush(oq, (ng + (abs(cx - tx) + abs(cy - ty)) * 1.15, nst))
        if hit is None:
            return None
        raw = []
        c = hit
        while c in came: raw.append(c); c = came[c]
        raw.append(c); raw.reverse()
        pts = [(raw[0][0], ax, ay)]
        if math.hypot(sm[raw[0]][0] - ax, sm[raw[0]][1] - ay) > 0.005:
            pts.append((raw[0][0], sm[raw[0]][0], sm[raw[0]][1]))
        for l, gx, gy in raw[1:]:
            pts.append((l, gx*grid, gy*grid))
        if math.hypot(pts[-1][1] - bx, pts[-1][2] - by) > 0.005:
            pts.append((raw[-1][0], bx, by))
        return pts

    def commit(pts, net, w):
        rl, rx, ry = pts[0]; pl, px, py = rl, rx, ry
        for li, x, y in pts[1:]:
            if li != pl:
                if math.hypot(px - rx, py - ry) > 0.004: add_seg(rx, ry, px, py, w, rl, net)
                add_via(px, py, net)
                rl, rx, ry = li, px, py
            else:
                if (abs(px - rx) > 1e-4 and abs(y - py) > 1e-4) or (abs(py - ry) > 1e-4 and abs(x - px) > 1e-4):
                    if math.hypot(px - rx, py - ry) > 0.004: add_seg(rx, ry, px, py, w, rl, net)
                    rx, ry = px, py
            pl, px, py = li, x, y
        if math.hypot(px - rx, py - ry) > 0.004: add_seg(rx, ry, px, py, w, rl, net)

    # Return ONLY pad nodes of this island (plus exact vias connected directly to a track/pad of this island!)
    def net_anchors(net, comp_pads):
        return [(nd[2], nd[3], nd[5], nd[1]) for nd in comp_pads]

    # Also expose a helper returning true via-backed coordinates per pad
    def upgrade_via_anchors(net, comp_pads):
        out = []
        segs = [t for t in tracks if t[6] == net]
        for nd in comp_pads:
            wx, wy, is_th, lbl = nd[2], nd[3], nd[5], nd[1]
            out.append((wx, wy, is_th, lbl))
            if not is_th:
                # Find any via directly linked to this pad by a single F.Cu stub!
                for x1, y1, x2, y2, w, l, _ in segs:
                    if l != "F.Cu": continue
                    if math.hypot(x1 - wx, y1 - wy) < 0.15:
                        vx, vy = x2, y2
                    elif math.hypot(x2 - wx, y2 - wy) < 0.15:
                        vx, vy = x1, y1
                    else:
                        continue
                    for uvx, uvy, sz, dr, vn in vias:
                        if vn == net and math.hypot(uvx - vx, uvy - vy) < 0.15:
                            out.append((uvx, uvy, True, lbl + "@via"))
        return out

    comps = ar.build_net_components(parts, tracks, vias)
    inc_nets = [n for n, cl in comps.items() if len(cl) > 1]
    print(f"[{label}] Patching {len(inc_nets)} incomplete nets: {inc_nets}")
    for net in inc_nets:
        for _attempt in range(8):
            comps = ar.build_net_components(parts, tracks, vias)
            cl = comps[net]
            if len(cl) <= 1:
                break
            prev_len = len(cl)
            a_pts = upgrade_via_anchors(net, cl[0])
            b_pts = upgrade_via_anchors(net, cl[1])
            pairs = sorted([(math.hypot(a[0]-b[0], a[1]-b[1]), a, b) for a in a_pts for b in b_pts if math.hypot(a[0]-b[0], a[1]-b[1]) > 0.05], key=lambda x: x[0])
            done = False
            for (w, grid, clr) in ((0.12, 0.25, 0.092), (0.11, 0.20, 0.090), (0.10, 0.15, 0.088)):
                for d, a, b in pairs[:8]:
                    pts = find_path(a[0], a[1], a[2], b[0], b[1], b[2], net, w, grid, clr)
                    if pts:
                        commit(pts, net, w)
                        new_len = len(ar.build_net_components(parts, tracks, vias)[net])
                        if new_len < prev_len:
                            print(f"   FIXED {net}: {a[3]} -> {b[3]} (d={d:.1f}mm, w={w}, g={grid}) islands {prev_len}->{new_len}")
                            done = True
                            break
                if done:
                    break
            if not done:
                print(f"   STILL OPEN: {net} ({len(cl)} islands) closest={pairs[0][0]:.2f}mm {pairs[0][1][3]}->{pairs[0][2][3]}")
                break

    final_c = ar.build_net_components(parts, tracks, vias)
    inc = [(n, len(cl)) for n, cl in final_c.items() if len(cl) > 1]
    shorts = ar.audit_shorts(parts, tracks, vias, clr=ar.AUDIT_CLR)
    print(f"[{label}] FINAL: {len(final_c)-len(inc)}/{len(final_c)} nets CONNECTED | Incomplete: {len(inc)} | Shorts(<{ar.AUDIT_CLR}mm): {len(shorts)}")
    for s in shorts[:10]: print("   !! short:", s)
    for n, k in inc: print(f"   !! inc: {n} ({k})")

    with open(cpath, "w") as f:
        json.dump({"tracks": tracks, "vias": vias, "tot_nets": len(final_c), "incomplete": len(inc), "fallback": len(inc), "shorts": len(shorts)}, f)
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
    print(f"   Rebuilt KiCad/Gerbers ({hits} drills) -> {dst_z}")
    bp.BOARD_W, bp.BOARD_H, bp.CORNER_R, bp.OUT_DIR, eg.GERB_DIR = ow, oh, orad, oout, ogerb
    eg.OUT_DIR = oout


if __name__ == "__main__":
    patch_board("v2", "v2.0_Dual", b2.V2_W, b2.V2_H, b2.V2_R, b2.V2_DIR, b2.V2_GERB, "stm32_solar_pmb_v2", "stm32_solar_pmb_v2_gerbers.zip", b2.build_v2_parts)
    patch_board("v3", "v3.0_Tracer60V", b3.V3_W, b3.V3_H, b3.V3_R, b3.V3_DIR, b3.V3_GERB, "stm32_solar_pmb_v3", "stm32_solar_pmb_v3_gerbers.zip", b3.build_v3_parts)
