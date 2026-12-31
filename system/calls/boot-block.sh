#!/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Run by pocketside-boot-block.service, as root, before the login screen: block the paired phone in Bluetooth.
# Pocketside lets it in again once you have unlocked. The address is never printed.
#   boot-block.sh [ADDRESS-FILE]
set -u
address=$(head -n1 "${1:-/etc/pocketside/phone-bt}" 2>/dev/null)
if ! printf '%s\n' "$address" | grep -Eqx '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}'; then
  echo "no usable address of the phone, so it is not blocked" >&2; exit 1
fi
device=dev_$(printf '%s' "$address" | tr 'a-f:' 'A-F_')
try=0
while [ "$try" -lt 10 ]; do        # the adapter may appear a moment after the Bluetooth service
  done_=
  for path in $(busctl --system --timeout=3 --list tree org.bluez 2>/dev/null | grep "/$device\$"); do
    busctl --system --timeout=3 set-property org.bluez "$path" org.bluez.Device1 Blocked b true 2>/dev/null && done_=1
  done
  if [ -n "$done_" ]; then echo "the phone is blocked for Bluetooth"; exit 0; fi
  try=$((try + 1)); sleep "${PAUSE:-0.5}"
done
echo "the phone was not found in Bluetooth, so it is not blocked" >&2
exit 1
