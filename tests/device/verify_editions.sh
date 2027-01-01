#!/bin/bash
# Usage: set ANDROID_SERIAL to an isolated emulator; run from the Archive root.
set -eu
case "${ANDROID_SERIAL:-}" in emulator-[0-9]*) ;; *) exit 2;; esac
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
out=$(mktemp -d)
sdk="${ANDROID_HOME:?}/platforms/android-36/android.jar"
javac --release 11 -classpath "$sdk" -d "$out" application/skills/archive/native/Archive{Seed,Terms,Book,Edition,Catalog,Review}.java tests/device/EditionProbe.java
d8 --lib "$sdk" --min-api 28 --output "$out/probe.jar" "$out"/app/vivy/android/*.class
dest=$(adb shell mktemp -d /data/local/tmp/arc.XXXXXX|tr -d '\r')
[[ "$dest" =~ ^/data/local/tmp/arc\.[a-zA-Z0-9]+$ ]]
adb push "$out/probe.jar" "$dest/probe.jar" >&2
adb shell "mkdir $dest/data && chmod 444 $dest/probe.jar && CLASSPATH=$dest/probe.jar app_process /system/bin app.vivy.android.EditionProbe $dest/data"
