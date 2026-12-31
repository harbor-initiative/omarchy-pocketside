#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The apps option switched off: its option.json has the documented fields, its package is not imported, its name is
not ready, it has no state key, no timer and no command; the app's door is off; switching on loads it with the app,
and with the app left out it stays on, is not ready, and its commands answer with the documented sentence."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "apps", "title": "Alerts open here",
    "says": "A click on an alert, or its Open button, opens the app in a window here, on a second screen of your phone. "
            "Screens that forbid pictures, like a bank or codes, stay black.",
    "phone": True, "app": True, "needs": [], "programs": [], "packages": [], "android": [36, 37], "root": False,
    "bar": ["AlertItem"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "apps" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

words = json.loads((L.SRC / "options" / "apps" / "i18n" / "en.json").read_text())
L.check("the option's words are present, plain and start with its name",
        words == {"apps.open": "Open here"}, words)
qml = (L.SRC / "options" / "apps" / "AlertItem.qml").read_text()
L.check("AlertItem.qml is a button that opens the alert in a window here",
        "Act {" in qml and 'strings.t("apps.open")' in qml
        and '["app", "open", button.item.id, button.item.seen || "-"]' in qml
        and "item.open === true && item.code !== true" in qml, qml[:200])

manifest = (L.SRC / "phone" / "app" / "AndroidManifest.xml").read_text()
door = manifest[manifest.index('<provider android:name=".Door"'):]
door = door[:door.index("/>") + 2]
L.check("the app's door component is off while the option is off, exported with DUMP only",
        'android:enabled="false"' in door and 'android:permission="android.permission.DUMP"' in door
        and 'android:authorities="io.github.harbor_initiative.pocketside.door"' in door, door)

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "apps"
cls = parts.load_file("option_apps_check", folder / "__init__.py", "Option", folder)
L.check("the option part is a Part with the app command", issubclass(cls, parts.Part) and cls.COMMANDS == ("app",),
        getattr(cls, "COMMANDS", None))

# 1. default off: no import, no ready name, no state key, no command
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no option package is imported", ok and "option_apps" not in mods, mods)
    L.check("off: apps is not ready, has no state key, and the setting says off",
            bool(s) and "apps" not in s["ready"] and "apps" not in s and s["on"]["apps"] is False,
            s and (s.get("ready"), sorted(s)))
    ok, text = box.command(["app", "open", "00000000:1"])
    L.check("off: app open is not taken", not ok and text == "That command wasn't understood.", text)
    ok, text = box.command(["app", "close"])
    L.check("off: app close is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no option note for apps is logged", "option apps:" not in box.log(), box.log()[-300:])
    listing = box.cli("option")
    L.check("the option list names apps with the documented sentence",
            "apps" in listing.stdout and EXPECTED["says"] in listing.stdout, listing.stdout)
    r = box.cli("option", "apps", "on")
    L.check("switching on: exit 0 and the service says it is restarting",
            r.returncode == 0 and "apps is on" in r.stdout and "restarting" in r.stdout, r.stdout)
    L.check("switching on writes the setting", json.loads(
        (box.config / "settings.json").read_text())["on"]["apps"] is True)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching on asks systemd to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
finally:
    box.close()

# 2. on without the phone's app: loaded, not ready, state key null, no files
box2 = L.Box(settings={"on": {"apps": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s2 = box2.wait_state(lambda s: s is not None and s.get("on", {}).get("apps") is True
                         and "apps" not in s.get("broken", []), 8)
    L.check("on: apps loads", bool(s2), s2 and s2.get("broken"))
    ok, mods = box2.command(["modules"])
    L.check("on: the option package is imported under option_apps", ok and "option_apps" in mods, mods)
    L.check("on without the app: apps is not ready and its state is null",
            bool(s2) and "apps" not in s2["ready"] and s2.get("apps") is None, s2 and (s2.get("ready"), s2.get("apps")))
    ok, text = box2.command(["app", "open", "00000000:1"])
    L.check("on without the app and a locked computer: app open says unlock the computer first",
            not ok and text == "Unlock the computer first.", text)
finally:
    box2.close()

# 3. app left out at setup: stays on, not ready, commands answer the documented sentence
box3 = L.Box(settings={"alerts": False, "on": {"apps": True}},
             stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box3.wait_state(lambda s: s is not None and s.get("on", {}).get("apps") is True
                    and "apps" not in s.get("broken", []), 8)
    box3.command(["locked", "no"])
    s3 = box3.wait_state(lambda s: s.get("ready") is not None, 5)
    left = "Alerts open here needs Pocketside's app on your phone. Put it in with: pocketside setup app"
    ok, text = box3.command(["app", "open", "00000000:1"])
    L.check("with the app left out, apps stays on but is not ready and answers the documented sentence",
            bool(s3) and "apps" not in s3["ready"] and not ok and text == left, (s3 and s3.get("ready"), ok, text))
finally:
    box3.close()
L.finish()
