# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: ring is not imported, is not ready, has no state key, its command is not taken, its app
component is not named in hello, and it makes no file or folder of its own."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "ring", "title": "Find my phone",
    "says": "Makes your phone ring loudly for 30 seconds from here, also when it is on silent.",
    "phone": False, "app": True, "needs": [], "programs": [], "packages": [],
    "android": [34, 37], "root": False, "bar": ["Tile", "Row"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "ring" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: ring's package is not imported", not (ok and "option_ring" in mods), mods)
    L.check("off: ring is not ready, has no state key, and the setting says off",
            bool(s) and "ring" not in s["ready"] and "ring" not in s and s["on"]["ring"] is False,
            s and (s.get("ready"), s.get("on"), sorted(s)))
    r = box.cli("ring", "on")
    L.check("off: ring's command is not taken", r.returncode == 1
            and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))
    app = L.Peer(box, who="app").dial()
    try:
        app.send({"type": "hello", "can": ["ring"], "battery": 80, "charging": False})
        hello = L.until(5, lambda: next((m for m in app.seen if m.get("do") == "hello"), None))
        L.check("off: the hello to the app does not name ring", bool(hello) and "ring" not in hello.get("options", []),
                hello)
    finally:
        app.close()
    L.check("off: no file or folder of its own is made",
            not (box.dir / "state" / "pocketside" / "ring.json").exists()
            and not (box.dir / "cache" / "pocketside" / "ring").exists())
finally:
    box.close()
L.finish()
