#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera option switched off costs nothing: option.json is as documented, its words start with camera., its
package is not imported, it is not ready, has no state key, no memory or data folder, no child, and its command is not
taken. Switched on without the phone it is loaded, not ready and the state key is null; with the bridge and app able
it is ready with the documented state shape, no phone name, and locked turns on false."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "camera", "title": "Use the phone as a camera",
    "says": "The phone's camera streams to this computer while you switch it on. The phone and this computer show a notice. It goes on when the phone is carried away, until you stop it.",
    "phone": True, "app": True, "needs": [], "programs": ["gcc", "pkg-config", "bwrap"],
    "packages": ["gcc", "pkgconf", "pipewire", "ffmpeg", "libva", "bubblewrap"],
    "android": [34, 37], "root": False, "bar": ["Tile", "Row", "Page", "Window"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "camera" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

words = json.loads((L.SRC / "options" / "camera" / "i18n" / "en.json").read_text())
L.check("the option's words are present, plain and start with its name",
        bool(words) and all(k.startswith("camera.") for k in words)
        and "this computer's" in words.get("camera.first.mic", "")
        and "this computer's" in words.get("camera.first.own", "")
        and "Your computer is using the camera" not in json.dumps(words), words)

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "camera"
cls = parts.load_file("option_camera_check", folder / "__init__.py", "Option", folder)
L.check("the option part is a Part that takes the camera command",
        issubclass(cls, parts.Part) and cls.COMMANDS == ("camera",), getattr(cls, "COMMANDS", None))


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
    def answer(self, m):
        if m.get("do") == "hello":
            r = super().answer(m)
            r["sdk"] = 34
            r["can"] = ["screen", "camera"]
            return r
        if m.get("do") == "ping":
            r = super().answer(m)
            r["sdk"] = 34
            r["net"] = "wifi"
            return r
        return super().answer(m)


box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: the camera package is not imported", ok and "option_camera" not in mods, mods)
    L.check("off: camera is not ready, has no state key and the setting says off",
            bool(s) and "camera" not in s["ready"] and "camera" not in s and s["on"]["camera"] is False,
            s and (s.get("ready"), sorted(s), s.get("on", {}).get("camera")))
    ok, text = box.command(["camera", "on"])
    L.check("off: camera on is not taken", not ok and text == "That command wasn't understood.", text)
    r = box.cli("camera")
    L.check("off: camera alone prints the one state sentence and exits 1",
            r.returncode == 1 and r.stdout.strip() == "The phone's camera can't be used now.", (r.returncode, r.stdout))
    L.check("off: no memory, program folder or child is made",
            not (box.state_dir / "camera.json").exists()
            and not (box.dir / "data" / "pocketside" / "camera").exists()
            and children(box.proc.pid) == [], (box.dir / "data", children(box.proc.pid)))
    L.check("off: no option log line for camera is written", "option camera:" not in box.log(), box.log()[-200:])
finally:
    box.close()

box = L.Box(settings={"on": {"camera": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("on", {}).get("camera") is True
                       and "camera" not in s.get("broken", []), 8)
    L.check("on: the option package is imported under option_camera", bool(s))
    ok, mods = box.command(["modules"])
    L.check("on: the option package is loaded", ok and "option_camera" in mods, mods)
    L.check("on without the phone: camera is not ready and its state key is null",
            bool(s) and "camera" not in s["ready"] and s.get("camera") is None,
            s and (s.get("ready"), s.get("camera")))
    L.check("on without the phone: no memory, program folder or child is made",
            not (box.state_dir / "camera.json").exists()
            and not (box.dir / "data" / "pocketside" / "camera").exists()
            and children(box.proc.pid) == [], (box.dir / "data", children(box.proc.pid)))
    box.cli("locked", "no")
    ok, text = box.command(["camera", "on"])
    L.check("on without the phone: camera on answers the reach sentence",
            not ok and text == "Can't reach your phone.", text)
finally:
    box.close()

box = L.Box(settings={"on": {"camera": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    p = Phone(box).dial()
    a = L.Peer(box, who="app").dial()
    a.send({"type": "hello", "can": ["camera"], "battery": 80, "charging": False})
    s = box.wait_state(lambda s: "camera" in s.get("ready", []) and isinstance(s.get("camera"), dict), 8)
    L.check("on with the bridge and app able: camera is ready", bool(s), s and s.get("ready"))
    st = s and s.get("camera")
    L.check("on with the phone: the camera state has the documented keys",
            isinstance(st, dict) and set(st) == {"on", "live", "used", "facing", "ask", "why", "since", "denied",
                                                 "told"}, st)
    L.check("on with the phone: no phone name or text is in the camera state", "Example" not in json.dumps(st), st)
    L.check("on with the phone but not started: no program folder is built",
            not (box.dir / "data" / "pocketside" / "camera").exists(), box.dir)
    box.cli("locked", "yes")
    s = box.wait_state(lambda s: s.get("locked") is True and isinstance(s.get("camera"), dict), 8)
    L.check("locked computer: the camera state has on false",
            bool(s) and s["camera"].get("on") is False, s and s.get("camera"))
    box.cli("locked", "no")
    p.close()
    a.close()
    s = box.wait_state(lambda s: "camera" not in s.get("ready", []) and s.get("camera") is None, 8)
    L.check("when the phone goes: not ready and the state key is null",
            bool(s) and s.get("camera") is None, s and (s.get("ready"), s.get("camera")))
finally:
    box.close()
L.finish()
