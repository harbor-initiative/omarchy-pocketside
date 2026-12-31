#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping add: switched off with the card up and a handle waiting, and the service stopped while a request is on
its way and while a handle waits. Nothing is sent again, no card or pop-up comes back by itself, the handle is gone
after a restart, and the option off has no state key, ready name or command. Break proofs: a request sent again, a
card back by itself, a handle alive after stop."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")
HANDLE = "0123456789abcdef"
TIMER = {"kind": "timer", "title": "Tea", "seconds": 600}


def popups(box):
    p = box.fake_dir / "notify.log"
    if not p.exists():
        return []
    out = []
    for x in p.read_text()[: p.read_text().rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.adds = []
        self.undos = []
        self.add_delay = 0.0
        self.add_silent = False
        self.reply = {"ok": True, "handle": HANDLE}

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["sdk"] = 36
            r["can"] = ["screen", "add"]
            r["zone"] = "Europe/Paris"
            r["name"] = "Example phone"
            return r
        if do == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            r["zone"] = "Europe/Paris"
            return r
        if do == "add":
            self.adds.append(m)
            if self.add_silent:
                time.sleep(1.5)
                return None
            if self.add_delay:
                time.sleep(self.add_delay)
            return dict({"re": m["id"]}, **self.reply)
        if do == "add-undo":
            self.undos.append(m)
            return {"re": m["id"], "ok": True}
        return super().answer(m)


def restart(box):
    box.stop()
    box.run_dir.joinpath("pocketside", "ctl.sock").unlink(missing_ok=True)
    box.run_dir.joinpath("pocketside", "state.json").unlink(missing_ok=True)
    (box.state_dir / "events.log").write_text("")
    box.start()
    box.cli("locked", "no")


def start_box(on=True):
    box = L.Box(settings={"on": {"add": on}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND}).start()
    box.cli("locked", "no")
    return box


def connect(box):
    box.wait_state(lambda s: s.get("ready") is not None, 8)
    p = Phone(box).dial()
    if not box.wait_state(lambda s: "add" in s.get("ready", []) and isinstance(s.get("add"), dict), 8):
        raise AssertionError("add not ready: " + json.dumps(box.state())[:300])
    return p


def wait_step(box, step, n=None):
    return box.wait_state(lambda s: s.get("add", {}).get("step") == step
                          and (n is None or s["add"].get("n") == n), 8)


# 1. service stopped while a request is on its way: no second send, no card or pop-up back, handle none
box = start_box()
p = None
try:
    p = connect(box)
    old_adds = len(p.adds)
    p.add_silent = True
    ok, text = box.command(["add"], json.dumps({"order": TIMER, "line": "Timer · Tea"}))
    L.check("a request is on its way before the stop",
            ok and text == "" and L.until(5, lambda: len(p.adds) == old_adds + 1), (ok, text, p.adds))
    before = len(popups(box))
    t0 = time.monotonic()
    box.stop()
    took = time.monotonic() - t0
    L.check("the service stops while the request is on its way within 5 s", took < 5, round(took, 2))
    restart(box)
    box.wait_state(lambda s: s.get("ready") is not None, 8)
    p2 = Phone(box).dial()
    s = box.wait_state(lambda s: "add" in s.get("ready", []) and (s.get("add") or {}).get("step") is None, 8)
    L.check("after the restart the state starts over: n 0, no step, no undo",
            bool(s) and s["add"]["n"] == 0 and s["add"]["step"] is None and s["add"]["undo"] is False,
            s and s.get("add"))
    time.sleep(0.5)
    L.check("break: a request sent again after the stop",
            len(p2.adds) == 0, p2.adds)
    L.check("break: a card or pop-up back by itself after the stop",
            len(popups(box)) == before, popups(box)[before:])
    p2.close()
finally:
    if p:
        p.close()
    box.close()

# 2. service stopped while a handle waits: the handle is gone after a restart, no Undo is sent by itself
box = start_box()
p = None
try:
    p = connect(box)
    ok, text = box.command(["add"], json.dumps({"order": TIMER, "line": "Timer · Tea"}))
    s = box.wait_state(lambda s: s.get("add", {}).get("undo") is True, 8)
    L.check("a handle waits before the stop", ok and bool(s), (ok, s and s.get("add")))
    before = len(popups(box))
    box.stop()
    restart(box)
    box.wait_state(lambda s: s.get("ready") is not None, 8)
    p2 = Phone(box).dial()
    s = box.wait_state(lambda s: "add" in s.get("ready", []) and (s.get("add") or {}).get("undo") is False, 8)
    L.check("break: a handle alive after the stop: after the restart Undo is off and n is 0",
            bool(s) and s["add"]["undo"] is False and s["add"]["n"] == 0, s and s.get("add"))
    L.check("the old handle was not undone by itself", p2.undos == [] and p.undos == [], (p.undos, p2.undos))
    time.sleep(0.4)
    L.check("no pop-up came back by itself", len(popups(box)) == before, popups(box)[before:])
    ok, text = box.command(["add", "undo"])
    L.check("add undo after the restart says gone and sends nothing",
            not ok and text == "That can't be undone any more." and p2.undos == [], (ok, text, p2.undos))
    p2.close()
finally:
    if p:
        p.close()
    box.close()

# 3. switched off while it runs with the card up and a request on its way: restarts, not loaded, nothing sent again
box = start_box()
p = None
try:
    p = connect(box)
    box.command(["add", "open"])
    box.wait_state(lambda s: s.get("add", {}).get("open") == 1, 5)
    old_adds = len(p.adds)
    p.add_delay = 1.0
    box.command(["add"], json.dumps({"order": TIMER, "line": "Timer · Tea"}))
    L.until(5, lambda: len(p.adds) == old_adds + 1)
    before = len(popups(box))
    r = box.cli("option", "add", "off")
    L.check("switching add off while it runs is accepted and asks for a restart",
            r.returncode == 0 and "add is off" in r.stdout and "restarting" in r.stdout,
            (r.returncode, r.stdout))
    L.check("the setting is written off",
            json.loads((box.config / "settings.json").read_text())["on"]["add"] is False)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("systemd is asked to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"),
            box.calls("systemctl"))
    L.check("the log says add went off and why it restarts",
            "option add is off" in box.log() and "restarting itself after a change of add" in box.log(),
            box.log()[-300:])
    restart(box)
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("after switching off and restarting: not loaded, not ready, no state key",
            bool(s) and "add" not in s["ready"] and "add" not in s and s["on"]["add"] is False,
            s and (s.get("ready"), sorted(s)))
    p2 = Phone(box).dial()
    L.check("with add off a phone connecting starts no add", p2.adds == [] and len(p.adds) == old_adds + 1,
            (p2.adds, p.adds))
    p2.close()
    r = box.cli("add", "open")
    L.check("with add off the command is not understood",
            r.returncode == 1 and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))
    time.sleep(0.4)
    L.check("break: a request sent again or a pop-up back after switching off",
            len(popups(box)) == before, popups(box)[before:])
finally:
    if p:
        p.close()
    box.close()
L.finish()
