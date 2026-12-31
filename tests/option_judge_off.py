#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: judge is not imported, not ready, has no state key, its command is not taken, the bridge is not
told to load it, the bar sees no reason to load its button, mark or line, and no file or folder of its own is made."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "judge", "title": "What needs me?",
    "says": "Marks the alerts that may need you, using a model on your phone. It never answers, deletes, opens or "
            "calls anything. It can be wrong.",
    "phone": True, "app": False, "needs": [], "programs": [], "packages": [],
    "android": [34, 37], "root": False, "bar": ["AlertsHead", "AlertItem", "Line"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "judge" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: judge's package is not imported", not (ok and "option_judge" in mods), mods)
    L.check("off: judge is not ready, has no state key, and the setting says off",
            bool(s) and "judge" not in s["ready"] and "judge" not in s and s["on"]["judge"] is False,
            s and (s.get("ready"), s.get("on"), sorted(s)))
    L.check("off: no judge need is shown", s.get("needs") is None or s["needs"].get("code") != "judge_model")
    r = box.cli("judge")
    L.check("off: judge's command is not taken", r.returncode == 1
            and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))
    bridge = L.Peer(box, who="bridge").dial()
    try:
        hello = L.until(5, lambda: next((m for m in bridge.seen if m.get("do") == "hello"), None))
        L.check("off: the hello to the bridge does not name judge",
                bool(hello) and "judge" not in hello.get("options", []), hello)
    finally:
        bridge.close()
    L.check("off: no file or folder of its own is made",
            not (box.state_dir / "judge.json").exists()
            and not (box.dir / "cache" / "pocketside" / "judge").exists()
            and not (box.state_dir / "judge").exists())
finally:
    box.close()
L.finish()
