#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The battery option switched off: its option.json has the documented fields, its package is not imported, its name
is not ready, it has no state key or memory file, it starts no nmcli call and takes no command. Switched on, its
package loads, the helper is told the option has a phone part, and its name is ready only while the phone is here."""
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
    "name": "battery", "title": "Phone battery notices",
    "says": "Tells you when your phone's battery is low or full and, with NetworkManager, when you leave a network "
            "and your phone stays behind.",
    "phone": True, "app": False, "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False,
    "bar": [], "tested": "",
}
spec = json.loads((L.SRC / "options" / "battery" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "battery"
cls = parts.load_file("option_battery_check", folder / "__init__.py", "Option", folder)
L.check("the option part is a Part with no commands", issubclass(cls, parts.Part) and cls.COMMANDS == (),
        getattr(cls, "COMMANDS", None))

work = Path(tempfile.mkdtemp(prefix="option-battery-off-"))
try:
    bin_dir = work / "bin"
    bin_dir.mkdir()
    calls = work / "nmcli.log"
    nmcli = bin_dir / "nmcli"
    nmcli.write_text("#!/bin/sh\n"
                     f"printf '%s\\n' \"$*\" >> {calls}\n"
                     "exit 1\n")
    nmcli.chmod(0o755)
    env = {"PATH": f"{bin_dir}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "PK_BATTERY_NMCLI_LOG": str(calls)}

    # 1. default off: no import, no ready name, no state key, no memory file, no nmcli and no command
    box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}, env=env).start()
    try:
        s = box.wait_state(lambda s: s.get("ready") is not None, 8)
        L.check("off: the service is up", bool(s))
        ok, mods = box.command(["modules"])
        L.check("off: no option package is imported", ok and "option_battery" not in mods, mods)
        L.check("off: battery is not ready, has no state key, no charged key, and the setting says off",
                bool(s) and "battery" not in s["ready"] and "battery" not in s and "charged" not in s["phone"]
                and s["on"]["battery"] is False,
                s and (s.get("ready"), sorted(s), s.get("phone"), s.get("on", {}).get("battery")))
        L.check("off: no battery memory file is made",
                not (box.state_dir / "battery.json").exists()
                and not list(box.state_dir.glob(".battery.json.*")) if box.state_dir.exists() else True,
                box.state_dir)
        L.check("off: no nmcli call is made", not calls.exists(), calls.read_text() if calls.exists() else "")
        ok, text = box.command(["battery"])
        L.check("off: battery takes no command of its own", not ok and text == "That command wasn't understood.", text)
        listing = box.cli("option")
        L.check("the option list names battery with the documented sentence",
                "battery" in listing.stdout and EXPECTED["says"] in listing.stdout, listing.stdout)
        r = box.cli("option", "battery", "on")
        L.check("switching on: exit 0 and the service says it is restarting",
                r.returncode == 0 and "battery is on" in r.stdout and "restarting" in r.stdout, r.stdout)
        L.check("switching on writes the setting", json.loads(
            (box.config / "settings.json").read_text())["on"]["battery"] is True)
        L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
        L.check("switching on asks systemd to restart the unit",
                ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
        L.check("the log names the option and its restart",
                "option battery is on" in box.log() and "restarting itself after a change of battery" in box.log(),
                box.log()[-400:])
    finally:
        box.close()

    # 2. on: loaded, told to the helper as a phone part, ready only while the phone is connected
    box2 = L.Box(settings={"on": {"battery": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                 env=env).start()
    try:
        s2 = box2.wait_state(lambda s: s.get("ready") is not None, 8)
        L.check("on: the service is up", bool(s2))
        ok, mods = box2.command(["modules"])
        L.check("on: the option package is imported under option_battery", ok and "option_battery" in mods, mods)
        L.check("on without the phone: battery is not ready, has no state key and phone.charged is false",
                "battery" not in s2["ready"] and "battery" not in s2 and s2["phone"].get("charged") is False,
                (s2.get("ready"), sorted(s2), s2.get("phone")))
        L.check("on: no memory file is made before any low battery",
                not (box2.state_dir / "battery.json").exists(), box2.state_dir)
        ok, text = box2.command(["battery"])
        L.check("battery still has no command", not ok and text == "That command wasn't understood.", text)
        p = L.Peer(box2).dial()
        s3 = box2.wait_state(lambda s: "battery" in s["ready"] and s["phone"]["bridge"], 8)
        L.check("on: battery is ready while the phone is connected", bool(s3), (box2.state() or {}).get("ready"))
        hello = [m for m in p.seen if m.get("do") == "hello"]
        L.check("the greeting tells the helper that battery is a phone option",
                bool(hello) and "battery" in hello[0].get("options", []), hello and hello[0].get("options"))
        ph = (box2.state() or {}).get("phone", {})
        L.check("on while connected: phone.charged is false", ph.get("charged") is False, ph)
        L.check("on: battery adds no top-level state key", "battery" not in (box2.state() or {}),
                sorted((box2.state() or {}).keys()))
        p.close()
        s4 = box2.wait_state(lambda s: not s["phone"]["bridge"], 8)
        L.check("when the phone goes, battery is no longer ready and phone.charged is false",
                bool(s4) and "battery" not in s4["ready"] and s4["phone"].get("charged") is False,
                s4 and (s4.get("ready"), s4.get("phone")))
    finally:
        box2.close()
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
