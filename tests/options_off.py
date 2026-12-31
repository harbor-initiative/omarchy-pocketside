# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option that is off is not imported and not loaded (quick): the running service has no package of it, its
names are not ready, its commands are not taken; switching it on asks for the restart, which then loads it."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

root = L.make_options(tempfile.mkdtemp(prefix="options-off-"))
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}, patch={"parts.OPTIONS_DIR": str(root)}).start()
try:
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no option package is in the running service", ok and mods == "", mods)
    L.check("off: its name is not ready", bool(s) and "lock" not in s["ready"], s and s["ready"])
    ok, text = box.command(["lockdemo"])
    L.check("off: its command is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: the setting says off", bool(s) and s["on"]["lock"] is False)

    r = box.cli("option", "lock", "on")
    L.check("switching on: exit 0, and the service says it restarts", r.returncode == 0
            and "restarting" in r.stdout, r.stdout)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching on: systemd is asked to restart the unit", ["--user", "restart", "--no-block", "pocketside"]
            in box.calls("systemctl"))
    L.check("switching on: the answer came before the restart was asked for",
            box.log().count("restarting itself") == 1)
    # the restart itself is systemd's; a new service run loads what is on
    box.stop()
    box.proc = None
    box.start()
    s = box.wait_state(lambda s: "lock" in (s.get("ready") or []), 8)
    L.check("a new run: the option that was switched on is loaded and ready", bool(s))
    ok, mods = box.command(["modules"])
    L.check("a new run: its package is imported", ok and "option_lock" in mods, mods)
finally:
    box.close()
L.finish()
