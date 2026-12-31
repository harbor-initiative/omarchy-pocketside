#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The quiet option switched off: its option.json has the documented fields, its package is not imported, its name
is not ready, it has no state key, no memory file and no timer, and it takes no command. Switching on loads it; an
app left out refuses it with the documented sentence."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "quiet", "title": "Quiet my phone too",
    "says": "While Do Not Disturb is on here, your phone goes quiet too. Calls won't ring.",
    "phone": False, "app": True, "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False,
    "bar": [], "tested": "",
}
spec = json.loads((L.SRC / "options" / "quiet" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

words = json.loads((L.SRC / "options" / "quiet" / "i18n" / "en.json").read_text())
L.check("the option's words are present, plain and start with its name",
        bool(words) and all(k.startswith("quiet.") for k in words)
        and "Your phone is quiet too. Calls won't ring." in words.values()
        and "Keep it ringing" in words.values()
        and "Your phone couldn't go quiet. Run pocketside setup." in words.values(), words)

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "quiet"
cls = parts.load_file("option_quiet_check", folder / "__init__.py", "Option", folder)
L.check("the option part is a Part with no commands", issubclass(cls, parts.Part) and cls.COMMANDS == (),
        getattr(cls, "COMMANDS", None))

# 1. default off: no import, no ready name, no state key, no memory file, no command
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no option package is imported", ok and "option_quiet" not in mods, mods)
    L.check("off: quiet is not ready, has no state key, no phone.quiet, and the setting says off",
            bool(s) and "quiet" not in s["ready"] and "quiet" not in s
            and "quiet" not in s["phone"] and s["on"]["quiet"] is False,
            s and (s.get("ready"), sorted(s), s.get("phone"), s.get("on", {}).get("quiet")))
    L.check("off: no quiet memory file is made",
            not (box.state_dir / "quiet.json").exists()
            and not list(box.state_dir.glob(".quiet.json.*")) if box.state_dir.exists() else True,
            box.state_dir)
    ok, text = box.command(["quiet"])
    L.check("off: quiet takes no command of its own", not ok and text == "That command wasn't understood.", text)
    ok, text = box.command(["quiet", "on"])
    L.check("off: a guessed quiet command is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no option note for quiet is logged", "option quiet:" not in box.log(), box.log()[-300:])
    listing = box.cli("option")
    L.check("the option list names quiet with the documented sentence",
            "quiet" in listing.stdout and EXPECTED["says"] in listing.stdout, listing.stdout)
    r = box.cli("option", "quiet", "on")
    L.check("switching on: exit 0 and the service says it is restarting",
            r.returncode == 0 and "quiet is on" in r.stdout and "restarting" in r.stdout, r.stdout)
    L.check("switching on writes the setting", json.loads(
        (box.config / "settings.json").read_text())["on"]["quiet"] is True)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching on asks systemd to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
    L.check("the log names the option and its restart",
            "option quiet is on" in box.log() and "restarting itself after a change of quiet" in box.log(),
            box.log()[-400:])
finally:
    box.close()

# 2. on without the app: loaded, not ready, no memory file, state key says off
box2 = L.Box(settings={"on": {"quiet": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s2 = box2.wait_state(lambda s: s.get("on", {}).get("quiet") is True
                         and "quiet" not in s.get("broken", []), 8)
    L.check("on: the service is up", bool(s2))
    ok, mods = box2.command(["modules"])
    L.check("on: the option package is imported under option_quiet", ok and "option_quiet" in mods, mods)
    L.check("on without the app: quiet is not ready, phone.quiet false, the state key says off",
            bool(s2) and "quiet" not in s2["ready"] and s2["phone"].get("quiet") is False
            and s2.get("quiet") == {"on": False, "until": 0},
            s2 and (s2.get("ready"), s2.get("phone"), s2.get("quiet")))
    L.check("on: no memory file is made before the first-time card", not (box2.state_dir / "quiet.json").exists(),
            box2.state_dir)
    ok, text = box2.command(["quiet"])
    L.check("quiet still has no command while on", not ok and text == "That command wasn't understood.", text)
finally:
    box2.close()

# 3. app left out: switching on is refused with the title and setup sentence
box3 = L.Box(settings={"alerts": False}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box3.wait_state(lambda s: s.get("ready") is not None, 8)
    before = (box3.config / "settings.json").read_text()
    r = box3.cli("option", "quiet", "on")
    want = "Quiet my phone too needs Pocketside's app on your phone. Put it in with: pocketside setup app"
    L.check("with the alerts app left out, switching quiet on is refused with its title and the setup command",
            r.returncode == 1 and r.stdout.strip() == want, (r.returncode, r.stdout))
    L.check("the refused switch is not written and does not restart",
            (box3.config / "settings.json").read_text() == before
            and "restarting itself after a change of quiet" not in box3.log())
finally:
    box3.close()
L.finish()
