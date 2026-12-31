#!/system/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# Waits for the phone's Bluetooth PAN address and listens there only, one connection at a time.
D=${D:-$(dirname "$0")}; P=${P:-47555}; I=bt-pan
mkdir -p "$D" 2>/dev/null; chmod 700 "$D" 2>/dev/null
rm -f "$D/stop" "$D/keep" "$D/stopping" "$D/cin" "$D/cout" "$D/log.n" 2>/dev/null
cap(){ [ -f "$D/log" ] && [ "$(wc -c < "$D/log" 2>/dev/null || echo 0)" -gt 100000 ] && { tail -n 200 "$D/log" | tail -c 100000 > "$D/log.n" && mv "$D/log.n" "$D/log"; }; }
log(){ cap; echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$D/log"; }
addr(){ ip -4 addr show dev "$I" 2>/dev/null | grep -oE 'inet [0-9.]+' | cut -c6- | head -n 1; }
M=; N=
change(){
  [ -n "$M" ] || { ip -4 monitor address 2>/dev/null |& M=$!; exec 3<&p; }
  read -t 60 -r x <&3; r=$?
  [ $r = 0 ] || [ $r -gt 128 ] && return
  kill $M 2>/dev/null; M=; sleep 2
}
serve(){
  rm -f "$D/cin" "$D/cout"; mkfifo "$D/cin" "$D/cout" 2>/dev/null || return
  timeout 16 nc -s "$IP" -l -p "$P" < "$D/cin" > "$D/cout" 2>/dev/null & N=$!
  timeout 14 sh "$D/h.sh" > "$D/cin" < "$D/cout" 2>/dev/null
  kill "$N" 2>/dev/null; wait "$N" 2>/dev/null
  rm -f "$D/cin" "$D/cout"
}
trap 'kill $M $N 2>/dev/null; rm -f "$D/cin" "$D/cout" "$D/svc.pid"; exit 0' TERM INT HUP
trap 'kill $M $N 2>/dev/null; rm -f "$D/cin" "$D/cout"' EXIT
echo $$ > "$D/svc.pid"; log "helper started"
while :; do
  IP=$(addr)
  if [ -n "$IP" ]; then
    log "Bluetooth network up, listening"
    while [ "$(addr)" = "$IP" ]; do
      serve
    done
    log "Bluetooth network gone, stopped listening"
    continue
  fi
  change
done
