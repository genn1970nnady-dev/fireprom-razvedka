#!/usr/bin/env bash
# Сборка APK «Разведка» без Gradle: aapt2 → javac → d8 → zipalign → apksigner.
#
# Требуется: JDK 11+, android.jar (platform 34) и build-tools 34.
# Пути по умолчанию: /home/user/android/android-14 (build-tools), /home/user/android/android-34 (platform),
# переопределяются переменными BUILD_TOOLS и PLATFORM.
#
#   ./mobile/build.sh            # собрать debug-APK
#   SKIP_SNAPSHOT=1 ./mobile/build.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
cd "$HERE"

KEYTOOL="${KEYTOOL:-$(command -v keytool || echo /usr/lib/jvm/jdk-11/bin/keytool)}"
BUILD_TOOLS="${BUILD_TOOLS:-/home/user/android/android-14}"
PLATFORM="${PLATFORM:-/home/user/android/android-34}"
ANDROID_JAR="$PLATFORM/android.jar"
OUT="$HERE/build"
APK_NAME="razvedka-0.2.0.apk"

for bin in aapt2 d8 zipalign apksigner; do
  [ -x "$BUILD_TOOLS/$bin" ] || { echo "нет $BUILD_TOOLS/$bin — укажите BUILD_TOOLS"; exit 1; }
done
[ -f "$ANDROID_JAR" ] || { echo "нет android.jar — укажите PLATFORM"; exit 1; }

echo "== 1/6 снимок данных =="
if [ "${SKIP_SNAPSHOT:-0}" != "1" ]; then
  python3 "$ROOT/tools/make_snapshot.py"
fi

echo "== 2/6 ресурсы (aapt2 compile/link) =="
rm -rf "$OUT" && mkdir -p "$OUT/compiled" "$OUT/classes" "$OUT/dex"
"$BUILD_TOOLS/aapt2" compile --dir res -o "$OUT/compiled/res.zip"
"$BUILD_TOOLS/aapt2" link \
  -o "$OUT/base.apk" \
  -I "$ANDROID_JAR" \
  --manifest AndroidManifest.xml \
  -A assets \
  --min-sdk-version 21 \
  --target-sdk-version 34 \
  --version-code 3 --version-name 0.2.0 \
  "$OUT/compiled/res.zip"

echo "== 3/6 javac =="
find java -name '*.java' > "$OUT/sources.txt"
javac -source 8 -target 8 -encoding UTF-8 -nowarn \
  -bootclasspath "$ANDROID_JAR" -classpath "$ANDROID_JAR" \
  -d "$OUT/classes" @"$OUT/sources.txt" 2>&1 | grep -v "^Note:" || true

echo "== 4/6 dex (d8) =="
find "$OUT/classes" -name '*.class' > "$OUT/classes.txt"
"$BUILD_TOOLS/d8" --min-api 21 --lib "$ANDROID_JAR" --output "$OUT/dex" @"$OUT/classes.txt"
(cd "$OUT/dex" && zip -q -X "$OUT/base.apk" classes.dex)

echo "== 5/6 zipalign =="
"$BUILD_TOOLS/zipalign" -f -p 4 "$OUT/base.apk" "$OUT/aligned.apk"

echo "== 6/6 подпись =="
KEYSTORE="$HERE/debug.keystore"
if [ ! -f "$KEYSTORE" ]; then
  "$KEYTOOL" -genkeypair -keystore "$KEYSTORE" -storepass android -keypass android \
    -alias razvedka -keyalg RSA -keysize 2048 -validity 10950 \
    -dname "CN=Razvedka, OU=Fayerprom, O=Fayerprom, L=Saint-Petersburg, C=RU" >/dev/null 2>&1
  echo "создан debug.keystore (пароль android)"
fi
"$BUILD_TOOLS/apksigner" sign \
  --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \
  --min-sdk-version 21 \
  --out "$HERE/$APK_NAME" "$OUT/aligned.apk"
"$BUILD_TOOLS/apksigner" verify --verbose "$HERE/$APK_NAME" | head -5

"$BUILD_TOOLS/aapt2" dump badging "$HERE/$APK_NAME" 2>/dev/null | head -6

echo
echo "готово: mobile/$APK_NAME ($(du -h "$HERE/$APK_NAME" | cut -f1))"
