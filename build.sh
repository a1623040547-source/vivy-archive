#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk="${ANDROID_HOME:?}/platforms/android-36/android.jar"
export PATH="$ANDROID_HOME/build-tools/36.0.0:$PATH"
mkdir -p build
out=$(mktemp -d build/compile.XXXXXX)
mkdir "$out/classes" "$out/dex"
src=src
manifest=AndroidManifest.xml
name=Archive
resources=()
if [[ ${1:-} == probe ]]; then
    src=tests/probe
    manifest=tests/probe/AndroidManifest.xml
    name=Probe
    mkdir "$out/assets"
else
    aapt2 compile --dir res -o "$out/res.zip"
    resources=("$out/res.zip")
    python3 -c 'from pack import *; import sys; pack(json.loads(Path("books/cookbook.json").read_text()), Path(sys.argv[1]))' "$out/assets"
fi
javac -encoding UTF-8 -source 17 -target 17 -cp "$sdk" -d "$out/classes" "$src"/*.java
jar cf "$out/app.jar" -C "$out/classes" .
d8 --min-api 29 --lib "$sdk" --output "$out/dex" "$out/app.jar"
aapt2 link -I "$sdk" -A "$out/assets" --version-code "${REVISION:-6}" --version-name 1.0.0 --manifest "$manifest" -o "$out/raw.apk" ${resources[@]+"${resources[@]}"}
(cd "$out/dex"; zip -q ../raw.apk classes.dex)
zipalign 4 "$out/raw.apk" "$out/aligned.apk"
apksigner sign --ks "$HOME/.android/debug.keystore" --ks-pass pass:android --ks-key-alias androiddebugkey --out build/$name-debug.apk "$out/aligned.apk"
apksigner verify build/$name-debug.apk
