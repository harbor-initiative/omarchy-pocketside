# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The listener refuses every other address: an address outside the tailnet range is not used, Tailscale off is
waited for, and an address the computer does not have is retried and logged, never crashed on."""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def refused(port):
    try:
        socket.create_connection(("127.0.0.1", port), 1).close()
        return False
    except OSError:
        return True


box = L.Box(patch={"common.ALLOWED_NETS": ["100.64.0.0/10"]}, env={"FAKE_TS_IP": "127.0.0.1"}).start()
try:
    L.until(8, lambda: "not listening: the address is not on the tailnet" in box.log())
    L.check("an address outside the tailnet range: not used", "not listening: the address is not on the tailnet"
            in box.log())
    L.check("an address outside the tailnet range: nothing listens on the port", refused(box.port))
    s = box.wait_state(lambda s: s is not None, 8)
    L.check("an address outside the tailnet range: the state gives a reason", bool(s) and s["phone"]["reason"] is not None)
finally:
    box.close()

box = L.Box(patch={"common.ALLOWED_NETS": ["100.64.0.0/10"]},
            env={"FAKE_TS_IP": "100.64.0.9"}).start()
try:
    L.until(8, lambda: "cannot listen yet" in box.log())
    L.check("a tailnet address this computer does not have: retried and logged", "cannot listen yet (EADDRNOTAVAIL)"
            in box.log(), box.log()[-200:])
    L.check("the service is still up after that", box.proc.poll() is None)
finally:
    box.close()

box = L.Box(env={"FAKE_TS_OFF": "1"}).start()
try:
    L.until(8, lambda: "Tailscale is off here, waiting" in box.log())
    L.check("Tailscale off: waits and says so", "Tailscale is off here, waiting" in box.log())
    L.check("Tailscale off: nothing listens", refused(box.port))
finally:
    box.close()
L.finish()
