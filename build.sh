#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk="${ANDROID_HOME:?}/platforms/android-36/android.jar"
export PATH="$ANDROID_HOME/build-tools/36.0.0:$PATH"
mkdir -p build
if [[ ${1:-} == release ]]; then
    : "${REVISION:?Set the release version code}" "${ARCHIVE_KEYSTORE:?}" "${ARCHIVE_STORE_PASS_FILE:?}"
    [[ $REVISION =~ ^[1-9][0-9]*$ ]]
fi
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
    python3 preflight.py --assets "$out/assets"
fi
javac -encoding UTF-8 -source 17 -target 17 -cp "$sdk" -d "$out/classes" "$src"/*.java
jar cf "$out/app.jar" -C "$out/classes" .
d8 --min-api 29 --lib "$sdk" --output "$out/dex" "$out/app.jar"
aapt2 link -I "$sdk" -A "$out/assets" --version-code "${REVISION:-7}" --version-name 1.0.0 --manifest "$manifest" -o "$out/raw.apk" ${resources[@]+"${resources[@]}"}
(cd "$out/dex"; zip -q ../raw.apk classes.dex)
zipalign 4 "$out/raw.apk" "$out/aligned.apk"
if [[ ${1:-} == release ]]; then
    apk="Archive-1.0.0-r$REVISION.apk"
    apksigner sign --ks "$ARCHIVE_KEYSTORE" --ks-pass "file:$ARCHIVE_STORE_PASS_FILE" --ks-key-alias archive --v4-signing-enabled false --out "$out/$apk" "$out/aligned.apk"
    apksigner verify --print-certs "$out/$apk" > "$out/certificate.txt"
    python3 - "$out" "$apk" "$REVISION" <<'PYTHON'
import hashlib,json,pathlib,re,sys
out,asset,revision=pathlib.Path(sys.argv[1]),sys.argv[2],int(sys.argv[3])
cert=(out/'certificate.txt').read_text()
fingerprints=re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)$',cert,re.M)
if fingerprints!=['a46befe102216f3662024e17764f5679a55aff69b21914f251e87f2c6b80b967']:
    raise SystemExit('Unexpected release signer')
data=(out/asset).read_bytes()
manifest=dict(id='archive',runtime='device',hostApi=1,package='dev.vivy.archive',versionCode=revision,
              signerSha256=fingerprints[0],bytes=len(data),tag=f'v1.0.0-r{revision}',asset=asset,sha256=hashlib.sha256(data).hexdigest())
(out/'skill.json').write_text(json.dumps(manifest,indent=2)+'\n')
PYTHON
    mv "$out/$apk" "build/$apk"
    mv "$out/skill.json" build/skill.json
    exit 0
fi
apksigner sign --ks "$HOME/.android/debug.keystore" --ks-pass pass:android --ks-key-alias androiddebugkey --out build/$name-debug.apk "$out/aligned.apk"
apksigner verify build/$name-debug.apk
