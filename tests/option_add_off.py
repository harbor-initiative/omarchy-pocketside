#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: option.json is as documented, its words are present and plain, the Row and Window exist,
its package is not imported, it has no state key, no command, no timer, no child and no file. Switched on without
a bridge that has add it is loaded, not ready, its state key is null, and its commands say the not-ready sentence.
An older phone part says the core phone_old sentence; Android below 36 is refused when switched on."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "add", "title": "Quick add",
    "says": "Add a reminder, timer, alarm, event or note to your phone by typing one line here. It is made only in "
            "your phone's own apps, and only where those apps answer.",
    "phone": True, "app": False, "needs": [], "programs": [], "packages": [],
    "android": [36, 37], "root": False, "bar": ["Row", "Window"], "tested": "",
    "keys": [{"keys": "SUPER + CTRL + Q", "description": "Quick add", "command": "pocketside add open"}],
}
spec = json.loads((L.SRC / "options" / "add" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

words = json.loads((L.SRC / "options" / "add" / "i18n" / "en.json").read_text())
L.check("the option's words start with add. and do., are plain, and hold no @PHONE@",
        bool(words) and all(k.startswith("add.") or k.startswith("do.") for k in words)
        and all(isinstance(v, str) and "@PHONE@" not in v for v in words.values())
        and words.get("add.name") == "Add to your phone"
        and words.get("add.long") == "Too long: 4,000 letters at most."
        and words.get("do.locked") == "Unlock your phone to search its photos.", (len(words), words.get("add.name")))
for place in ("Row.qml", "AddCard.qml", "Window.qml"):
    L.check(f"{place} is the option's part", (L.SRC / "options" / "add" / place).is_file(), place)


def children(pid):
    out = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            stat = Path("/proc", name, "stat").read_text()
            ppid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        if ppid == pid:
            out.append(int(name))
    return out


class Phone(L.Peer):
    def __init__(self, box, can, **kw):
        super().__init__(box, **kw)
        self.can = list(can)

    def answer(self, m):
        if m.get("do") == "hello":
            r = super().answer(m)
            r["sdk"] = 36
            r["can"] = list(self.can)
            return r
        if m.get("do") == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            return r
        return super().answer(m)


# 1. off: no import, no ready name, no state key, no command, no file, no child, no timer
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: the add package is not imported", not (ok and "option_add" in mods), mods)
    L.check("off: add is not ready, has no state key and the setting says off",
            bool(s) and "add" not in s["ready"] and "add" not in s and s["on"]["add"] is False,
            s and (s.get("ready"), sorted(s), s.get("on", {}).get("add")))
    for cmd in (["add", "open"], ["add", "undo"], ["add", "closed"]):
        ok, text = box.command(cmd)
        L.check(f"off: command {cmd[1]} is not taken", not ok and text == "That command wasn't understood.", text)
    r = box.cli("add", text='{"order":{},"line":"x"}')
    L.check("off: add on standard input is not taken", r.returncode == 1
            and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))
    L.check("off: no file or memory of the option is made",
            not (box.state_dir / "add.json").exists()
            and not (box.run_dir / "pocketside" / "add").exists())
    L.check("off: the service has no child process", children(box.proc.pid) == [], children(box.proc.pid))
    L.check("off: no option log line for add is written", "option add:" not in box.log(), box.log()[-200:])
finally:
    box.close()

# 2. on without a bridge: loaded, not ready, state key null, commands say not ready
box = L.Box(settings={"on": {"add": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("on", {}).get("add") is True and "add" not in s.get("broken", []), 8)
    L.check("on: the option package is imported under option_add", bool(s))
    ok, mods = box.command(["modules"])
    L.check("on: the option package is loaded", ok and "option_add" in mods, mods)
    L.check("on without a bridge: add is not ready and its state key is null",
            bool(s) and "add" not in s["ready"] and s.get("add") is None,
            (s and s.get("ready"), s and s.get("add")))
    ok, text = box.command(["add", "open"])
    L.check("on without a bridge: add open says the phone isn't connected and opens no card",
            not ok and text == "Your phone isn't connected." and s.get("add") is None, (ok, text, s.get("add")))
    ok, text = box.command(["add"], '{"order":{"kind":"note","title":"x","text":"y"},"line":"note y"}')
    L.check("on without a bridge: add order says the phone isn't connected",
            not ok and text == "Your phone isn't connected.", (ok, text))
finally:
    box.close()

# 3. older phone part: no add in can; not ready, state null, core phone_old sentence
box = L.Box(settings={"on": {"add": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    p = Phone(box, ["screen"]).dial()
    s = box.wait_state(lambda s: s.get("phone", {}).get("bridge") is True, 8)
    L.check("older phone part: add is not ready and its state key is null",
            bool(s) and "add" not in s["ready"] and s.get("add") is None,
            s and (s.get("ready"), s.get("add")))
    ok, text = box.command(["add", "open"])
    L.check("older phone part: add open says the core phone_old sentence and opens no card",
            not ok and text == "Your phone's copy of Pocketside needs an update. Run pocketside update.", (ok, text))
    ok, text = box.command(["add"], '{"order":{"kind":"note","title":"x","text":"y"},"line":"note y"}')
    L.check("older phone part: add order says the phone_old sentence",
            not ok and text == "Your phone's copy of Pocketside needs an update. Run pocketside update.", (ok, text))
    p.close()
finally:
    box.close()

# 4. on a phone below Android 36: switching add on is refused
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])

    # a greeting with sdk 35 makes add impossible in the state
    p = L.Peer(box)
    orig = p.answer

    def said(m):
        r = orig(m)
        if r and m.get("do") == "hello":
            r["sdk"] = 35
        return r
    p.answer = said
    p.dial()
    s = box.wait_state(lambda s: "add" in s.get("impossible", []), 8)
    L.check("Android below 36: add is listed as impossible on this phone",
            bool(s) and "add" in s.get("impossible", []), s and s.get("impossible"))
    ok, text = box.command(["option", "add", "on"])
    L.check("Android below 36: switching add on is refused with its sentence",
            not ok and text == "add isn't possible on this phone.", (ok, text))
    p.close()
finally:
    box.close()
L.finish()
