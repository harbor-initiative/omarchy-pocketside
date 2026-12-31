# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The LAN listener: with link=lan it binds only the first explicit LAN address, never the wildcard address, and
never calls Tailscale; with no LAN address it waits and gives the lan_off_here reason without exposing an address."""
import socket
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def listeners(port):
    """The addresses the kernel lists as listening on this port (IPv4)."""
    found = []
    with open("/proc/net/tcp") as f:
        for line in f.read().splitlines()[1:]:
            cols = line.split()
            local, state = cols[1], cols[3]
            addr, p = local.split(":")
            if state == "0A" and int(p, 16) == port:
                found.append(socket.inet_ntoa(struct.pack("<I", int(addr, 16))))
    return sorted(found)


box = L.Box(settings={"link": "lan"},
            patch={"common.lan_addresses": {"returns": ["127.0.0.1", "127.0.0.2"]}}).start()
try:
    L.check("LAN mode: the listener is up and says so",
            bool(box.wait_state(lambda s: s is not None, 8))
            and "listening on the local network address" in box.log(), box.log()[-200:])
    L.check("LAN mode: it listens only on the first selected address", listeners(box.port) == ["127.0.0.1"],
            listeners(box.port))
    L.check("LAN mode: it never listens on all addresses", "0.0.0.0" not in listeners(box.port))
    L.check("LAN mode: Tailscale is never invoked", box.calls("tailscale") == [], box.calls("tailscale"))
    s = socket.create_connection(("127.0.0.1", box.port), 3)
    s.close()
    L.check("LAN mode: a connection to that address is accepted", True)
    st = box.state() or {}
    L.check("LAN mode: no Tailscale-off need or reason stands",
            (st.get("needs") or {}).get("code") != "tailscale_off_here"
            and (st.get("phone") or {}).get("reason", {}).get("code") != "tailscale_off_here", st.get("needs"))
    r = box.cli("check")
    L.check("LAN check reports the LAN row and no Tailscale row",
            "lan:" in r.stdout and "tailscale:" not in r.stdout, r.stdout)
    L.check("LAN check never invokes Tailscale", box.calls("tailscale") == [], box.calls("tailscale"))
    r = box.cli("start")
    L.check("LAN start never invokes Tailscale",
            box.calls("tailscale") == [] and "Tailscale" not in r.stdout, (r.stdout, box.calls("tailscale")))
finally:
    box.close()

box = L.Box(settings={"link": "lan"}, patch={"common.lan_addresses": {"returns": []}}).start()
try:
    L.check("LAN off: it waits and logs the fixed form",
            L.until(8, lambda: "no local network address, waiting" in box.log()), box.log()[-200:])
    L.check("LAN off: nothing listens", listeners(box.port) == [], listeners(box.port))
    L.check("LAN off: Tailscale is never invoked", box.calls("tailscale") == [], box.calls("tailscale"))
    s = box.wait_state(lambda st: (st.get("phone") or {}).get("reason", {}).get("code") == "lan_off_here", 8)
    L.check("LAN off: the phone reason is lan_off_here", bool(s), (box.state() or {}).get("phone"))
    need = (box.state() or {}).get("needs") or {}
    L.check("LAN off: the need code is lan_off_here with an allowed action",
            need.get("code") == "lan_off_here" and need.get("action") in ("setup", "start", "reconnect", "update"),
            need)
    L.check("LAN off: no address appears in the log or state need",
            "127.0.0.1" not in box.log() and "192.168." not in box.log(), box.log()[-200:])
finally:
    box.close()
L.finish()
