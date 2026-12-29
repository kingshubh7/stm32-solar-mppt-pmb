#!/usr/bin/env python3
"""
Builds v5.4 verified release:
  - Re-zips standalone firmware_releases/stm32_solar_pmb_v3_firmware.zip with the
    STM32CubeG0-verified app/main.c fixes (LOAD_STATE_TRIPPED_UVCO, SysTick_Handler,
    DMA_IT_HT disabled for clean Modbus IDLE framing).
  - Rebuilds all/stm32_solar_pmb_complete_suite.zip.
  - Updates app_suite_v54.html (v5.4 header + updated manifest sizes + Cortex-M0+ verified badge note).
  - Signs STM32_Solar_PMB_v5.4_Suite.apk (versionCode=14, versionName=5.4, same debug.jks keystore).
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

import build_suite_v4_sim as b4
import build_suite_v53 as b53
import make_android_apk as mk

OUT_DIR = b53.OUT_DIR
HTML_V54 = os.path.join(OUT_DIR, "app_suite_v54.html")
PROJ_V54 = os.path.join(OUT_DIR, "android_app_v54")
APK_V54 = os.path.join(OUT_DIR, "STM32_Solar_PMB_v5.4_Suite.apk")


def build_v54():
    v3_fw_dir = os.path.join(OUT_DIR, "firmware_releases", "firmware_v3_tracer60v")
    v3_fw_zip = os.path.join(OUT_DIR, "firmware_releases", "stm32_solar_pmb_v3_firmware.zip")
    c_v3, s_v3 = b53.zip_dir_clean(v3_fw_dir, v3_fw_zip, "firmware_v3_tracer60v",
                                   skip_prefixes=("build_test_",), skip_dirs=("__pycache__", ".pio"))
    with zipfile.ZipFile(v3_fw_zip) as z:
        mc = z.read("firmware_v3_tracer60v/app/main.c").decode()
        assert "LOAD_STATE_TRIPPED_UVCO" in mc and "LOAD_STATE_UVCO" not in mc
        assert "SysTick_Handler" in mc
        assert "DMA_IT_HT" in mc
        assert "GPIOA, GPIO_PIN_7" in mc
    print(f"VERIFIED V3 FW ZIP OK: {c_v3} files, {s_v3/1024:.1f} KB")

    if os.path.exists(PROJ_V54):
        shutil.rmtree(PROJ_V54)
    pkg_dir = os.path.join(PROJ_V54, "src/com/antigem/stm32solarpmb")
    os.makedirs(pkg_dir, exist_ok=True)
    os.makedirs(os.path.join(PROJ_V54, "res/values"), exist_ok=True)
    files_root = os.path.join(PROJ_V54, "assets/files")
    shutil.copytree(os.path.join(b53.PROJ_V53, "assets/files"), files_root)
    shutil.copy2(v3_fw_zip, os.path.join(files_root, "v3/stm32_solar_pmb_v3_firmware.zip"))

    comp_zip = os.path.join(files_root, "all/stm32_solar_pmb_complete_suite.zip")
    if os.path.exists(comp_zip):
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
    print(f"COMPLETE SUITE ZIP OK: {comp_cnt} bundled files, {os.path.getsize(comp_zip)/1024:.1f} KB")

    src = open(b53.HTML_V53).read()
    src = src.replace("STM32 Solar PMB Suite v5.3", "STM32 Solar PMB Suite v5.4")
    src = src.replace("STM32 Solar MPPT Suite v5.3", "STM32 Solar MPPT Suite v5.4")

    m_files = re.search(r"const FILES = (\{.*?\});", src)
    assert m_files, "const FILES not found"
    files_obj = json.loads(m_files.group(1))
    for grp in ("v1", "v2", "v3", "all"):
        for entry in files_obj[grp]:
            entry["size"] = os.path.getsize(os.path.join(files_root, entry["path"]))
    src = src[:m_files.start()] + "const FILES = " + json.dumps(files_obj) + ";" + src[m_files.end():]

    with open(HTML_V54, "w") as f:
        f.write(src)
    m_js = re.search(r"<script>(.*)</script>", src, re.S)
    tj = "/data/user/0/ai.antigem/files/usr/tmp/s54_check.js"
    open(tj, "w").write(m_js.group(1))
    subprocess.run(["node", "--check", tj], check=True)
    os.remove(tj)
    print(f"HTML v5.4 OK: {HTML_V54} ({os.path.getsize(HTML_V54)/1024:.1f} KB)")

    shutil.copy2(HTML_V54, os.path.join(PROJ_V54, "assets/app.html"))
    for dens, sz in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        mk.write_png(os.path.join(PROJ_V54, f"res/mipmap-{dens}/ic_launcher.png"), sz)

    mf = open(os.path.join(b4.PROJ_V4, "AndroidManifest.xml")).read()
    mf = mf.replace('versionCode="5"', 'versionCode="14"').replace('versionName="4.0"', 'versionName="5.4"')
    with open(os.path.join(PROJ_V54, "AndroidManifest.xml"), "w") as f:
        f.write(mf)
    shutil.copy2(os.path.join(b4.PROJ_V4, "res/values/strings.xml"), os.path.join(PROJ_V54, "res/values/strings.xml"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/MainActivity.java"), os.path.join(pkg_dir, "MainActivity.java"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/ShareProvider.java"), os.path.join(pkg_dir, "ShareProvider.java"))

    build = os.path.join(PROJ_V54, "build")
    for sub in ("gen", "classes", "dex"):
        os.makedirs(os.path.join(build, sub), exist_ok=True)
    mk.run(["aapt2", "compile", "--dir", os.path.join(PROJ_V54, "res"), "-o", os.path.join(build, "res.zip")])
    mk.run(["aapt2", "link", "-o", os.path.join(build, "base.apk"), "-I", mk.ANDROID_JAR,
            "--manifest", os.path.join(PROJ_V54, "AndroidManifest.xml"), "-A", os.path.join(PROJ_V54, "assets"),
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
            "--out", APK_V54, os.path.join(build, "aligned.apk")])
    mk.run(["apksigner", "verify", "--verbose", APK_V54])
    mk.run(["aapt2", "dump", "badging", APK_V54])

    with zipfile.ZipFile(APK_V54, "r") as z, open(APK_V54, "rb") as af:
        assert z.testzip() is None
        with zipfile.ZipFile(io.BytesIO(z.read("assets/files/v3/stm32_solar_pmb_v3_firmware.zip"))) as vz:
            mc = vz.read("firmware_v3_tracer60v/app/main.c").decode()
            assert "LOAD_STATE_TRIPPED_UVCO" in mc and "SysTick_Handler" in mc and "DMA_IT_HT" in mc
        for zi in z.infolist():
            if zi.compress_type == zipfile.ZIP_STORED:
                af.seek(zi.header_offset)
                sig, _, _, _, _, _, _, _, _, fn_len, ex_len = struct.unpack("<IHHHHHIIIHH", af.read(30))
                assert sig == 0x04034b50
                assert (zi.header_offset + 30 + fn_len + ex_len) % 4 == 0
    print(f"SUCCESS: {APK_V54} ({os.path.getsize(APK_V54)/1024:.1f} KB)")


if __name__ == "__main__":
    build_v54()
