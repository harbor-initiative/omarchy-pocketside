# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A phone that goes: when its helper closes, or stops answering, the state says so and the log names it; a second
helper takes over from the first, which is closed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(network="wifi").start()
try:
    p = L.Peer(box).dial()
    L.check("connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    p.close()
    s = box.wait_state(lambda s: not s["phone"]["bridge"], 8)
    L.check("the phone closes: the state says it is not connected", bool(s) and not s["phone"]["connected"])
    L.check("the phone closes: the reason is written", bool(s) and s["phone"]["reason"] is not None)
    L.check("the phone closes: the log names the end", "phone disconnected: " in box.log())

    quiet = L.Peer(box, silent=True).dial()
    L.check("a silent helper is connected at first", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    L.until(15, lambda: "phone missed" in box.log())
    L.check("a silent helper: missed pings are counted and the link is dropped", "phone missed" in box.log())
    L.check("a silent helper: the connection is closed by the service", quiet.closed.wait(5))
    quiet.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    first = L.Peer(box).dial()
    box.wait_state(lambda s: s["phone"]["bridge"], 8)
    second = L.Peer(box).dial()
    L.check("two helpers: the first is closed when the second connects", first.closed.wait(8))
    L.check("two helpers: the second one is the helper", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    L.check("two helpers: the log says the first was replaced", "phone disconnected: replaced" in box.log())
    second.close()
finally:
    box.close()
L.finish()
