#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""With another protocol number the bridge link keeps pings only: non-id lines are ignored, while the same protocol's
lock line is still taken in."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

box = L.Box().start()
try:
    p = L.Peer(box, proto=99).dial()
    L.check("another protocol bridge connects with needs service_old",
            bool(box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "service_old", 8)))
    p.send({"type": "lock", "locked": True, "secure": True})
    time.sleep(0.5)
    s = box.state()
    L.check("a lock line from another protocol is ignored", s and s["phone"]["locked"] is not True,
            s and s["phone"])
    L.check("the link stays connected after the ignored line", s and s["phone"]["bridge"] is True, s and s["phone"])
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    q = L.Peer(box).dial()
    box.wait_state(lambda s: s["phone"]["bridge"], 8)
    q.send({"type": "lock", "locked": True, "secure": True})
    s = box.wait_state(lambda s: s["phone"]["locked"] is True, 5)
    L.check("the same protocol's lock line is taken in", bool(s), box.state() and box.state().get("phone"))
    q.close()
finally:
    box.close()
L.finish()
