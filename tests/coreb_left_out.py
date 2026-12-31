# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Switching on an option with app true while the alerts app was left out is refused with one sentence naming the
option's title; an option without an app part can still be switched on."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-left-out-"))
for name, title, app in (("apps", "Example apps", True), ("camera", "Example camera", False)):
    folder = ROOT / name
    folder.mkdir(mode=0o700)
    (folder / "option.json").write_text(json.dumps({"name": name, "title": title, "says": f"The {name} option.",
                                                     "phone": True, "app": app, "needs": [], "programs": [],
                                                     "packages": [], "android": [34, 37], "root": False, "tested": ""}))
    (folder / "__init__.py").write_text("from parts import Part\n\n\nclass Option(Part):\n    pass\n")

box = L.Box(settings={"alerts": False}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    before = (box.config / "settings.json").read_text()
    r = box.cli("option", "apps", "on")
    want = "Example apps needs Pocketside's app on your phone. Put it in with: pocketside setup app"
    L.check("an app option with the alerts app left out is refused with the title and the setup command",
            r.returncode == 1 and r.stdout.strip() == want, (r.returncode, r.stdout))
    L.check("the refused switch is not written and does not restart",
            box.config.joinpath("settings.json").read_text() == before
            and "restarting itself after a change of apps" not in box.log(),
            box.config.joinpath("settings.json").read_text()[:80])

    r = box.cli("option", "camera", "on")
    saved = json.loads((box.config / "settings.json").read_text()).get("on") or {}
    L.check("an option without an app part can be switched on while alerts are left out",
            r.returncode == 0 and saved.get("camera") is True, (r.returncode, r.stdout, saved))
finally:
    box.close()

box = L.Box(settings={"alerts": True}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    r = box.cli("option", "apps", "on")
    saved = json.loads((box.config / "settings.json").read_text()).get("on") or {}
    L.check("with the alerts app present, the same option switches on",
            r.returncode == 0 and saved.get("apps") is True, (r.returncode, r.stdout, saved))
finally:
    box.close()
L.finish()
