#!/bin/sh
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
# The firewall rules for Pocketside's own connections: DHCP (ports 67 and 68, UDP) and DNS (port 53, UDP and
# TCP) on that connection's interface only, with the comment pocketside:<connection>. No other port is opened,
# nothing is forwarded and no rule is made for another interface.
#   internet-fw.sh up IFACE CONNECTION | down IFACE CONNECTION | undo
set -eu

say() { echo "$1: $2" >&2; }
valid_iface() {
  printf '%s\n' "$1" | grep -Eq '^[A-Za-z0-9_.-]{1,15}$' || { say "The firewall" "a network interface name is not valid."; exit 2; }
  case "$1" in tailscale*) say "The firewall" "that is not a Wi-Fi or Bluetooth interface."; exit 2 ;; esac
}
valid_conn() {
  case "$1" in
    pocketside-pan|pocketside-hotspot|pocketside-beacon) ;;
    *) say "The firewall" "that is not one of Pocketside's connections."; exit 2 ;;
  esac
}
have_ufw() {
  command -v ufw >/dev/null 2>&1 || { say "The firewall" "ufw is missing, so no rule was changed."; exit 1; }
}
# Four rules: DHCP both ways and DNS (server replies arrive on the query's flow) on this interface alone.
add_rules() {
  iface=$1; conn=$2; comment="pocketside:$conn"
  ufw allow in on "$iface" proto udp from any port 68 to any port 67 comment "$comment" >/dev/null \
    || { say "The firewall" "ufw refused the rule for this connection."; exit 1; }
  ufw allow in on "$iface" proto udp from any port 67 to any port 68 comment "$comment" >/dev/null \
    || { say "The firewall" "ufw refused the rule for this connection."; exit 1; }
  ufw allow in on "$iface" proto udp to any port 53 comment "$comment" >/dev/null \
    || { say "The firewall" "ufw refused the rule for this connection."; exit 1; }
  ufw allow in on "$iface" proto tcp to any port 53 comment "$comment" >/dev/null \
    || { say "The firewall" "ufw refused the rule for this connection."; exit 1; }
}
del_rule() {
  ufw --force delete allow in on "$iface" proto "$1" $2 comment "$comment" >/dev/null \
    || { say "The firewall" "ufw refused to remove the rule for this connection."; exit 1; }
}
del_rules() {
  iface=$1; conn=$2; comment="pocketside:$conn"
  del_rule udp "from any port 68 to any port 67"
  del_rule udp "from any port 67 to any port 68"
  del_rule udp "to any port 53"
  del_rule tcp "to any port 53"
}
all_rules() {
  have_ufw
  list=$(ufw show added 2>/dev/null) || { say "The firewall" "ufw could not list its rules."; exit 1; }
  # Only lines in our own fixed shape are read: interface and connection names are checked before any delete.
  printf '%s\n' "$list" | awk '
    $1 == "ufw" && $2 == "allow" && $3 == "in" && $4 == "on" {
      iface = $5; conn = ""
      for (i = 1; i < NF; i++) if ($i == "comment") conn = $(i + 1)
      gsub(/[^A-Za-z0-9._:-]/, "", conn)
      if (conn ~ /^pocketside:(pocketside-pan|pocketside-hotspot|pocketside-beacon)$/ && iface ~ /^[A-Za-z0-9_.-]+$/ && iface !~ /^tailscale/) {
        sub(/^pocketside:/, "", conn)
        print iface " " conn
      }
    }' | sort -u | while read -r iface conn; do
      [ -n "$iface" ] && [ -n "$conn" ] || continue
      del_rules "$iface" "$conn"
    done
}

case ${1:-} in
  up)
    [ "$#" -eq 3 ] || { echo "use: internet-fw.sh up IFACE CONNECTION" >&2; exit 2; }
    valid_iface "$2"; valid_conn "$3"; have_ufw; add_rules "$2" "$3" ;;
  down)
    [ "$#" -eq 3 ] || { echo "use: internet-fw.sh down IFACE CONNECTION" >&2; exit 2; }
    valid_iface "$2"; valid_conn "$3"; have_ufw; del_rules "$2" "$3" ;;
  undo)
    [ "$#" -eq 1 ] || { echo "use: internet-fw.sh undo" >&2; exit 2; }
    all_rules ;;
  *)
    echo "use: internet-fw.sh up IFACE CONNECTION | down IFACE CONNECTION | undo" >&2
    exit 2 ;;
esac
