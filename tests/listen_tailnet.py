# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The listener (quick): it listens on this computer's tailnet address, and only there: the kernel's own table
shows the port bound to that address, not to all addresses."""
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
    return found


box = L.Box(patch={"common.ALLOWED_NETS": ["127.0.0.0/8"]}).start()
try:
    L.check("the listener is up", bool(box.wait_state(lambda s: s is not None, 8)) and "listening on the Tailscale address"
            in box.log())
    L.check("it listens on the tailnet address the service was given (127.0.0.1)", listeners(box.port) == ["127.0.0.1"],
            listeners(box.port))
    L.check("it does not listen on all addresses", "0.0.0.0" not in listeners(box.port))
    s = socket.create_connection(("127.0.0.1", box.port), 3)
    s.close()
    L.check("a connection to that address is accepted", True)
finally:
    box.close()
L.finish()
