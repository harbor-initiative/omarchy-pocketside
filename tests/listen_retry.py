# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The listener waits for its address when another program holds it (quick): the log says it cannot listen yet, and
it listens as soon as the address is free."""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box()
blocker = socket.socket()
blocker.bind(("127.0.0.1", box.port))
box.start()
try:
    L.check("another program holds the address: the log says the listener cannot listen yet",
            L.until(8, lambda: "cannot listen yet (EADDRINUSE), will retry" in box.log()))
    blocker.close()
    L.check("when the address is free, the listener listens at its next try (every 10 s until then)",
            L.until(14, lambda: "listening on the Tailscale address" in box.log()))
    L.check("and the command socket answers", box.command(["status"])[0])
finally:
    blocker.close()
    box.close()
L.finish()
