#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Settings written outside the running service (setup's choices and app steps) take effect at once: selected core
switches show in state and ready without a restart, and alerts:false -> true lets an app option switch on."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-settings-reload-"))
APPS = ROOT / "apps"
APPS.mkdir(mode=0o700)
(APPS / "option.json").write_text(json.dumps({
    "name": "apps", "title": "Example apps", "says": "The apps option.", "phone": False, "app": True,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(APPS / "__init__.py").write_text("from parts import Part\n\n\nclass Option(Part):\n    pass\n")

SCREEN = str(L.FAKE / "stand_in.py")


def write_settings(box, change):
    path = box.config / "settings.json"
    data = json.loads(path.read_text())
    change(data)
    tmp = box.config / "settings.json.tmp"
    tmp.write_text(json.dumps(data, indent=1) + "\n")
    os.replace(tmp, path)


# alerts: false -> true written by `setup app`; the running service must see it before the next switch.
box = L.Box(settings={"alerts": False}, patch={"parts.OPTIONS_DIR": str(ROOT)},
            stand_ins={"screen": SCREEN}).start()
try:
    s = box.wait_state(lambda s: s is not None, 8)
    L.check("alerts left out: state says alerts_out and alerts is not ready",
            bool(s) and s.get("alerts_out") is True and "alerts" not in s["ready"], s and (s.get("alerts_out"), s["ready"]))
    write_settings(box, lambda d: d.__setitem__("alerts", True))
    s = box.wait_state(lambda s: s.get("alerts_out") is not True and "alerts" in s["ready"], 6)
    L.check("alerts true written outside: ready names alerts again with no restart",
            bool(s) and "alerts" in s["ready"], box.state() and box.state().get("ready"))
    L.check("alerts true written outside: no systemctl restart was needed",
            not any("restart" in " ".join(c) for c in box.calls("systemctl")), box.calls("systemctl"))
    r = box.cli("option", "apps", "on")
    saved = json.loads((box.config / "settings.json").read_text())["on"]
    L.check("after setup app writes alerts true, switching an app option on is accepted",
            r.returncode == 0 and "apps is on" in r.stdout and "needs Pocketside's app" not in r.stdout
            and saved.get("apps") is True, (r.returncode, r.stdout, saved))
finally:
    box.close()

# setup choices first-run writes the selected core switches after `connected` started the service.
box = L.Box(settings={"on": {}}, stand_ins={"screen": SCREEN})
(box.config / "settings.json").unlink()           # first setup: choices writes settings for the first time
box.start()
try:
    picked = ("clipboard", "replies", "photos")   # choices numbers 1, 3, 4
    s = box.wait_state(lambda s: s is not None, 8)
    L.check("first-run service starts with every switch off",
            bool(s) and all(s["on"].get(n) is False for n in picked), s and s.get("on"))
    r = subprocess.run([sys.executable, "-B", "-I", str(HERE / "_setup_child.py"), str(L.SRC), "choices", "0"],
                       input="1 3 4\n", env=box.env, capture_output=True, text=True, timeout=30)
    L.check("setup choices step runs and writes its switches", r.returncode == 0
            and json.loads((box.config / "settings.json").read_text())["on"]["replies"] is True,
            (r.returncode, r.stdout[-200:], r.stderr[-200:]))
    s = box.wait_state(lambda s: all(s["on"].get(n) is True for n in picked), 10)
    L.check("setup choices' switches appear in state.on at once without a separate restart",
            bool(s) and all(s["on"].get(n) is True for n in picked), box.state() and box.state().get("on"))
    L.check("a chosen switch that reports ready (replies) is in ready at once",
            bool(s) and "replies" in s["ready"], box.state() and box.state().get("ready"))
    L.check("core switches from setup choices need no service restart",
            not any("restart" in " ".join(c) for c in box.calls("systemctl")), box.calls("systemctl"))
finally:
    box.close()
L.finish()
