#!/bin/bash
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Builds the phone's part of Pocketside: bridge.dex, one option-<name>.dex for each options/<name>/phone folder,
# the unsigned app (when there is one), LICENSE and SHA256SUMS, packed into pocketside-phone-<version>.zip.
# The same sources give the same bytes with the tools in phone/versions (see phone/README.md).
# Usage: phone/build.sh [--root DIR] [--out DIR] [--app DIR]
#   --root  the repository (default: the one this file is in)
#   --out   the folder for the zip (default: <root>/build)
#   --app   the app's folder (default: <root>/phone/app, when it is there)
# JAVA_HOME (a JDK named in phone/versions) and ANDROID_SDK (the SDK folder) must be set.
set -e -o pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
OUT=""
APP=""
while [ $# -gt 0 ]; do
    case "$1" in
        --root) ROOT=$(cd "$2" && pwd); shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --app) APP=$(cd "$2" && pwd); shift 2 ;;
        *) echo "usage: phone/build.sh [--root DIR] [--out DIR] [--app DIR]" >&2; exit 2 ;;
    esac
done
[ -n "$OUT" ] || OUT="$ROOT/build"
if [ -z "$APP" ] && [ -f "$ROOT/phone/app/AndroidManifest.xml" ]; then APP="$ROOT/phone/app"; fi
: "${JAVA_HOME:?Set JAVA_HOME to the JDK folder named in phone/versions.}"
: "${ANDROID_SDK:?Set ANDROID_SDK to the Android SDK folder.}"
export PATH="$JAVA_HOME/bin:$PATH"

# The build stops before any work when a tool differs from the one this build was checked with.
jdk_info=$(java -version 2>&1)
have_jdk=$(printf '%s\n' "$jdk_info" | sed -n 1p)
want_jdk=$(sed -n 's/^jdk: //p' "$HERE/versions")
have_build=$(printf '%s\n' "$jdk_info" | sed -n 2p)
want_build=$(sed -n 's/^jdk-build: //p' "$HERE/versions")
if [ "$have_jdk" != "$want_jdk" ] || [ "$have_build" != "$want_build" ]; then
    echo "The JDK at JAVA_HOME reports '$have_jdk / $have_build', but this build was checked with '$want_jdk / $want_build'. Point JAVA_HOME at that JDK." >&2
    exit 3
fi
bt=$(sed -n 's/^build-tools: //p' "$HERE/versions")
bt_rev=$(sed -n 's/^Pkg.Revision=//p' "$ANDROID_SDK/build-tools/$bt/source.properties" 2>/dev/null || true)
if [ "$bt_rev" != "$bt" ]; then
    echo "The build-tools in ANDROID_SDK are revision '$bt_rev', but this build needs '$bt'." >&2
    exit 3
fi
platform=$(sed -n 's/^platform: //p' "$HERE/versions")
pf=${platform% revision *}
pf_rev=${platform##* }
if ! grep -qx "Pkg.Revision=$pf_rev" "$ANDROID_SDK/platforms/$pf/source.properties" 2>/dev/null; then
    echo "The platform $pf in ANDROID_SDK is not revision $pf_rev, which this build needs." >&2
    exit 3
fi
check_file_hash() {
    local want have
    want=$(sed -n "s/^$1: //p" "$HERE/versions")
    [ -n "$want" ] || { echo "phone/versions has no $1: $3 is not checked, so the build stops." >&2; exit 3; }
    have=$(sha256sum "$2" 2>/dev/null | cut -d' ' -f1 || true)
    if [ "$have" != "$want" ]; then
        echo "$3 in ANDROID_SDK is not the file this build was checked with. Install the same build-tools and platform again." >&2
        exit 3
    fi
}
AAPT2="$ANDROID_SDK/build-tools/$bt/aapt2"
D8="$ANDROID_SDK/build-tools/$bt/d8"
PLAT="$ANDROID_SDK/platforms/$pf/android.jar"
LAMBDA="$ANDROID_SDK/build-tools/$bt/core-lambda-stubs.jar"
check_file_hash sha256-aapt2 "$AAPT2" "aapt2"
check_file_hash sha256-d8-jar "$ANDROID_SDK/build-tools/$bt/lib/d8.jar" "d8.jar"
check_file_hash sha256-android-jar "$PLAT" "android.jar"
check_file_hash sha256-lambda-stubs "$LAMBDA" "core-lambda-stubs.jar"

# The version: one place. manifest.json when it is there, else phone/VERSION.
version=$(python3 -I -c '
import json, os, re, sys
root = sys.argv[1]
if os.path.exists(os.path.join(root, "manifest.json")):
    with open(os.path.join(root, "manifest.json"), encoding="utf-8") as f:
        v = json.load(f).get("version")
else:
    with open(os.path.join(root, "phone", "VERSION"), encoding="utf-8") as f:
        v = f.read().strip()
if not isinstance(v, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v):
    sys.exit("The version must be three numbers, like 0.1.0.")
print(v)
' "$ROOT") || { echo "The version is not three numbers: see manifest.json or phone/VERSION." >&2; exit 2; }
IFS=. read -r major minor patch <<< "$version"
version_code=$((major * 10000 + minor * 100 + patch))

W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/gen" "$W/stub-classes" "$W/core" "$W/pkg" "$OUT"

# javac of this build: the Java language level 8, and java.* only from Google's jar (-bootclasspath), as proof.
# javac 21 refuses -bootclasspath at a higher level.
jopts=(-Xlint:-options -nowarn -source 8 -target 8 -bootclasspath "$PLAT:$LAMBDA" -J-Xmx700m)

check_from_android() {  # the log of a javac -verbose run: java.* read from android.jar only
    local log=$1
    local from_jdk from_plat
    from_jdk=$(grep -c '\[loading /modules/\|\[loading jrt:/' "$log" || true)
    from_plat=$(grep -c 'android.jar(/java/' "$log" || true)
    [ "$from_jdk" = 0 ] || { echo "java.* classes came from the JDK image, not from android.jar." >&2; exit 1; }
    [ "$from_plat" -gt 0 ] || { echo "no java.* class was read from android.jar." >&2; exit 1; }
}

# The stand-ins for the hidden parts of Android: compile-only, never in a dex.
echo "Version $version (version code $version_code)"
printf 'final class Version {\n    static final String NAME = "%s";\n}\n' "$version" > "$W/gen/Version.java"
find "$ROOT/phone/stubs" -name '*.java' | LC_ALL=C sort > "$W/stubs.lst"
javac "${jopts[@]}" -d "$W/stub-classes" @"$W/stubs.lst"
(cd "$W/stub-classes" && jar cf "$W/stubs.jar" .)
(cd "$W/stub-classes" && find . -name '*.class' | sed 's#^\./##; s#\.class$##; s#^#L#; s#$#;#') | LC_ALL=C sort > "$W/stub-names.txt"

# The bridge: the core, with the version compiled in.
find "$ROOT/phone/bridge" -name '*.java' | LC_ALL=C sort > "$W/core.lst"
echo "$W/gen/Version.java" >> "$W/core.lst"
javac "${jopts[@]}" -verbose -cp "$W/stub-classes" -d "$W/core" @"$W/core.lst" > "$W/core.log" 2>&1 \
    || { grep -v '^\[' "$W/core.log" >&2; exit 1; }
check_from_android "$W/core.log"
(cd "$W/core" && jar cf "$W/core.jar" .)
mkdir "$W/bridge-dex"
"$D8" -JXmx700m --release --min-api 34 --thread-count 1 --lib "$PLAT" --classpath "$W/stubs.jar" \
    --output "$W/bridge-dex" $(find "$W/core" -name '*.class' | LC_ALL=C sort)
[ "$(ls "$W/bridge-dex" | wc -l)" = 1 ] && [ -f "$W/bridge-dex/classes.dex" ] \
    || { echo "d8 wrote more than one dex file for the bridge; the program would load only the first." >&2; exit 1; }
mv "$W/bridge-dex/classes.dex" "$W/bridge.dex"
if grep -a -q 'dismiss-keyguard\|dismissKeyguard' "$W/bridge.dex"; then
    echo "bridge.dex names the keyguard dismissal, which the phone never does." >&2; exit 1
fi

dex_classes() { "$ANDROID_SDK/build-tools/$bt/dexdump" -f "$1" 2>/dev/null | sed -n "s/.*Class descriptor *: '\(.*\)'.*/\1/p" | LC_ALL=C sort -u; }
dex_classes "$W/bridge.dex" > "$W/bridge-classes.txt"
[ -s "$W/bridge-classes.txt" ] || { echo "dexdump listed no classes in bridge.dex." >&2; exit 1; }
clash=$(LC_ALL=C comm -12 "$W/bridge-classes.txt" "$W/stub-names.txt" | wc -l)
[ "$clash" = 0 ] || { echo "stub classes are defined in bridge.dex: $clash." >&2; exit 1; }
if grep -q '^LOption_' "$W/bridge-classes.txt"; then echo "an option class is in bridge.dex." >&2; exit 1; fi

# One dex for each option: its own classes only, against the bridge's classes and stand-ins that stay out of it.
options=()
for d in "$ROOT"/options/*/phone; do
    [ -d "$d" ] || continue
    folder=$(basename "$(dirname "$d")")
    case "$folder" in _*) continue ;; esac            # folders that begin with _ are examples: never in an archive
    name=$folder
    [[ "$name" =~ ^[a-z]{2,12}$ ]] || { echo "The option folder $folder needs a name of 2 to 12 lowercase letters." >&2; exit 2; }
    o=$W/option-$name
    mkdir -p "$o/cls" "$o/dex"
    cp_opt="$W/core:$W/stub-classes"
    if [ -d "$d/stubs" ]; then
        find "$d/stubs" -name '*.java' | LC_ALL=C sort > "$o/stubs.lst"
        mkdir "$o/stub"
        javac "${jopts[@]}" -cp "$W/core:$W/stub-classes" -d "$o/stub" @"$o/stubs.lst"
        (cd "$o/stub" && jar cf "$o/stubs.jar" .)
        cp_opt="$cp_opt:$o/stub"
    fi
    find "$d" -name '*.java' -not -path '*/stubs/*' | LC_ALL=C sort > "$o/src.lst"
    if [ ! -s "$o/src.lst" ]; then continue; fi      # a phone folder of shell scripts only (internet): no dex
    javac "${jopts[@]}" -verbose -cp "$cp_opt" -d "$o/cls" @"$o/src.lst" > "$o/javac.log" 2>&1 \
        || { grep -v '^\[' "$o/javac.log" >&2; exit 1; }
    check_from_android "$o/javac.log"
    d8args=(--release --min-api 34 --thread-count 1 --lib "$PLAT" --classpath "$W/core.jar" --classpath "$W/stubs.jar")
    if [ -f "$o/stubs.jar" ]; then d8args+=(--classpath "$o/stubs.jar"); fi
    "$D8" -JXmx700m "${d8args[@]}" --output "$o/dex" $(find "$o/cls" -name '*.class' | LC_ALL=C sort)
    dex_classes "$o/dex/classes.dex" > "$o/classes.txt"
    [ -s "$o/classes.txt" ] || { echo "the option $name has no classes." >&2; exit 1; }
    clash=$(LC_ALL=C comm -12 "$o/classes.txt" <(LC_ALL=C sort "$W/bridge-classes.txt" "$W/stub-names.txt") | wc -l)
    [ "$clash" = 0 ] || { echo "the option $name carries bridge or stand-in classes: $clash." >&2; exit 1; }
    [ "$(ls "$o/dex" | wc -l)" = 1 ] && [ -f "$o/dex/classes.dex" ] \
        || { echo "d8 wrote more than one dex file for the option $name; it would load only the first." >&2; exit 1; }
    cp "$o/dex/classes.dex" "$W/option-$name.dex"
    if [ "$name" != lock ] && grep -a -q 'dismiss-keyguard\|dismissKeyguard' "$W/option-$name.dex"; then
        echo "option-$name.dex names the keyguard dismissal, which only the lock option may ask for." >&2; exit 1
    fi
    options+=("$name")
done

# The app, when there is one: unsigned, with the version in its manifest. Setup signs it on the computer.
app_note="no app: phone/app is not there yet, so the archive has no app-unsigned.apk"
if [ -n "$APP" ]; then
    a=$W/app
    mkdir -p "$a/cls" "$a/dex" "$a/gen"
    mkdir -p "$a/src-copy"
    cp -r "$APP/." "$a/src-copy/"
    sed -i -e "s/android:versionName=\"[^\"]*\"/android:versionName=\"$version\"/" \
        -e "s/android:versionCode=\"[0-9]*\"/android:versionCode=\"$version_code\"/" "$a/src-copy/AndroidManifest.xml"
    res_args=()
    if [ -d "$a/src-copy/res" ]; then
        "$AAPT2" compile --dir "$a/src-copy/res" -o "$a/res.zip"
        res_args=("$a/res.zip")
    fi
    "$AAPT2" link -o "$a/base.zip" -I "$PLAT" --manifest "$a/src-copy/AndroidManifest.xml" "${res_args[@]}" --java "$a/gen"
    find "$a/src-copy/src" "$a/gen" -name '*.java' | LC_ALL=C sort > "$a/src.lst"
    # the same javac line as the core's: Java 8 language level, java.* only from android.jar
    javac -encoding UTF-8 "${jopts[@]}" -verbose -cp "$PLAT" -d "$a/cls" @"$a/src.lst" > "$a/javac.log" 2>&1 \
        || { grep -v '^\[' "$a/javac.log" >&2; exit 1; }
    check_from_android "$a/javac.log"
    find "$a/cls" -name '*.class' | LC_ALL=C sort > "$a/classes.txt"
    mapfile -t app_classes < "$a/classes.txt"
    "$D8" -JXmx700m --release --min-api 34 --thread-count 1 --lib "$PLAT" --output "$a/dex" "${app_classes[@]}"
    if grep -a -q 'dismiss-keyguard\|dismissKeyguard' "$a/dex/classes.dex"; then
        echo "the app names the keyguard dismissal, which the phone never does." >&2; exit 1
    fi
    python3 -I "$HERE/pack.py" "$W/app-unsigned.apk" "$a/base.zip" "$a/dex"
    app_note="app: app-unsigned.apk"
fi

# The archive: the files, their SHA-256 sums, and nothing else.
cp "$W/bridge.dex" "$W/pkg/"
for n in "${options[@]}"; do cp "$W/option-$n.dex" "$W/pkg/"; done
if [ -f "$W/app-unsigned.apk" ]; then cp "$W/app-unsigned.apk" "$W/pkg/"; fi
[ -f "$ROOT/LICENSE" ] || { echo "There is no LICENSE in $ROOT." >&2; exit 2; }
cp "$ROOT/LICENSE" "$W/pkg/"
(cd "$W/pkg" && sha256sum $(ls | LC_ALL=C sort) > SHA256SUMS)
zip_name="pocketside-phone-$version.zip"
python3 -I "$HERE/pack.py" "$OUT/$zip_name.partial" "$W/pkg"
mv -f "$OUT/$zip_name.partial" "$OUT/$zip_name"

echo "bridge.dex $(stat -c %s "$W/bridge.dex") bytes"
for n in "${options[@]}"; do echo "option-$n.dex $(stat -c %s "$W/option-$n.dex") bytes"; done
echo "$app_note"
echo "built $OUT/$zip_name: $(stat -c %s "$OUT/$zip_name") bytes"
echo "sha256 $(sha256sum "$OUT/$zip_name" | cut -d' ' -f1)"
