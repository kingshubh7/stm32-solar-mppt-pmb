#!/usr/bin/env python3
"""
Builds v5.3 release artifacts & STM32_Solar_PMB_v5.3_Suite.apk (versionCode=13, versionName=5.3):
  - Re-zips standalone firmware_releases/stm32_solar_pmb_v3_firmware.zip (w/ rs485_dma.{h,c} + full app/main.c).
  - Re-zips unified stm32_solar_pmb_firmware.zip (clean, no build_test_* binaries).
  - Zips esp32s3_dashboard.zip (ESP32-S3 AP+Web Dashboard supporting v1.0 J5, v2.0 J11, v3.0 J_COM RS485).
  - Rebuilds all/stm32_solar_pmb_complete_suite.zip including v1+v2+v3+unified FW+ESP32-S3 dashboard.
  - Updates FW tab (v3 card highlights rs485_dma/FDCAN1/TIM1 + new ESP32-S3 Wi-Fi Dashboard card)
    and Share drawer manifest (30 bundled shareable files).
  - Signs with existing android_app/build/debug.jks (same keystore -> clean in-place upgrade over v5.2).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

SCRATCH_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_SCRIPTS)

import build_suite_v4_sim as b4
import build_suite_v52 as b52
import make_android_apk as mk

OUT_DIR = b52.OUT_DIR
HTML_V53 = os.path.join(OUT_DIR, "app_suite_v53.html")
PROJ_V53 = os.path.join(OUT_DIR, "android_app_v53")
APK_V53 = os.path.join(OUT_DIR, "STM32_Solar_PMB_v5.3_Suite.apk")


def zip_dir_clean(src_dir: str, out_zip: str, root_arc: str, skip_prefixes=(), skip_dirs=()):
    if os.path.exists(out_zip):
        os.remove(out_zip)
    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(src_dir):
            dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
            for fn in sorted(filenames):
                if any(fn.startswith(p) for p in skip_prefixes) or fn.endswith((".pyc", ".o")):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, src_dir)
                arc = f"{root_arc}/{rel}" if root_arc else rel
                zf.write(full, arcname=arc)
                count += 1
    with zipfile.ZipFile(out_zip, "r") as zf:
        assert zf.testzip() is None, f"CRC error in {out_zip}"
    return count, os.path.getsize(out_zip)


def build_v53():
    # 1. Re-zip v3.0 standalone firmware, unified firmware, and ESP32-S3 dashboard
    v3_fw_dir = os.path.join(OUT_DIR, "firmware_releases", "firmware_v3_tracer60v")
    v3_fw_zip = os.path.join(OUT_DIR, "firmware_releases", "stm32_solar_pmb_v3_firmware.zip")
    c_v3, s_v3 = zip_dir_clean(v3_fw_dir, v3_fw_zip, "firmware_v3_tracer60v",
                               skip_prefixes=("build_test_",), skip_dirs=("__pycache__", ".pio"))
    with zipfile.ZipFile(v3_fw_zip) as z:
        nl = set(z.namelist())
        assert "firmware_v3_tracer60v/drivers/rs485_dma.c" in nl
        assert "firmware_v3_tracer60v/drivers/rs485_dma.h" in nl
        assert "firmware_v3_tracer60v/app/main.c" in nl
        assert "PA7" in z.read("firmware_v3_tracer60v/app/main.c").decode()
        assert not any("build_test_" in n for n in nl)
    print(f"ZIP OK: {v3_fw_zip} ({c_v3} files, {s_v3/1024:.1f} KB)")

    uni_fw_dir = os.path.join(OUT_DIR, "firmware")
    uni_fw_zip = os.path.join(OUT_DIR, "stm32_solar_pmb_firmware.zip")
    c_uni, s_uni = zip_dir_clean(uni_fw_dir, uni_fw_zip, "firmware",
                                 skip_prefixes=("build_test_",), skip_dirs=("__pycache__", ".pio"))
    with zipfile.ZipFile(uni_fw_zip) as z:
        nl = set(z.namelist())
        assert "firmware/drivers/rs485_dma.c" in nl
        assert not any("build_test_" in n for n in nl)
    print(f"ZIP OK: {uni_fw_zip} ({c_uni} files, {s_uni/1024:.1f} KB)")

    esp_dir = os.path.join(OUT_DIR, "esp32s3_dashboard")
    esp_zip = os.path.join(OUT_DIR, "esp32s3_dashboard.zip")
    c_esp, s_esp = zip_dir_clean(esp_dir, esp_zip, "esp32s3_dashboard",
                                 skip_prefixes=(), skip_dirs=("__pycache__", ".pio", ".git"))
    with zipfile.ZipFile(esp_zip) as z:
        nl = set(z.namelist())
        assert "esp32s3_dashboard/src/main.cpp" in nl
        assert "esp32s3_dashboard/src/pmb_link.h" in nl
        assert "esp32s3_dashboard/src/web_ui.h" in nl
        assert "esp32s3_dashboard/platformio.ini" in nl
    print(f"ZIP OK: {esp_zip} ({c_esp} files, {s_esp/1024:.1f} KB)")

    # 2. Prepare APK assets/files directory
    if os.path.exists(PROJ_V53):
        shutil.rmtree(PROJ_V53)
    pkg_dir = os.path.join(PROJ_V53, "src/com/antigem/stm32solarpmb")
    os.makedirs(pkg_dir, exist_ok=True)
    os.makedirs(os.path.join(PROJ_V53, "res/values"), exist_ok=True)
    files_root = os.path.join(PROJ_V53, "assets/files")
    shutil.copytree(os.path.join(b52.PROJ_V52, "assets/files"), files_root)

    shutil.copy2(v3_fw_zip, os.path.join(files_root, "v3/stm32_solar_pmb_v3_firmware.zip"))
    shutil.copy2(uni_fw_zip, os.path.join(files_root, "all/stm32_solar_pmb_firmware.zip"))
    shutil.copy2(esp_zip, os.path.join(files_root, "all/esp32s3_dashboard.zip"))

    # Rebuild complete suite ZIP (everything under v1/, v2/, v3/, all/ except itself)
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

    # 3. Build HTML v5.3
    src = open(b52.HTML_V52).read()
    src = src.replace("STM32 Solar PMB Suite v5.2", "STM32 Solar PMB Suite v5.3")
    src = src.replace("STM32 Solar MPPT Suite v5.2", "STM32 Solar MPPT Suite v5.3")

    old_v3_fw_card = """    <div class="card fw-ver" id="fwCardV3">
      <h4><span>v3.0 Tracer60V Firmware</span><span style="color:#fde68a;font-size:9.5px">No BQ • Modbus • 6 LEDs</span></h4>
      <p><b>Drivers only for v3.0:</b> <code>mppt_ctrl</code> (<code>PA8/PB13</code>), <code>bat_profile</code>, <code>modbus_rtu</code>, <code>ina228</code>, <code>load_mgr</code>, <code>bms_can</code>, <code>status_leds</code></p>
      <div style="display:flex;gap:6px;margin-top:6px">
        <button class="fbtn fshare" style="flex:1" onclick="shareAsset('v3/stm32_solar_pmb_v3_firmware.zip','application/zip')">↗ Share v3 ZIP</button>
        <button class="fbtn fsave" onclick="saveAsset('v3/stm32_solar_pmb_v3_firmware.zip','application/zip')">Save</button>
      </div>
    </div>"""
    new_v3_fw_card = """    <div class="card fw-ver" id="fwCardV3">
      <h4><span>v3.0 Tracer60V Firmware</span><span style="color:#fde68a;font-size:9.5px">RS485 DMA • FDCAN1 • TIM1</span></h4>
      <p><b>Full HAL bring-up (<code>app/main.c</code>) + drivers:</b> <code>rs485_dma</code> (<code>USART2 PA2/PA3 + PF0 DE DMA</code>), <code>modbus_rtu</code>, <code>mppt_ctrl</code> (<code>PA8/PB13</code>), <code>soc_pack</code>, <code>bat_profile</code>, <code>ina228</code>, <code>load_mgr</code> (<code>PA7</code>), <code>bms_can</code> (<code>PD0/PD1</code>), <code>status_leds</code></p>
      <div style="display:flex;gap:6px;margin-top:6px">
        <button class="fbtn fshare" style="flex:1" onclick="shareAsset('v3/stm32_solar_pmb_v3_firmware.zip','application/zip')">↗ Share v3 ZIP</button>
        <button class="fbtn fsave" onclick="saveAsset('v3/stm32_solar_pmb_v3_firmware.zip','application/zip')">Save</button>
      </div>
    </div>
    <div class="card" style="border-color:#0284c7">
      <h4><span>ESP32-S3 Wi-Fi Dashboard (v1 / v2 / v3)</span><span style="color:#38bdf8;font-size:9.5px">AP + REST API</span></h4>
      <p>Offline Web UI (<code>http://192.168.4.1</code>, pass <code>solarpmb25</code>) + <code>/api/status</code> &amp; <code>/api/cmd</code>. Wiring: <b>v1</b> <code>J5</code> UART1 · <b>v2</b> <code>J11</code> UART2 · <b>v3</b> <code>J_COM</code> + <code>MAX3485</code> (<code>DE=GPIO16</code>).</p>
      <div style="display:flex;gap:6px;margin-top:6px">
        <button class="fbtn fshare" style="flex:1" onclick="shareAsset('all/esp32s3_dashboard.zip','application/zip')">↗ Share ESP32 ZIP</button>
        <button class="fbtn fsave" onclick="saveAsset('all/esp32s3_dashboard.zip','application/zip')">Save</button>
      </div>
    </div>"""
    assert old_v3_fw_card in src, "old_v3_fw_card not found!"
    src = src.replace(old_v3_fw_card, new_v3_fw_card, 1)

    # Update const FILES manifest JSON (refresh sizes + add all/esp32s3_dashboard.zip -> 30 total)
    m_files = re.search(r"const FILES = (\{.*?\});", src)
    assert m_files, "const FILES not found!"
    files_obj = json.loads(m_files.group(1))
    for grp in ("v1", "v2", "v3", "all"):
        for entry in files_obj[grp]:
            fp = os.path.join(files_root, entry["path"])
            assert os.path.isfile(fp), f"Missing asset {fp}"
            entry["size"] = os.path.getsize(fp)
            if entry["path"] == "v3/stm32_solar_pmb_v3_firmware.zip":
                entry["label"] = "Standalone v3 Firmware ZIP (RS485 DMA + FDCAN)"
            elif entry["path"] == "all/stm32_solar_pmb_complete_suite.zip":
                entry["label"] = "ALL Boards (v1+v2+v3) + FW + ESP32 Dashboard ZIP"
    if not any(e["path"] == "all/esp32s3_dashboard.zip" for e in files_obj["all"]):
        files_obj["all"].append({
            "path": "all/esp32s3_dashboard.zip",
            "name": "esp32s3_dashboard.zip",
            "label": "ESP32-S3 Wi-Fi Dashboard (v1 J5 / v2 J11 / v3 RS485)",
            "mime": "application/zip",
            "size": os.path.getsize(os.path.join(files_root, "all/esp32s3_dashboard.zip")),
        })
    total_manifest = sum(len(v) for v in files_obj.values())
    print(f"FILES manifest updated: {total_manifest} bundled shareable files")
    src = src[:m_files.start()] + "const FILES = " + json.dumps(files_obj) + ";" + src[m_files.end():]

    with open(HTML_V53, "w") as f:
        f.write(src)

    # Validate inline JS syntax
    m_js = re.search(r"<script>(.*)</script>", src, re.S)
    assert m_js, "No inline script found!"
    tmp_js = "/data/user/0/ai.antigem/files/usr/tmp/s53_check.js"
    open(tmp_js, "w").write(m_js.group(1))
    subprocess.run(["node", "--check", tmp_js], check=True)
    os.remove(tmp_js)
    print(f"HTML v5.3 OK: {HTML_V53} ({os.path.getsize(HTML_V53)/1024:.1f} KB)")

    # 4. Build, align & sign APK v5.3 (versionCode=13, versionName=5.3)
    shutil.copy2(HTML_V53, os.path.join(PROJ_V53, "assets/app.html"))
    for dens, sz in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        mk.write_png(os.path.join(PROJ_V53, f"res/mipmap-{dens}/ic_launcher.png"), sz)

    mf = open(os.path.join(b4.PROJ_V4, "AndroidManifest.xml")).read()
    mf = mf.replace('versionCode="5"', 'versionCode="13"').replace('versionName="4.0"', 'versionName="5.3"')
    with open(os.path.join(PROJ_V53, "AndroidManifest.xml"), "w") as f:
        f.write(mf)
    shutil.copy2(os.path.join(b4.PROJ_V4, "res/values/strings.xml"), os.path.join(PROJ_V53, "res/values/strings.xml"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/MainActivity.java"), os.path.join(pkg_dir, "MainActivity.java"))
    shutil.copy2(os.path.join(b4.PROJ_V4, "src/com/antigem/stm32solarpmb/ShareProvider.java"), os.path.join(pkg_dir, "ShareProvider.java"))

    build = os.path.join(PROJ_V53, "build")
    for sub in ("gen", "classes", "dex"):
        os.makedirs(os.path.join(build, sub), exist_ok=True)
    mk.run(["aapt2", "compile", "--dir", os.path.join(PROJ_V53, "res"), "-o", os.path.join(build, "res.zip")])
    mk.run(["aapt2", "link", "-o", os.path.join(build, "base.apk"), "-I", mk.ANDROID_JAR,
            "--manifest", os.path.join(PROJ_V53, "AndroidManifest.xml"), "-A", os.path.join(PROJ_V53, "assets"),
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
            "--out", APK_V53, os.path.join(build, "aligned.apk")])
    mk.run(["apksigner", "verify", "--verbose", APK_V53])
    mk.run(["aapt2", "dump", "badging", APK_V53])

    # Verify APK ZIP integrity, 4B alignment on resources.arsc/png, and bundled assets
    with zipfile.ZipFile(APK_V53, "r") as z:
        assert z.testzip() is None
        names = set(z.namelist())
        assert "assets/files/all/esp32s3_dashboard.zip" in names
        assert "assets/files/v3/stm32_solar_pmb_v3_firmware.zip" in names
        assert "assets/files/all/stm32_solar_pmb_firmware.zip" in names
        assert "assets/files/all/stm32_solar_pmb_complete_suite.zip" in names
        # Confirm rs485_dma.c inside bundled v3 firmware zip
        import io
        with zipfile.ZipFile(io.BytesIO(z.read("assets/files/v3/stm32_solar_pmb_v3_firmware.zip"))) as vz:
            assert "firmware_v3_tracer60v/drivers/rs485_dma.c" in vz.namelist()
        # Check 4-byte alignment of uncompressed entries using the LOCAL file header
        import struct
        with open(APK_V53, "rb") as af:
            for zi in z.infolist():
                if zi.compress_type == zipfile.ZIP_STORED:
                    af.seek(zi.header_offset)
                    sig, _, _, _, _, _, _, _, _, fn_len, ex_len = struct.unpack("<IHHHHHIIIHH", af.read(30))
                    assert sig == 0x04034b50
                    off = zi.header_offset + 30 + fn_len + ex_len
                    assert off % 4 == 0, f"Misaligned stored entry {zi.filename}: offset={off}"
    print(f"SUCCESS: {APK_V53} ({os.path.getsize(APK_V53)/1024:.1f} KB)")


if __name__ == "__main__":
    build_v53()
