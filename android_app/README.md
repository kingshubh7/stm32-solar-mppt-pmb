# Android App Source (`com.antigem.stm32solarpmb`)

Pure Java `Activity` + `WebView` + `ShareProvider` wrapper (no Gradle, no AndroidX, no `INTERNET` permission, `minSdk=24`, `targetSdk=34`).

To rebuild locally:
1. Copy `../docs/index.html` → `assets/app.html` and bundle shareable files under `assets/files/{v1,v2,v3,all}/`.
2. Sign with your own keystore (`.jks`/`.keystore` files are gitignored and never committed).
3. See `../scripts/make_android_apk.py` and `../scripts/build_suite_v54.py`.
