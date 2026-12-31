# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Two helpers with the right certificate: the newer one replaces the older, the older one's connection is closed,
the state keeps one helper, and when the newer one leaves none is left."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box().start()
try:
    first = L.Peer(box).dial()
    L.check("the first helper is connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    second = L.Peer(box).dial()
    L.until(8, lambda: "disconnected: replaced" in box.log())
    L.check("a second helper replaces the first: the log says so", "disconnected: replaced" in box.log())
    # 2 s: the client's own socket timeout is 5 s, so only the service closing the connection can answer in time
    L.check("the first helper's connection is closed by the service", first.closed.wait(2))
    L.check("the state still has one helper connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    second.close()
    L.check("when the second helper leaves, no helper is connected",
            bool(box.wait_state(lambda s: not s["phone"]["bridge"], 8)))
finally:
    box.close()
L.finish()
