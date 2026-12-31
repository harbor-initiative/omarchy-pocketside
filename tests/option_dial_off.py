#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial option switched off: option.json has the documented fields, its package is not imported, its command is
not taken, it has no state key and no file of its own is made; switched on it loads, adds no state key, and its card
comes only after a valid tel: link. Its `names()` is dial only while the phone's bridge can dial."""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "dial", "title": "Call numbers on the phone",
    "says": "A phone number you click here can be put into your phone's dialler. Pocketside asks first, and you still press call on the phone.",
    "phone": True, "app": False, "needs": [], "programs": ["xdg-mime"], "packages": ["xdg-utils"],
    "android": [34, 37], "root": False, "bar": [], "tested": "",
}
spec = json.loads((L.SRC / "options" / "dial" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)


def path_for(box):
    folder = box.dir / "dialbin"
    folder.mkdir(exist_ok=True)
    (folder / "xdg-mime").symlink_to(HERE / "_stand_xdg.py")
    box.env["PATH"] = f"{folder}:{box.env['PATH']}"


# 1. off: no import, no ready name, no state key, command not taken, no file made
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")})
path_for(box)
box.start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: dial's package is not imported", not (ok and "option_dial" in mods), mods)
    L.check("off: dial is not ready, has no state key, and the setting says off",
            bool(s) and "dial" not in s["ready"] and "dial" not in s and s["on"]["dial"] is False,
            s and (s.get("ready"), s.get("on"), sorted(s)))
    ok, text = box.command(["dial", "number"], "5550100")
    L.check("off: dial's command is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no desktop entry, mimeapps.list or card is made",
            not (box.dir / "data" / "applications" / "pocketside-tel.desktop").exists()
            and not (box.config / "mimeapps.list").exists()
            and not (box.fake_dir / "notify.log").exists())
finally:
    box.close()

# 2. on without a phone bridge: loaded, no state key, no file of its own, names() empty until the bridge can dial
box = L.Box(settings={"on": {"dial": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")})
path_for(box)
box.start()
box.cli("locked", "no")
try:
    s = box.wait_state(lambda s: s.get("on", {}).get("dial") is True and "dial" not in s.get("broken", []), 8)
    L.check("on: dial is loaded when xdg-mime is on PATH", bool(s))
    ok, mods = box.command(["modules"])
    L.check("on: the option package is imported under option_dial", ok and "option_dial" in mods, mods)
    L.check("on: without a bridge that can dial, dial is not ready and adds no state key",
            bool(s) and "dial" not in s.get("ready", []) and "dial" not in s,
            (s.get("ready"), sorted(s)) if s else None)
    L.check("on: no file of its own is made by the service",
            not (box.dir / "data" / "applications" / "pocketside-tel.desktop").exists()
            and not (box.config / "mimeapps.list").exists())
    L.check("on: no option log line for dial is written", "option dial:" not in box.log()
            and "dial" not in [line.split()[0] for line in box.log().splitlines() if line.startswith("dial")],
            box.log()[-300:])
    # the option part's names() follows the bridge's can
    sys.path.insert(0, str(L.SRC / "service"))
    import parts  # noqa: E402
    folder = L.SRC / "options" / "dial"
    cls = parts.load_file("option_dial_names", folder / "__init__.py", "Option", folder)

    class Link:
        can = {"bridge": frozenset()}

    class Svc:
        link = Link()
        locked = staticmethod(lambda: False)

    part = cls(Svc())
    L.check("names() is empty while the bridge cannot dial", part.names() == [], part.names())
    Link.can = {"bridge": frozenset({"screen", "dial"})}
    L.check("names() is dial when the bridge can dial", part.names() == ["dial"], part.names())
finally:
    box.close()
L.finish()
