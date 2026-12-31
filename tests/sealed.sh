#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Runs one command where it can reach nothing: an empty home, no network but loopback, no desktop, no session
# bus, no systemd, the repository read-only, and one temporary folder writable. The one file it may read beyond
# that is the manifest that POCKETSIDE_MANIFEST names, read-only, and, when POCKETSIDE_COVER names a folder, that
# folder, writable, for the coverage record; JAVA_HOME and ANDROID_SDK, when set, read-only. Usage:
# tests/sealed.sh COMMAND...
set -euo pipefail
src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/pocketside-sealed.XXXXXX")
box=
trap 'rm -rf "$tmp"' EXIT
trap 'if [ -n "$box" ]; then kill "$box" 2>/dev/null; wait "$box"; fi; exit 143' TERM INT HUP
mkdir -m 700 "$tmp/home" "$tmp/run"
extra=()
if [ -n "${POCKETSIDE_MANIFEST:-}" ]; then extra=(--ro-bind "$POCKETSIDE_MANIFEST" "$POCKETSIDE_MANIFEST"); fi
if [ -n "${POCKETSIDE_COVER:-}" ]; then extra+=(--bind "$POCKETSIDE_COVER" "$POCKETSIDE_COVER"); fi
# the Java and Android SDKs, when the environment names them, are seen read-only, also where the home is covered
envs=()
for v in JAVA_HOME ANDROID_SDK; do
  if [ -n "${!v:-}" ]; then
    envs+=(--setenv "$v" "${!v}")
    if [ -d "${!v}" ]; then extra+=(--ro-bind "${!v}" "${!v}"); fi
  fi
done
# the real home is covered by an empty folder; /run (user runtime, system bus, systemd) by an empty one.
# Not `exec`: this shell has to stay to remove the temporary folder.
nice -n 15 bwrap --die-with-parent --new-session --unshare-net --unshare-pid --unshare-ipc \
  --ro-bind / / --dev /dev --proc /proc \
  --tmpfs /tmp --bind "$tmp" "$tmp" --tmpfs /run --tmpfs "$HOME" ${extra[@]+"${extra[@]}"} \
  --ro-bind "$src" "$src" --chdir "$src" \
  --setenv HOME "$tmp/home" --setenv XDG_RUNTIME_DIR "$tmp/run" --setenv TMPDIR "$tmp" \
  --setenv POCKETSIDE_SEALED 1 --setenv PYTHONDONTWRITEBYTECODE 1 \
  --unsetenv DBUS_SESSION_BUS_ADDRESS --unsetenv WAYLAND_DISPLAY --unsetenv DISPLAY \
  --unsetenv HYPRLAND_INSTANCE_SIGNATURE --unsetenv SSH_AUTH_SOCK ${envs[@]+"${envs[@]}"} -- "$@" <&0 &
box=$!
code=0
wait "$box" || code=$?
exit "$code"
