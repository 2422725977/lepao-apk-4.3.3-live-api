#!/usr/bin/env bash
# 无 Gradle 手工打包：aapt2 → d8 → zipalign → apksigner（产物 dist/qq-catcher.apk）
set -euo pipefail
SDK=${ANDROID_HOME:-$HOME/Library/Android/sdk}
BT=$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)
AJ=$(ls -d "$SDK"/platforms/android-* | sort -V | tail -1)/android.jar
cd "$(dirname "$0")"
rm -rf build && mkdir -p build/classes build/dex dist
javac -nowarn --release 11 -cp "$AJ" -d build/classes $(find src -name '*.java')
"$BT/d8" --min-api 21 --lib "$AJ" --output build/dex $(find build/classes -name '*.class')
"$BT/aapt2" link -o build/base.apk --manifest AndroidManifest.xml -I "$AJ" \
  --min-sdk-version 21 --target-sdk-version 33
cp build/base.apk build/u.apk && cp build/dex/classes.dex build/classes.dex
(cd build && zip -q -X u.apk classes.dex)
"$BT/zipalign" -f 4 build/u.apk build/a.apk
[ -f debug.keystore ] || keytool -genkeypair -keystore debug.keystore -storepass android \
  -keypass android -alias androiddebugkey -dname "CN=Android Debug,O=Android,C=US" \
  -keyalg RSA -keysize 2048 -validity 10000 -storetype PKCS12 >/dev/null 2>&1
"$BT/apksigner" sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android \
  --ks-key-alias androiddebugkey --min-sdk-version 21 --out dist/qq-catcher.apk build/a.apk 2>/dev/null
echo "built: $(pwd)/dist/qq-catcher.apk"
