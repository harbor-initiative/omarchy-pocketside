#!/system/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Starts the hotspot by the generic command first and stops it again when nobody uses it. Leaves a hotspot
# the person started alone. The fixed tethering transaction is used on Android API 37 only.
D=${D:-$(dirname "$0")}; T=${T:-15}
cap(){ [ -f "$D/log" ] && [ "$(wc -c < "$D/log" 2>/dev/null || echo 0)" -gt 100000 ] && { tail -n 200 "$D/log" | tail -c 100000 > "$D/log.n" && mv "$D/log.n" "$D/log"; }; }
log(){ cap; echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$D/log"; }
sdk(){ getprop ro.build.version.sdk 2>/dev/null | tr -d '\r\n'; }
tif(){ dumpsys tethering 2>/dev/null | awk '/ - TetheredState/ {print $1; exit}'; }
up(){ dumpsys tethering 2>/dev/null | grep -qE '^[[:space:]]*[A-Za-z0-9_.-]+ - TetheredState'; }
generic_on(){
  cmd wifi start-tethering >/dev/null 2>&1 && return 0
  cmd tethering start >/dev/null 2>&1 && return 0
  return 1
}
generic_off(){
  cmd wifi stop-tethering >/dev/null 2>&1 && return 0
  cmd tethering stop >/dev/null 2>&1 && return 0
  return 1
}
fixed_on(){ service call tethering 4 i32 1 i32 48 i32 0 i32 0 i32 0 i32 0 i32 0 i32 1 i32 1 i32 0 i32 -1 i32 -1 i32 -1 s16 com.android.shell i32 -1 null >/dev/null 2>&1; }
fixed_off(){ service call tethering 5 i32 0 s16 com.android.shell i32 -1 null >/dev/null 2>&1; }
start_hotspot(){
  if generic_on; then
    i=0; while ! up && [ $i -lt 15 ]; do sleep 0.4; i=$((i+1)); done
    up && return 0
  fi
  if [ "$(sdk)" = "37" ]; then
    fixed_on
    i=0; while ! up && [ $i -lt 15 ]; do sleep 0.4; i=$((i+1)); done
    up && return 0
  fi
  return 1
}
stop_hotspot(){
  if generic_off; then
    i=0; while up && [ $i -lt 15 ]; do sleep 0.2; i=$((i+1)); done
  fi
  if up && [ "$(sdk)" = "37" ]; then
    fixed_off
    i=0; while up && [ $i -lt 15 ]; do sleep 0.2; i=$((i+1)); done
  fi
  ! up
}
trap 'rm -f "$D/stop" "$D/keep" "$D/stopping"' EXIT
: > "$D/keep"
i=0; while [ -e "$D/stopping" ] && [ $i -lt 20 ]; do sleep 0.3; i=$((i+1)); done
if up; then log "hotspot was already on, keeping it on"; exit 0; fi
rm -f "$D/stop" "$D/keep" "$D/stopping"
if ! start_hotspot; then log "hotspot failed to start"; exit 1; fi
log "hotspot on"
seen=0; idle=0
while sleep "$T"; do
  [ -f "$D/stop" ] && { log "hotspot stopped on request"; exit 0; }
  up || { log "hotspot was switched off elsewhere"; exit 0; }
  if [ -f "$D/keep" ]; then rm -f "$D/keep"; seen=0; idle=0; fi
  alive=0
  IF=$(tif)
  if [ -n "$IF" ]; then
    for ip in $(ip -4 neigh show dev "$IF" 2>/dev/null | grep -v FAILED | awk '{print $1}'); do
      ping -c1 -W1 "$ip" >/dev/null 2>&1 && alive=1
    done
  fi
  if [ "$alive" = 1 ]; then
    [ "$seen" = 0 ] && log "phone is using the hotspot"
    seen=1; idle=0
  else
    idle=$((idle+15))
  fi
  { [ "$seen" = 0 ] && [ "$idle" -ge 150 ]; } || { [ "$seen" = 1 ] && [ "$idle" -ge 180 ]; } || continue
  : > "$D/stopping"
  if [ -f "$D/keep" ]; then rm -f "$D/keep" "$D/stopping"; seen=0; idle=0; log "asked again just in time, staying on"; continue; fi
  if stop_hotspot; then rm -f "$D/stopping"; log "nobody on the hotspot, switched it off"; exit 0; fi
  rm -f "$D/stopping"; log "hotspot did not stop"; exit 1
done
