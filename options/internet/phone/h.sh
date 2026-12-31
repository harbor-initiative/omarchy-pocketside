#!/system/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# One request on the Bluetooth socket: send a nonce, accept only status, on or off with the key's proof.
D=${D:-$(dirname "$0")}; K=$(cat "$D/key" 2>/dev/null)
cap(){ [ -f "$D/log" ] && [ "$(wc -c < "$D/log" 2>/dev/null || echo 0)" -gt 100000 ] && { tail -n 200 "$D/log" | tail -c 100000 > "$D/log.n" && mv "$D/log.n" "$D/log"; }; }
log(){ cap; echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$D/log"; }
case "$K" in ""|*[!0-9a-f]*) log "refused: no key"; echo "ERR proof"; exit 0;; esac
[ "${#K}" -eq 64 ] || { log "refused: no key"; echo "ERR proof"; exit 0; }
h(){ printf %s "$1" | sha256sum | cut -c1-64; }
sdk(){ getprop ro.build.version.sdk 2>/dev/null | tr -d '\r\n'; }
up(){ dumpsys tethering 2>/dev/null | grep -qE '^[[:space:]]*[A-Za-z0-9_.-]+ - TetheredState'; }
generic_off(){
  cmd wifi stop-tethering >/dev/null 2>&1 && return 0
  cmd tethering stop >/dev/null 2>&1 && return 0
  return 1
}
N=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n'); echo "$N"
read -t 6 C R || exit 0
case "$C" in status|on|off) ;; *) log "refused: unknown request"; echo "ERR request"; exit 0;; esac
[ "$R" = "$(h "$K:$(h "$K:$N:$C")")" ] || { log "refused: wrong proof"; echo "ERR proof"; exit 0; }
case "$C" in
  status) up && echo "OK on" || echo "OK off";;
  on) log "asked for the hotspot"; : > "$D/keep"
      i=0; while [ -e "$D/stopping" ] && [ $i -lt 20 ]; do sleep 0.3; i=$((i+1)); done
      setsid sh "$D/hs.sh" </dev/null >/dev/null 2>&1 &
      i=0; while [ $i -lt 14 ]; do up && { echo "OK on"; exit 0; }; sleep 0.4; i=$((i+1)); done
      log "hotspot did not start"; echo "ERR start";;
  off) log "asked to stop the hotspot"; echo stop > "$D/stop"
       if generic_off; then
         i=0; while up && [ $i -lt 15 ]; do sleep 0.2; i=$((i+1)); done
       fi
       if up && [ "$(sdk)" = "37" ]; then
         service call tethering 5 i32 0 s16 com.android.shell i32 -1 null >/dev/null 2>&1
         i=0; while up && [ $i -lt 15 ]; do sleep 0.2; i=$((i+1)); done
       fi
       if up; then log "hotspot did not stop"; echo "ERR off"; else echo "OK off"; fi;;
esac
