# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: kit is not imported, not ready, has no state key, its commands are not taken and it makes no
file or folder of its own. Switched on without the phone it loads, is not ready, and makes no memory yet."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "kit", "title": "Testing kit",
    "says": "For your own app builds: install them after you confirm, read their logs, set dark mode and big text. "
            "Web servers on this computer whose port you give become reachable from the phone's browser.",
    "phone": True, "app": False, "needs": [], "programs": ["xdg-terminal-exec"],
    "packages": ["xdg-terminal-exec"], "android": [34, 37], "root": False, "bar": ["Row", "Page"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "kit" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: kit's package is not imported", not (ok and "option_kit" in mods), mods)
    L.check("off: kit is not ready, has no state key, and the setting says off",
            bool(s) and "kit" not in s["ready"] and "kit" not in s and s["on"]["kit"] is False,
            s and (s.get("ready"), s.get("on"), sorted(s)))
    for cmd in (["apk", "open", "com.example.app"], ["look"], ["door", "1024"], ["applog", "open"]):
        ok, text = box.command(cmd)
        L.check(f"off: command {cmd[0]} is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no memory or phone folder of its own is made",
            not (box.state_dir / "kit.json").exists()
            and not (box.dir / "data" / "pocketside" / "kit").exists())
finally:
    box.close()

box2 = L.Box(settings={"on": {"kit": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s2 = box2.wait_state(lambda s: s.get("on", {}).get("kit") is True and "kit" not in s.get("broken", []), 8)
    L.check("on: kit loads when xdg-terminal-exec is on PATH", bool(s2), s2 and s2.get("broken"))
    ok, mods = box2.command(["modules"])
    L.check("on: the option package is imported under option_kit", ok and "option_kit" in mods, mods)
    L.check("on without a bridge: kit is not ready and its state is the empty kit",
            bool(s2) and "kit" not in s2.get("ready", [])
            and s2.get("kit") == {"apps": [], "busy": None, "look": None, "doors": [], "said": None},
            (s2.get("ready"), s2.get("kit")) if s2 else None)
    L.check("on: no kit.json is made before an app is installed", not (box2.state_dir / "kit.json").exists())
finally:
    box2.close()
L.finish()
