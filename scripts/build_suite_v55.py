#!/usr/bin/env python3
"""
Builds v5.5 release (Star-Ground Tie R_NT1 fix across v1.0, v2.0, v3.0):
  - Updates BOARDS JSON in app_suite_v55.html with R_NT1 (0R 1206 GND<->PGND jumper),
    new F.Cu stubs, new vias, refreshed Gerber layers, drills, and schematic SVGs.
  - Copies all regenerated v1/v2/v3 KiCad, BOM/CPL, SVG, and Gerber ZIPs into APK assets.
  - Rebuilds complete_suite.zip, refreshes FILES sizes, checks JS w/ node --check.
  - Signs STM32_Solar_PMB_v5.5_Suite.apk (versionCode=15, versionName=5.5, same debug.jks).
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import build_pcb as bp
import build_v2_dual_load as b2
import build_v3_tracer as b3
import build_suite_v4_sim as b4
import build_suite_v54 as b54
import make_android_apk as mk

OUT_DIR = b54.OUT_DIR
HTML_V55 = os.path.join(OUT_DIR, "app_suite_v55.html")
PROJ_V55 = os.path.join(OUT_DIR, "android_app_v55")
APK_V55 = os.path.join(OUT_DIR, "STM32_Solar_PMB_v5.5_Suite.apk")


def part_to_json(p: bp.Part) -> dict:
    pads_j = []
    for pd in p.pads:
        wx, wy = p.world_pad(pd)
        pads_j.append({
            "num": pd.num, "wx": round(wx, 3), "wy": round(wy, 3),
            "w": round(pd.w, 3), "h": round(pd.h, 3), "shape": pd.shape,
            "ptype": pd.ptype, "drill": round(pd.drill, 3), "net": pd.net, "rot": p.rot,
        })
    return {
        "ref": p.ref, "val": p.val, "fp": p.fp_name, "mpn": p.mpn, "mfr": p.mfr,
        "block": p.block, "x": round(p.x, 3), "y": round(p.y, 3), "rot": p.rot,
        "bw": round(p.body_w, 3), "bh": round(p.body_h, 3), "dnp": getattr(p, "dnp", False),
        "desc": p.desc, "pads": pads_j,
    }


def build_v55():
    src = open(b54.HTML_V54).read()
    src = src.replace("STM32 Solar PMB Suite v5.4", "STM32 Solar PMB Suite v5.5")
    src = src.replace("STM32 Solar MPPT Suite v5.4", "STM32 Solar MPPT Suite v5.5")

    i_b = src.find("const BOARDS = ")
    j_b = src.find(";\nconst FILES = ")
    assert i_b > 0 and j_b > i_b, "BOARDS block not found"
    boards = json.loads(src[i_b + len("const BOARDS = "):j_b])

    meta = [
        ("v1", bp.build_parts,    OUT_DIR,                              "schematic_full.svg",    "gerbers",              "stm32_solar_pmb",    "stm32_solar_pmb_gerbers_v1.0.zip"),
        ("v2", b2.build_v2_parts, os.path.join(OUT_DIR, "v2_dual_load"), "schematic_full_v2.svg", "v2_dual_load/gerbers", "stm32_solar_pmb_v2", "stm32_solar_pmb_v2_gerbers.zip"),
        ("v3", b3.build_v3_parts, os.path.join(OUT_DIR, "v3_tracer60v"), "schematic_full_v3.svg", "v3_tracer60v/gerbers", "stm32_solar_pmb_v3", "stm32_solar_pmb_v3_gerbers.zip"),
    ]
    for cid, fn, odir, svg_name, grel, kprefix, gzip_name in meta:
        parts = fn()
        rd = json.load(open(os.path.join(odir, f"routed_{cid}.json")))
        tracks_j = [{"x1": round(t[0], 3), "y1": round(t[1], 3), "x2": round(t[2], 3), "y2": round(t[3], 3),
                     "w": round(t[4], 3), "layer": t[5], "net": t[6]} for t in rd["tracks"]]
        vias_j = [{"x": round(v[0], 3), "y": round(v[1], 3), "sz": round(v[2], 3), "dr": round(v[3], 3),
                   "net": v[4]} for v in rd["vias"]]
        b = boards[cid]
        b["parts"] = [part_to_json(p) for p in parts]
        b["tracks"] = tracks_j
        b["vias"] = vias_j
        b["track_count"] = len(tracks_j)
        b["via_count"] = len(vias_j)
        b["drill_count"] = len(vias_j) + sum(1 for p in parts for pd in p.pads if pd.ptype == "thru_hole")
        b["sch_svg"] = open(os.path.join(odir, svg_name)).read()
        b["conn_tot"] = rd["tot_nets"]
        b["conn_ok"] = rd["tot_nets"] - rd["incomplete"]
        b["incomplete"] = rd["incomplete"]
        b["shorts"] = rd["shorts"]
        # Refresh any gerber text layers stored in dict
        gdir = os.path.join(OUT_DIR, grel)
        if isinstance(b.get("gerbers"), dict):
            for gk in list(b["gerbers"].keys()):
                gp = os.path.join(gdir, f"stm32_solar_pmb-{gk}")
                if os.path.isfile(gp):
                    b["gerbers"][gk] = open(gp).read()
        drl_p = os.path.join(gdir, "stm32_solar_pmb-PTH.drl")
        if os.path.isfile(drl_p) and isinstance(b.get("drills"), str):
            b["drills"] = open(drl_p).read()
        print(f"Updated BOARDS[{cid}]: {len(b['parts'])} parts, {b['track_count']} trk, {b['via_count']} via, {b['conn_ok']}/{b['conn_tot']} nets, shorts={b['shorts']}")

    src = src[:i_b] + "const BOARDS = " + json.dumps(boards) + src[j_b:]

    # Copy assets/files and replace updated v1/v2/v3 hardware files
    if os.path.exists(PROJ_V55):
        shutil.rmtree(PROJ_V55)
    pkg_dir = os.path.join(PROJ_V55, "src/com/antigem/stm32solarpmb")
    os.makedirs(pkg_dir, exist_ok=True)
    os.makedirs(os.path.join(PROJ_V55, "res/values"), exist_ok=True)
    files_root = os.path.join(PROJ_V55, "assets/files")
    shutil.copytree(os.path.join(b54.PROJ_V54, "assets/files"), files_root)

    for cid, _, odir, svg_name, _, kprefix, gzip_name in meta:
        dst = os.path.join(files_root, cid)
        for fn in (f"{kprefix}.kicad_pro", f"{kprefix}.kicad_sch", f"{kprefix}.kicad_pcb",
                   svg_name, "bom_jlcpcb.csv", "cpl_jlcpcb.csv", gzip_name):
            shutil.copy2(os.path.join(odir, fn), os.path.join(dst, fn))

    # Rebuild complete_suite.zip
    comp_zip = os.path.join(files_root, "all/stm32_solar_pmb_complete_suite.zip")
    os.remove(comp_zip)
    comp_cnt = 0
    with zipfile.ZipFile(comp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for sub in ("v1", "v2", "v3", "all"):
            sd = os.path.join(files_root, sub)
            for fn in sorted(os.listdir(sd)):
                if fn == "stm32_solar_pmb_complete_suite.zip":
                    continue
                zf.write(os.path.join(sd, fn), arcname=f"{sub}/{fn}")
                comp_cnt += 1
    with zipfile.ZipFile(comp_zip, "r") as zf:
        assert zf.testzip() is None
    print(f"COMPLETE SUITE ZIP OK: {comp_cnt} files, {os.path.getsize(comp_zip)/1024:.1f} KB")

    m_files = re.search(r"const FILES = (\{.*?\});", src)
    assert m_files, "const FILES not found"
    files_obj = json.loads(m_files.group(1))
    for grp in ("v1", "v2", "v3", "all"):
        for entry in files_obj[grp]:
            entry["size"] = os.path.getsize(os.path.join(files_root, entry["path"]))
    src = src[:m_files.start()] + "const FILES = " + json.dumps(files_obj) + ";" + src[m_files.end():]

    with open(HTML_V55, "w") as f:
        f.write(src)
    m_js = re.search(r"<script>(.*)</script>", src, re.S)
    tj = "/data/user/0/ai.antigem/files/usr/tmp/s55_check.js"
    open(tj, "w").write(m_js.group(1))
    subprocess.run(["node", "--check", tj], check=True)
    os.remove(tj)
    print(f"HTML v5.5 OK: {HTML_V55} ({os.path.getsize(HTML_V55)/1024:.1f} KB)")

    shutil.copy2(HTML_V55, os.path.join(PROJ_V55, "assets/app.html"))
    for dens, sz in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        mk.write_png(os.path.join(PROJ_V55, f"res/mipmap-{dens}/ic_launcher.png"), sz)

    mf = open(os.path.join(b4.PROJ_V4, "AndroidManifest.xml")).read()
    mf = mf.replace('versionCode="5"', 'versionCode="15"').replace('versionName="4.0"', 'versionName="5.5"')
    with open(os.path.join(PROJ_V55, "AndroidManifest.xml"), "w") as f:
        f.write(mf)
    shutil.copy2(os.path.join(b4.PROJ_V4, "res/values/strings.xml"), os.path.join(PROJ_V55, "res/values/strings.xml"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/MainActivity.java"), os.path.join(pkg_dir, "MainActivity.java"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/ShareProvider.java"), os.path.join(pkg_dir, "ShareProvider.java"))

    build = os.path.join(PROJ_V55, "build")
    for sub in ("gen", "classes", "dex"):
        os.makedirs(os.path.join(build, sub), exist_ok=True)
    mk.run(["aapt2", "compile", "--dir", os.path.join(PROJ_V55, "res"), "-o", os.path.join(build, "res.zip")])
    mk.run(["aapt2", "link", "-o", os.path.join(build, "base.apk"), "-I", mk.ANDROID_JAR,
            "--manifest", os.path.join(PROJ_V55, "AndroidManifest.xml"), "-A", os.path.join(PROJ_V55, "assets"),
            "--java", os.path.join(build, "gen"), "--auto-add-overlay", os.path.join(build, "res.zip")])
    mk.run(["javac", "--release", "11", "-cp", mk.ANDROID_JAR, "-d", os.path.join(build, "classes"),
            os.path.join(pkg_dir, "MainActivity.java"),
            os.path.join(pkg_dir, "ShareProvider.java"),
            os.path.join(build, "gen/com/antigem/stm32solarpmb/R.java")])
    cls_files = [os.path.join(r, fn) for r, _, fs in os.walk(os.path.join(build, "classes")) for fn in fs if fn.endswith(".class")]
    mk.run(["d8", "--min-api", "24", "--lib", mk.ANDROID_JAR, "--output", os.path.join(build, "dex")] + cls_files)
    unaligned = os.path.join(build, "unaligned.apk")
    shutil.copy2(os.path.join(build, "base.apk"), unaligned)
    with zipfile.ZipFile(unaligned, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(os.path.join(build, "dex/classes.dex"), arcname="classes.dex")
    mk.zipalign_4byte(unaligned, os.path.join(build, "aligned.apk"))
    ks = os.path.join(mk.PROJ_DIR, "build/debug.jks")
    mk.run(["apksigner", "sign", "--ks", ks, "--ks-pass", "pass:android",
            "--key-pass", "pass:android", "--ks-key-alias", "androiddebugkey",
            "--v2-signing-enabled", "true", "--v3-signing-enabled", "true",
            "--out", APK_V55, os.path.join(build, "aligned.apk")])
    mk.run(["apksigner", "verify", "--verbose", APK_V55])

    with zipfile.ZipFile(APK_V55, "r") as z, open(APK_V55, "rb") as af:
        assert z.testzip() is None
        assert b"R_NT1" in z.read("assets/files/v1/stm32_solar_pmb.kicad_pcb")
        assert b"R_NT1" in z.read("assets/files/v2/stm32_solar_pmb_v2.kicad_pcb")
        assert b"R_NT1" in z.read("assets/files/v3/stm32_solar_pmb_v3.kicad_pcb")
        for zi in z.infolist():
            if zi.compress_type == zipfile.ZIP_STORED:
                af.seek(zi.header_offset)
                sig, _, _, _, _, _, _, _, _, fn_len, ex_len = struct.unpack("<IHHHHHIIIHH", af.read(30))
                assert sig == 0x04034b50
                assert (zi.header_offset + 30 + fn_len + ex_len) % 4 == 0
    print(f"SUCCESS: {APK_V55} ({os.path.getsize(APK_V55)/1024:.1f} KB)")


if __name__ == "__main__":
    build_v55()
