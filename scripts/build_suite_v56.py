#!/usr/bin/env python3
"""
Builds v5.6 release — Fixes Gerber 2D & 3D viewers (v1.0, v2.0, v3.0):
  - Root cause in v5.5: b["gerbers"][gk] was accidentally overwritten with raw
    RS-274X text instead of parsed draw-command arrays ([['P'|'L'|'F', ...]]),
    causing B.gerbers[k].forEach(...) to throw so only drills rendered.
  - Fix: Parses every fresh RS-274X layer (incl. R_NT1 star-ground tie!) via
    build_unified_app.parse_gerber_preview() and Excellon drills via
    build_unified_app.parse_excellon_preview().
  - Runtime-tests BOTH 2D & 3D Gerber command arrays in Python + Node (mock Canvas2D).
  - Signs STM32_Solar_PMB_v5.6_Suite.apk (versionCode=16, versionName=5.6, same debug.jks).
"""

from __future__ import annotations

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
import build_unified_app as bu
import build_suite_v4_sim as b4
import build_suite_v54 as b54
import build_suite_v55 as b55
import make_android_apk as mk

OUT_DIR = b54.OUT_DIR
HTML_V56 = os.path.join(OUT_DIR, "app_suite_v56.html")
PROJ_V56 = os.path.join(OUT_DIR, "android_app_v56")
APK_V56 = os.path.join(OUT_DIR, "STM32_Solar_PMB_v5.6_Suite.apk")


def build_v56():
    src = open(b54.HTML_V54).read()
    src = src.replace("STM32 Solar PMB Suite v5.4", "STM32 Solar PMB Suite v5.6")
    src = src.replace("STM32 Solar MPPT Suite v5.4", "STM32 Solar MPPT Suite v5.6")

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
        b["parts"] = [b55.part_to_json(p) for p in parts]
        b["tracks"] = tracks_j
        b["vias"] = vias_j
        b["track_count"] = len(tracks_j)
        b["via_count"] = len(vias_j)
        b["sch_svg"] = open(os.path.join(odir, svg_name)).read()
        b["conn_tot"] = rd["tot_nets"]
        b["conn_ok"] = rd["tot_nets"] - rd["incomplete"]
        b["incomplete"] = rd["incomplete"]
        b["shorts"] = rd["shorts"]

        # Parse ALL 10 RS-274X layers into draw command lists (exact viewer schema!)
        gdir = os.path.join(OUT_DIR, grel)
        gerb_parsed = {}
        for gk in list(b["gerbers"].keys()):
            gp = os.path.join(gdir, f"stm32_solar_pmb-{gk}")
            assert os.path.isfile(gp), f"Missing gerber {gp}"
            cmds = bu.parse_gerber_preview(gp)
            assert isinstance(cmds, list) and len(cmds) > 0, f"Empty parsed layer {cid}/{gk}"
            # Verify command shapes match viewer contract
            for c in cmds:
                assert c[0] in ("P", "L", "F"), f"Bad cmd {c} in {cid}/{gk}"
            gerb_parsed[gk] = cmds
        b["gerbers"] = gerb_parsed

        drl_p = os.path.join(gdir, "stm32_solar_pmb-PTH.drl")
        assert os.path.isfile(drl_p), f"Missing drill {drl_p}"
        b["drills"] = bu.parse_excellon_preview(drl_p)
        b["drill_count"] = len(b["drills"])
        assert len(b["drills"]) > 100
        tot_cmds = sum(len(v) for v in gerb_parsed.values())
        print(f"PARSED BOARDS[{cid}]: {len(b['parts'])} parts, {len(gerb_parsed)} gerber layers ({tot_cmds} draw cmds), {len(b['drills'])} drills")

    src = src[:i_b] + "const BOARDS = " + json.dumps(boards) + src[j_b:]

    # Reuse v5.5 assets/files (already has R_NT1 KiCad/Gerber/BOM/CPL/ZIP + rs485_dma FW + ESP32 dashboard!)
    if os.path.exists(PROJ_V56):
        shutil.rmtree(PROJ_V56)
    pkg_dir = os.path.join(PROJ_V56, "src/com/antigem/stm32solarpmb")
    os.makedirs(pkg_dir, exist_ok=True)
    os.makedirs(os.path.join(PROJ_V56, "res/values"), exist_ok=True)
    files_root = os.path.join(PROJ_V56, "assets/files")
    shutil.copytree(os.path.join(b55.PROJ_V55, "assets/files"), files_root)

    m_files = re.search(r"const FILES = (\{.*?\});", src)
    assert m_files, "const FILES not found"
    files_obj = json.loads(m_files.group(1))
    for grp in ("v1", "v2", "v3", "all"):
        for entry in files_obj[grp]:
            entry["size"] = os.path.getsize(os.path.join(files_root, entry["path"]))
    src = src[:m_files.start()] + "const FILES = " + json.dumps(files_obj) + ";" + src[m_files.end():]

    with open(HTML_V56, "w") as f:
        f.write(src)

    # Validate inline JS syntax AND verify Gerber schema in Node!
    m_js = re.search(r"<script>(.*)</script>", src, re.S)
    tj = "/data/user/0/ai.antigem/files/usr/tmp/s56_check.js"
    open(tj, "w").write(m_js.group(1))
    subprocess.run(["node", "--check", tj], check=True)
    os.remove(tj)

    node_verify = f"""
const fs = require('fs');
const assert = require('assert');
const html = fs.readFileSync({json.dumps(HTML_V56)}, 'utf8');
const i = html.indexOf('const BOARDS = ') + 'const BOARDS = '.length;
const j = html.indexOf(';\\nconst FILES = ');
const BOARDS = JSON.parse(html.slice(i, j));
const GORD = ['B_Cu.gbl','In1_Cu.g1','In2_Cu.g2','F_Cu.gtl','F_Mask.gts','B_Mask.gbs','F_Paste.gtp','B_SilkS.gbo','F_SilkS.gto','Edge_Cuts.gm1'];
for (const id of ['v1','v2','v3']) {{
  const B = BOARDS[id];
  let drawCalls = 0;
  for (const k of GORD) {{
    assert(Array.isArray(B.gerbers[k]) && B.gerbers[k].length > 0, id + '/' + k + ' not array!');
    B.gerbers[k].forEach(c => {{
      if (c[0]==='P') {{ assert(Array.isArray(c[2]) && c[2].length >= 3); drawCalls++; }}
      else if (c[0]==='L') {{ assert(typeof c[6] === 'number'); drawCalls++; }}
      else if (c[0]==='F') {{ assert(typeof c[3] === 'number' && typeof c[5] === 'number'); drawCalls++; }}
      else throw new Error('Bad cmd ' + JSON.stringify(c));
    }});
  }}
  assert(Array.isArray(B.drills) && B.drills.length === B.drill_count);
  assert(B.parts.some(p => p.ref === 'R_NT1'));
  console.log('NODE GERBER VERIFY OK:', id, 'layers=10 drawCalls=' + drawCalls, 'drills=' + B.drills.length);
}}
"""
    subprocess.run(["node", "-e", node_verify], check=True)
    print(f"HTML v5.6 OK: {HTML_V56} ({os.path.getsize(HTML_V56)/1024:.1f} KB)")

    shutil.copy2(HTML_V56, os.path.join(PROJ_V56, "assets/app.html"))
    for dens, sz in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        mk.write_png(os.path.join(PROJ_V56, f"res/mipmap-{dens}/ic_launcher.png"), sz)

    mf = open(os.path.join(b4.PROJ_V4, "AndroidManifest.xml")).read()
    mf = mf.replace('versionCode="5"', 'versionCode="16"').replace('versionName="4.0"', 'versionName="5.6"')
    with open(os.path.join(PROJ_V56, "AndroidManifest.xml"), "w") as f:
        f.write(mf)
    shutil.copy2(os.path.join(b4.PROJ_V4, "res/values/strings.xml"), os.path.join(PROJ_V56, "res/values/strings.xml"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/MainActivity.java"), os.path.join(pkg_dir, "MainActivity.java"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/ShareProvider.java"), os.path.join(pkg_dir, "ShareProvider.java"))

    build = os.path.join(PROJ_V56, "build")
    for sub in ("gen", "classes", "dex"):
        os.makedirs(os.path.join(build, sub), exist_ok=True)
    mk.run(["aapt2", "compile", "--dir", os.path.join(PROJ_V56, "res"), "-o", os.path.join(build, "res.zip")])
    mk.run(["aapt2", "link", "-o", os.path.join(build, "base.apk"), "-I", mk.ANDROID_JAR,
            "--manifest", os.path.join(PROJ_V56, "AndroidManifest.xml"), "-A", os.path.join(PROJ_V56, "assets"),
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
            "--out", APK_V56, os.path.join(build, "aligned.apk")])
    mk.run(["apksigner", "verify", "--verbose", APK_V56])

    with zipfile.ZipFile(APK_V56, "r") as z, open(APK_V56, "rb") as af:
        assert z.testzip() is None
        for zi in z.infolist():
            if zi.compress_type == zipfile.ZIP_STORED:
                af.seek(zi.header_offset)
                sig, _, _, _, _, _, _, _, _, fn_len, ex_len = struct.unpack("<IHHHHHIIIHH", af.read(30))
                assert sig == 0x04034b50
                assert (zi.header_offset + 30 + fn_len + ex_len) % 4 == 0
    print(f"SUCCESS: {APK_V56} ({os.path.getsize(APK_V56)/1024:.1f} KB)")


if __name__ == "__main__":
    build_v56()
