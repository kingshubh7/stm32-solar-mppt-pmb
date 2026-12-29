#!/usr/bin/env python3
"""
Creates a minimal pure-Java Android WebView project and compiles/aligns/signs
a standalone offline APK using Termux's openjdk-21, aapt2, d8, apksigner + android.jar.
Zero Gradle, zero AndroidX, zero INTERNET permission (100% offline!).
"""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import zlib
import zipfile

PROJ_DIR = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb/android_app"
OUT_APK = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb/STM32_Solar_PMB_v1.0.apk"
HTML_SRC = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/stm32_solar_pmb/app_unified.html"
ANDROID_JAR = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/brain/a44a6a37-acaf-49f5-97d0-95a34056031f/scratch/android-34.jar"


def write_png(path: str, size: int):
    """Pure-Python launcher icon: dark PCB green badge with gold copper traces & STM32 IC."""
    w = h = size
    rows = []
    for y in range(h):
        row = bytearray([0])  # filter type 0
        ny = (y + 0.5) / h
        for x in range(w):
            nx = (x + 0.5) / w
            # Rounded square mask
            rx, ry, rr = 0.08, 0.08, 0.18
            dx = max(0.0, max(rx + rr - nx, nx - (1 - rx - rr)))
            dy = max(0.0, max(ry + rr - ny, ny - (1 - ry - rr)))
            if math.hypot(dx, dy) > rr:
                row += bytes((0, 0, 0, 0))
                continue
            # Background PCB green gradient
            r = int(11 + 8 * (1 - ny))
            g = int(46 + 24 * (1 - ny))
            b = int(34 + 14 * (1 - ny))
            # Subtle border
            if math.hypot(dx, dy) > rr - 0.025 or nx < 0.105 or nx > 0.895 or ny < 0.105 or ny > 0.895:
                r, g, b = 16, 185, 129
            # Gold copper traces radiating from center IC
            for ty in (0.36, 0.45, 0.55, 0.64):
                if abs(ny - ty) < 0.020 and (0.14 < nx < 0.34 or 0.66 < nx < 0.86):
                    r, g, b = 234, 179, 8
            for tx in (0.36, 0.45, 0.55, 0.64):
                if abs(nx - tx) < 0.020 and (0.14 < ny < 0.34 or 0.66 < ny < 0.86):
                    r, g, b = 234, 179, 8
            # Center IC body
            if 0.31 <= nx <= 0.69 and 0.31 <= ny <= 0.69:
                r, g, b = 18, 25, 36
                if nx < 0.335 or nx > 0.665 or ny < 0.335 or ny > 0.665:
                    r, g, b = 148, 163, 184
            # Pin-1 sky-blue dot
            if math.hypot(nx - 0.385, ny - 0.385) < 0.036:
                r, g, b = 56, 189, 248
            # Sun/bolt accent bar inside chip
            if 0.46 <= nx <= 0.54 and 0.45 <= ny <= 0.60:
                r, g, b = 250, 204, 21
            row += bytes((r, g, b, 255))
        rows.append(bytes(row))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(b"".join(rows), 9)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


import math


def write_sources():
    if os.path.exists(PROJ_DIR):
        shutil.rmtree(PROJ_DIR)
    os.makedirs(os.path.join(PROJ_DIR, "src/com/antigem/stm32solarpmb"), exist_ok=True)
    os.makedirs(os.path.join(PROJ_DIR, "res/values"), exist_ok=True)
    os.makedirs(os.path.join(PROJ_DIR, "assets"), exist_ok=True)

    for dens, sz in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        write_png(os.path.join(PROJ_DIR, f"res/mipmap-{dens}/ic_launcher.png"), sz)

    manifest = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.antigem.stm32solarpmb"
    android:versionCode="1"
    android:versionName="1.0">

    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="34" />

    <application
        android:label="@string/app_name"
        android:icon="@mipmap/ic_launcher"
        android:roundIcon="@mipmap/ic_launcher"
        android:hardwareAccelerated="true"
        android:allowBackup="false"
        android:theme="@android:style/Theme.DeviceDefault.NoActionBar">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:configChanges="orientation|screenSize|keyboardHidden">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""
    with open(os.path.join(PROJ_DIR, "AndroidManifest.xml"), "w") as f:
        f.write(manifest)

    strings = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">STM32 Solar PMB</string>
</resources>
"""
    with open(os.path.join(PROJ_DIR, "res/values/strings.xml"), "w") as f:
        f.write(strings)

    java_code = """package com.antigem.stm32solarpmb;

import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.Window;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 21) {
            w.setStatusBarColor(Color.parseColor("#131b24"));
            w.setNavigationBarColor(Color.parseColor("#131b24"));
        }
        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0b1016"));
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/app.html");
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
"""
    with open(os.path.join(PROJ_DIR, "src/com/antigem/stm32solarpmb/MainActivity.java"), "w") as f:
        f.write(java_code)

    shutil.copy2(HTML_SRC, os.path.join(PROJ_DIR, "assets/app.html"))


def zipalign_4byte(src_zip: str, dst_zip: str):
    """
    Pure-Python 4-byte zipaligner: ensures uncompressed entries (especially resources.arsc
    for Android 11+ targetSdk >= 30!) have their local file data starting on a 4-byte boundary.
    """
    with zipfile.ZipFile(src_zip, "r") as zin:
        entries = zin.infolist()
        with open(dst_zip, "wb") as fout:
            cd_entries = []
            for info in entries:
                data = zin.read(info.filename)
                fname_b = info.filename.encode("utf-8")
                is_arsc = info.filename == "resources.arsc"
                comp_type = zipfile.ZIP_STORED if (is_arsc or info.compress_type == zipfile.ZIP_STORED) else zipfile.ZIP_DEFLATED
                if comp_type == zipfile.ZIP_DEFLATED:
                    co = zlib.compressobj(9, zlib.DEFLATED, -15)
                    payload = co.compress(data) + co.flush()
                else:
                    payload = data
                crc = zlib.crc32(data) & 0xFFFFFFFF
                local_offset = fout.tell()
                # Pad extra field so data starts on 4-byte boundary for STORED entries
                extra = b""
                if comp_type == zipfile.ZIP_STORED:
                    data_start = local_offset + 30 + len(fname_b)
                    rem = data_start % 4
                    if rem != 0:
                        pad = 4 - rem
                        extra = b"\x00" * pad
                # Local file header
                lh = struct.pack(
                    "<IHHHHHIIIHH",
                    0x04034B50, 20, 0, comp_type,
                    0, 0x569D,  # fixed dos time/date
                    crc, len(payload), len(data),
                    len(fname_b), len(extra),
                )
                fout.write(lh + fname_b + extra + payload)
                cd_entries.append((fname_b, comp_type, crc, len(payload), len(data), local_offset))

            cd_start = fout.tell()
            for fname_b, comp_type, crc, csz, usz, loff in cd_entries:
                ch = struct.pack(
                    "<IHHHHHHIIIHHHHHII",
                    0x02014B50, 20, 20, 0, comp_type,
                    0, 0x569D,
                    crc, csz, usz,
                    len(fname_b), 0, 0, 0, 0, 0, loff,
                )
                fout.write(ch + fname_b)
            cd_size = fout.tell() - cd_start
            eocd = struct.pack(
                "<IHHHHIIH",
                0x06054B50, 0, 0, len(cd_entries), len(cd_entries), cd_size, cd_start, 0,
            )
            fout.write(eocd)


def run(cmd: list[str], cwd: str | None = None):
    print(">", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout.strip())
    if r.stderr:
        print(r.stderr.strip())
    if r.returncode != 0:
        raise RuntimeError(f"Command failed ({r.returncode}): {cmd[0]}")


def build_apk():
    assert os.path.exists(ANDROID_JAR), f"Missing {ANDROID_JAR}"
    build = os.path.join(PROJ_DIR, "build")
    os.makedirs(build, exist_ok=True)
    gen_dir = os.path.join(build, "gen")
    cls_dir = os.path.join(build, "classes")
    dex_dir = os.path.join(build, "dex")
    for d in (gen_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    # 1. aapt2 compile resources
    res_zip = os.path.join(build, "res.zip")
    run(["aapt2", "compile", "--dir", os.path.join(PROJ_DIR, "res"), "-o", res_zip])

    # 2. aapt2 link -> unsigned APK + R.java
    base_apk = os.path.join(build, "base.apk")
    run([
        "aapt2", "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", os.path.join(PROJ_DIR, "AndroidManifest.xml"),
        "-A", os.path.join(PROJ_DIR, "assets"),
        "--java", gen_dir,
        "--auto-add-overlay",
        res_zip,
    ])

    # 3. javac compile MainActivity.java + R.java (Java 11 target for wide d8 compatibility)
    java_files = [
        os.path.join(PROJ_DIR, "src/com/antigem/stm32solarpmb/MainActivity.java"),
        os.path.join(gen_dir, "com/antigem/stm32solarpmb/R.java"),
    ]
    run(["javac", "--release", "11", "-cp", ANDROID_JAR, "-d", cls_dir] + java_files)

    # 4. d8 -> classes.dex
    cls_files = []
    for root, _, files in os.walk(cls_dir):
        for fn in files:
            if fn.endswith(".class"):
                cls_files.append(os.path.join(root, fn))
    run(["d8", "--min-api", "24", "--lib", ANDROID_JAR, "--output", dex_dir] + cls_files)

    # 5. Merge classes.dex into unaligned APK
    unaligned = os.path.join(build, "unaligned.apk")
    shutil.copy2(base_apk, unaligned)
    with zipfile.ZipFile(unaligned, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), arcname="classes.dex")

    # 6. 4-byte align uncompressed resources.arsc
    aligned = os.path.join(build, "aligned.apk")
    zipalign_4byte(unaligned, aligned)

    # 7. Generate debug keystore & sign with apksigner (V1 + V2 + V3)
    ks = os.path.join(build, "debug.jks")
    if not os.path.exists(ks):
        run([
            "keytool", "-genkeypair", "-v",
            "-keystore", ks, "-storepass", "android",
            "-alias", "androiddebugkey", "-keypass", "android",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-dname", "CN=STM32 Solar PMB,O=AntiGem,C=IN",
        ])

    run([
        "apksigner", "sign",
        "--ks", ks, "--ks-pass", "pass:android",
        "--key-pass", "pass:android", "--ks-key-alias", "androiddebugkey",
        "--v1-signing-enabled", "true",
        "--v2-signing-enabled", "true",
        "--v3-signing-enabled", "true",
        "--out", OUT_APK,
        aligned,
    ])

    # 8. Verify signature & alignment
    run(["apksigner", "verify", "--verbose", OUT_APK])
    print(f"\nSUCCESS: {OUT_APK} ({os.path.getsize(OUT_APK)/1024:.1f} KB)")


if __name__ == "__main__":
    write_sources()
    build_apk()
