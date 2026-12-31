#!/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Builds pocketside-camera from the source beside this file: build.sh OUT. Needs gcc and pkg-config.
# On failure it prints one line and exits 1; nothing is left at OUT (the build goes to a temporary name first).
here=$(cd "$(dirname "$0")" && pwd)
out=$1
libs="libpipewire-0.3 libavcodec libavfilter libavutil libva libva-drm"
fail() { echo "pocketside-camera cannot be built: $1"; exit 1; }
[ -n "$out" ] || fail "no output name given"
command -v gcc >/dev/null 2>&1 || fail "gcc is missing"
command -v pkg-config >/dev/null 2>&1 || fail "pkg-config is missing"
pkg-config --exists $libs || fail "a library is missing (PipeWire, FFmpeg or VA-API development files)"
tmp="$out.build.$$"
trap 'rm -f "$tmp"' EXIT
gcc -O2 -Wall -Wextra -Wno-unused-parameter -o "$tmp" "$here/pocketside-camera.c" $(pkg-config --cflags --libs $libs) 2>/dev/null \
  || fail "the compiler failed"
mv -f "$tmp" "$out" || fail "the program could not be put in place"
trap - EXIT
