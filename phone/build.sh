#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:-/opt/android-sdk}"
BT="$SDK/build-tools/34.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
OUT="$HERE/dist"
BUILD="$HERE/build"

if [ ! -x "$BT/aapt2" ] || [ ! -f "$PLATFORM" ]; then
  echo "Android SDK 34 not found under $SDK (need platforms/android-34 and build-tools/34.0.0)" >&2
  exit 1
fi

rm -rf "$BUILD"
mkdir -p "$BUILD/classes" "$BUILD/dex" "$OUT"

echo "[1/7] aapt2 link"
"$BT/aapt2" compile --dir "$HERE/app/res" -o "$BUILD/res.zip"
"$BT/aapt2" link -o "$BUILD/base.apk" \
  --manifest "$HERE/app/AndroidManifest.xml" \
  -I "$PLATFORM" \
  -A "$HERE/app/assets" \
  "$BUILD/res.zip" \
  --min-sdk-version 24 --target-sdk-version 34

echo "[2/7] javac"
find "$HERE/app/src" -name '*.java' > "$BUILD/sources.txt"
javac -encoding UTF-8 -source 8 -target 8 \
  -bootclasspath "$PLATFORM" -d "$BUILD/classes" @"$BUILD/sources.txt" 2>/dev/null || \
javac -encoding UTF-8 -source 8 -target 8 \
  -bootclasspath "$PLATFORM" -d "$BUILD/classes" @"$BUILD/sources.txt"

echo "[3/7] d8"
"$BT/d8" --release --min-api 24 --lib "$PLATFORM" --output "$BUILD/dex" $(find "$BUILD/classes" -name '*.class')

echo "[4/7] add classes.dex"
python3 - "$BUILD/base.apk" "$BUILD/dex/classes.dex" "$BUILD/unsigned.apk" <<'PY'
import shutil, sys, zipfile
shutil.copyfile(sys.argv[1], sys.argv[3])
with zipfile.ZipFile(sys.argv[3], "a", zipfile.ZIP_DEFLATED) as z:
    z.write(sys.argv[2], "classes.dex")
PY

echo "[5/7] zipalign"
"$BT/zipalign" -f 4 "$BUILD/unsigned.apk" "$BUILD/aligned.apk"

echo "[6/7] debug keystore"
if [ ! -f "$BUILD/debug.keystore" ]; then
  keytool -genkeypair -keystore "$BUILD/debug.keystore" -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi

echo "[7/7] apksigner"
"$BT/apksigner" sign --ks "$BUILD/debug.keystore" --ks-pass pass:android --key-pass pass:android \
  --min-sdk-version 24 --out "$OUT/VelaMusicPacker.apk" "$BUILD/aligned.apk"
"$BT/apksigner" verify --print-certs "$OUT/VelaMusicPacker.apk" | head -4
echo "built: $OUT/VelaMusicPacker.apk ($(stat -c%s "$OUT/VelaMusicPacker.apk") bytes)"
