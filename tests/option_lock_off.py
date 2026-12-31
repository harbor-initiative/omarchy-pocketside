#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option switched off costs nothing: option.json is as documented, its package is not imported, it has no
state key, no command, no file and no child. Switched on without a bridge that has `lock` it is loaded, not ready and
its state key is null; with that bridge it is ready and its state key has the documented shape."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "lock", "title": "Unlock from here",
    "says": "Type your phone's PIN on this computer to unlock it. The PIN goes to your phone for that one try and is not kept.",
    "phone": True, "app": False, "needs": [], "programs": [], "packages": [], "android": [36, 37],
    "root": False, "bar": ["Window"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "lock" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)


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
            r["sdk"] = 36
            r["can"] = ["screen", "lock"]
            return r
        if m.get("do") == "lock-info":
            return {"re": m["id"], "ok": True, "locked": False, "awake": True, "kind": "pin", "why": None,
                    "wait": 0, "left": 4}
        if m.get("do") == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            return r
        return super().answer(m)


# 1. off: no import, no ready name, no state key, no command, no file, no child
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: the lock package is not imported", not (ok and "option_lock" in mods), mods)
    L.check("off: lock is not ready, has no state key and the setting says off",
            bool(s) and "lock" not in s["ready"] and "lock" not in s and s["on"]["lock"] is False,
            s and (s.get("ready"), sorted(s), s.get("on", {}).get("lock")))
    ok, text = box.command(["unlock"], "1234")
    L.check("off: unlock is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no file of the option is made",
            not (box.pocketside_run / "tries").exists()
            and not (box.state_dir / "lock.json").exists())
    L.check("off: the service has no child process", children(box.proc.pid) == [], children(box.proc.pid))
    L.check("off: no option log line for lock is written", "option lock:" not in box.log(), box.log()[-200:])
finally:
    box.close()

# 2. on without a bridge: loaded, not ready, state key null
box = L.Box(settings={"on": {"lock": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("on", {}).get("lock") is True and "lock" not in s.get("broken", []), 8)
    L.check("on: the option package is imported under option_lock", bool(s))
    ok, mods = box.command(["modules"])
    L.check("on: the option package is loaded", ok and "option_lock" in mods, mods)
    L.check("on without a bridge: lock is not ready and its state key is null",
            bool(s) and "lock" not in s["ready"] and s.get("lock") is None, (s and s.get("ready"), s and s.get("lock")))
    L.check("on without a bridge: no lock log line and no tries file",
            "option lock:" not in box.log() and not (box.pocketside_run / "tries").exists())
finally:
    box.close()

# 3. on with a bridge that can lock: ready, state shape
box = L.Box(settings={"on": {"lock": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    p = Phone(box).dial()
    s = box.wait_state(lambda s: "lock" in s.get("ready", []) and isinstance(s.get("lock"), dict), 8)
    L.check("on with a bridge that can lock: lock is ready", bool(s), s and s.get("ready"))
    st = s and s.get("lock")
    L.check("on with a bridge: the lock state has the documented keys", isinstance(st, dict) and set(st) == {
        "card", "kind", "why", "until", "left", "for", "n", "failed", "step", "alone", "said"}, st)
    L.check("no text of the phone is in the lock state", "Example phone" not in json.dumps(st), st)
    p.close()
    s = box.wait_state(lambda s: "lock" not in s.get("ready", []) and s.get("lock") is None, 8)
    L.check("when the phone goes: not ready and the state key is null",
            bool(s) and s.get("lock") is None, s and (s.get("ready"), s.get("lock")))
finally:
    box.close()
L.finish()
