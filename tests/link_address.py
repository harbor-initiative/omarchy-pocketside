# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The tailnet address moves while the service runs: the listener moves to the new address, and the old one is
closed; the network change that tells the service of it is the one the kernel's watch makes."""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def accepts(ip, port):
    try:
        socket.create_connection((ip, port), 1).close()
        return True
    except OSError:
        return False


box = L.Box(stand_ins={"screen": str(L.FAKE / "screen_probe.py")}).start()
try:
    port = box.port
    L.check("on the first address: the service accepts there", accepts("127.0.0.1", port))
    (box.fake_dir / "ts_ip").write_text("127.0.0.5\n")
    box.command(["probe", "linknet"])
    moved = L.until(10, lambda: accepts("127.0.0.5", port))
    L.check("the address moved: the service listens on the new address", bool(moved), box.log()[-200:])
    L.check("the address moved: the old address is closed", not accepts("127.0.0.1", port))
finally:
    box.close()
L.finish()
