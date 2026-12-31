# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option switch asks systemd to restart the service. A restart that fails is logged and said to the user; one
that works is not reported as a failure."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def run(fail):
    options = L.make_options(tempfile.mkdtemp(prefix="pocketside-options-"))
    env = {"FAKE_SYSTEMCTL_FAIL": "1"} if fail else {}
    box = L.Box(env=env, patch={"parts.OPTIONS_DIR": str(options)})
    box.start()
    try:
        r = box.cli("option", "lock", "on")
        saved = json.loads((box.config / "settings.json").read_text())["on"]["lock"]
        L.until(10, lambda: "restarting lock" in box.log(), 0.1)
        L.until(10, lambda: len(box.calls("systemctl")) >= 1 or "restart failed" in box.log(), 0.1)
        return r.returncode, saved, box.log(), box.calls("systemctl")
    finally:
        box.close()


code, saved, log, calls = run(fail=True)
L.check("a restart that fails: the switch is saved and the answer is exit 0", code == 0 and saved is True, code)
L.check("a restart that fails: it is logged once", log.count("restart failed") == 1, log[-300:])
L.check("a restart that fails: systemd was asked to restart the unit", any("restart" in c for c in calls), calls)

code, saved, log, calls = run(fail=False)
L.check("a restart that works: no failure is logged", "restart failed" not in log, log[-300:])
L.check("a restart that works: systemd was asked to restart the unit", any("restart" in c for c in calls), calls)
reset = ["--user", "reset-failed", "pocketside"]
restart = ["--user", "restart", "--no-block", "pocketside"]
L.check("an option's restart clears the unit's failures first, so it is not counted as a crash",
        reset in calls and restart in calls and calls.index(reset) < calls.index(restart), calls)
L.finish()
