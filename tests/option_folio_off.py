#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The folio option switched off: its option.json has the documented fields, its package is not imported, its name is
not ready and it has no state key, no plugin file is made, and switching it on without folio is refused with the
documented sentence. Switched on with folio present, its package is loaded and names folio, still with no state key
and no plugin file made by the service."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "folio", "title": "Send to Phone in Folio",
    "says": "Adds \"Send to Phone\" to the file manager's menu. It only sends the files you choose.",
    "phone": False, "app": False, "needs": [], "programs": ["folio"], "packages": ["folio"], "root": False,
    "bar": [], "tested": "",
}
spec_path = L.SRC / "options" / "folio" / "option.json"
spec = json.loads(spec_path.read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)
sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "folio"
cls = parts.load_file("option_folio_check", folder / "__init__.py", "Option", folder)
part = cls(None)
L.check("the option part is a Part and names only folio",
        isinstance(part, parts.Part) and part.names() == ["folio"], part.names())


def make_path(folder, folio=False):
    """A PATH with the stand-ins the service needs and no folio program, unless asked."""
    folder.mkdir(parents=True)
    for name in ("systemctl", "tailscale"):
        (folder / name).symlink_to(L.FAKE / name)
    (folder / "python3").symlink_to(sys.executable)
    xdg = shutil.which("xdg-user-dir")
    if xdg:
        (folder / "xdg-user-dir").symlink_to(xdg)
    if folio:
        program = folder / "folio"
        program.write_text("#!/bin/sh\nexit 0\n")
        program.chmod(0o755)
    return folder


base = Path(tempfile.mkdtemp(prefix="option-folio-off-"))

# 1. default off: no import, no ready name, no state key, no file of its own, and switching on needs folio
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            env={"PATH": str(make_path(base / "bin-off"))}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no option package is imported", ok and "option_folio" not in mods, mods)
    L.check("off: folio is not ready, has no state key, and the setting says off",
            bool(s) and "folio" not in s["ready"] and "folio" not in s and s["on"]["folio"] is False,
            s and (s.get("ready"), s.get("on")))
    L.check("off: no folio plugin file or folder is made", not (box.dir / "data" / "folio").exists(),
            box.dir / "data")
    settings_before = (box.config / "settings.json").read_text()
    r = box.cli("option", "folio", "on")
    L.check("switching on without folio: refused with the documented sentence",
            r.returncode == 1 and r.stdout.strip() == "folio needs folio. Install folio.",
            (r.returncode, r.stdout, r.stderr))
    L.check("switching on without folio: the setting file is unchanged",
            (box.config / "settings.json").read_text() == settings_before)
    listing = box.cli("option")
    L.check("option list: folio is listed with the documented sentence",
            "folio" in listing.stdout and EXPECTED["says"] in listing.stdout, listing.stdout)
finally:
    box.close()

# 2. on with folio present: the package loads and names folio, but adds no state key and creates no plugin file
box2 = L.Box(settings={"on": {"folio": True}},
             stand_ins={"screen": str(L.FAKE / "stand_in.py")},
             env={"PATH": str(make_path(base / "bin-on", folio=True))}).start()
try:
    s2 = box2.wait_state(lambda s: "folio" in (s.get("ready") or []), 8)
    L.check("on: folio is loaded and ready when the program is there", bool(s2), (box2.state() or {}).get("ready"))
    ok, mods = box2.command(["modules"])
    L.check("on: the option package is imported under option_folio", ok and "option_folio" in mods, mods)
    L.check("on: folio adds no state key", bool(s2) and "folio" not in s2, sorted(s2) if s2 else None)
    L.check("on: the service makes no folio plugin file", not (box2.dir / "data" / "folio").exists(),
            box2.dir / "data")
    L.check("on: no folio note is logged", "option folio:" not in box2.log(), box2.log()[-500:])
finally:
    box2.close()
L.finish()
