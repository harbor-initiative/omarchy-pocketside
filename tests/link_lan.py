# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The LAN address policy and the listener's rebinding: RFC1918/link-local IPv4 only from the kernel's view (no
loopback, Tailscale/CGNAT, public or virtual interface, deduplicated); link_addresses never calls Tailscale in LAN
mode; the listener follows a changed LAN address and closes the old one."""
import asyncio
import ipaddress
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="lan-policy-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
sys.path.insert(0, str(L.SERVICE))
import _trace  # noqa: E402
_trace.install()
import common  # noqa: E402
import link  # noqa: E402
import settings  # noqa: E402

# The kernel's view is a stand-in command on PATH.
bin_dir = WORK / "bin"
bin_dir.mkdir()
ip_log = WORK / "ip.log"
ip_out = WORK / "ip.out"
script = bin_dir / "ip"
script.write_text(
    "#!/usr/bin/env -S python3 -I\n"
    "import os, sys\n"
    "from pathlib import Path\n"
    f"Path({str(ip_log)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
    f"p = Path({str(ip_out)!r})\n"
    "print(p.read_text() if p.exists() else '')\n")
script.chmod(0o755)
OLD_PATH = os.environ.get("PATH", "")
os.environ["PATH"] = f"{bin_dir}:{OLD_PATH}"
common.ROUTES = WORK / "no-route"

ip_out.write_text(
    "2: lo    inet 127.0.0.1/8 scope global lo\n"
    "3: tailscale0    inet 100.64.0.7/32 scope global tailscale0\n"
    "4: eth0    inet 8.8.8.8/24 scope global eth0\n"
    "5: wlan0    inet 192.168.20.50/24 brd 192.168.20.255 scope global dynamic wlan0\n"
    "6: wlan0    inet 192.168.20.50/24 scope global secondary wlan0\n"
    "7: eth1    inet 10.0.0.5/24 scope global eth1\n"
    "8: wlan1    inet 169.254.3.4/16 scope global wlan1\n"
    "9: docker0    inet 172.17.0.1/16 scope global docker0\n"
    "10: tailscale0    inet 192.168.9.9/24 scope global tailscale0\n"
    "11: lxdbr0    inet 10.1.2.3/24 scope global lxdbr0\n"
    "12: lxcbr0    inet 10.2.3.4/24 scope global lxcbr0\n"
    "13: incusbr0    inet 10.3.4.5/24 scope global incusbr0\n"
    "14: flannel.1    inet 10.4.5.6/24 scope global flannel.1\n"
    "15: cali1234    inet 10.5.6.7/24 scope global cali1234\n"
    "16: kube-ipvs0    inet 10.6.7.8/24 scope global kube-ipvs0\n"
    "17: vmnet1    inet 192.168.100.1/24 scope global vmnet1\n")
try:
    got = common.lan_addresses()
    L.check("lan_addresses: only RFC1918/link-local real interfaces, deduplicated, deterministic",
            got == ["10.0.0.5", "192.168.20.50", "169.254.3.4"], got)
    L.check("lan_addresses: asks the kernel for IPv4 global addresses",
            ip_log.read_text().strip() == "-4 -o addr show scope global", ip_log.read_text())
    for bad in ("127.0.0.1", "100.64.0.7", "8.8.8.8", "172.17.0.1", "0.0.0.0",
                "10.1.2.3", "10.2.3.4", "10.3.4.5", "10.4.5.6", "10.5.6.7", "10.6.7.8", "192.168.100.1"):
        L.check(f"lan_addresses: excludes {bad}", bad not in got, got)
    L.check("LAN_NETS covers RFC1918 and link-local only",
            all(any(ipaddress.ip_address(a) in n for n in common.LAN_NETS)
                for a in ("10.1.2.3", "172.16.0.1", "172.31.255.255", "192.168.0.1", "169.254.1.1"))
            and not any(any(ipaddress.ip_address(a) in n for n in common.LAN_NETS)
                        for a in ("127.0.0.1", "100.64.0.7", "172.15.0.1", "172.32.0.1", "8.8.8.8")))
    original_ts = common.tailscale_ip
    common.tailscale_ip = lambda: (_ for _ in ()).throw(AssertionError("Tailscale called in LAN mode"))
    try:
        L.check("link_addresses('lan') uses LAN addresses", common.link_addresses("lan") == got, got)
    finally:
        common.tailscale_ip = original_ts
    ip_out.write_text("")
    L.check("lan_addresses: no usable address gives empty", common.lan_addresses() == [])
    ip_out.write_text(
        "2: lo inet 127.0.0.1/8 scope global lo\n"
        "3: tailscale0 inet 100.64.0.7/32 scope global tailscale0\n")
    L.check("lan_addresses: only loopback/tailnet gives empty", common.lan_addresses() == [])
finally:
    os.environ["PATH"] = OLD_PATH


def accepts(ip, port):
    try:
        socket.create_connection((ip, port), 1).close()
        return True
    except OSError:
        return False


# The listener follows a changed LAN address and closes the old one.
config = WORK / "config/pocketside"
config.mkdir(parents=True, mode=0o700)
port = L.free_port()
(config / "settings.json").write_text(json.dumps({"port": port, "link": "lan"}))
settings.FILE = config / "settings.json"
settings.LOCK = config / "settings.lock"
common.CONFIG = config
common.STATE = WORK / "state/pocketside"
common.EVENTS = common.STATE / "events.log"
common.LINK = config / "link"
common.LINK.mkdir(parents=True, mode=0o700)
for name in ("computer.key", "computer.crt", "bridge.crt"):
    (common.LINK / name).write_text("test\n")
current = ["127.0.0.1"]
common.lan_addresses = lambda: list(current)


class Parts:
    def each(self, *a, **k):
        pass


class Svc:
    def __init__(self):
        self.tasks = set()
        self.parts = Parts()
        self.plugin_gone = False

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        return t

    def publish(self):
        pass


async def scenario():
    svc = Svc()
    ln = link.Link(svc)
    task = asyncio.create_task(ln.listen())
    try:
        for _ in range(60):
            if accepts("127.0.0.1", port):
                break
            await asyncio.sleep(0.05)
        L.check("listener: binds the first LAN address", accepts("127.0.0.1", port))
        current[:] = ["127.0.0.2"]
        ln.network_changed()
        moved = False
        for _ in range(60):
            if accepts("127.0.0.2", port) and not accepts("127.0.0.1", port):
                moved = True
                break
            await asyncio.sleep(0.05)
        L.check("listener: moves to the new LAN address and closes the old one", moved)
        current[:] = []
        ln.network_changed()
        gone = False
        for _ in range(60):
            if not accepts("127.0.0.2", port):
                gone = True
                break
            await asyncio.sleep(0.05)
        L.check("listener: closes when the LAN address disappears", gone)
        L.check("listener: says LAN is off once", "no local network address, waiting" in common.EVENTS.read_text())
        L.check("listener: the reason is lan_off_here", ln.reason()["code"] == "lan_off_here", ln.reason())
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


asyncio.run(scenario())
L.finish()
