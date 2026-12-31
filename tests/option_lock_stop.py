#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option stopped: switched off with the card up, and the service stopped with the card up and during a
try. The card goes and does not come back by itself, no PIN is sent again, the command goes with the option, and a
phone the option woke is put back to sleep when the card closes or the option stops."""
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

PIN = "4829"
SCREEN = r'''import asyncio
import os
import sys
from pathlib import Path
import parts


class Part(parts.Part):
    COMMANDS = ("screen", "sound", "modules")
    def __init__(self, svc):
        super().__init__(svc)
        self.want, self.why, self.phase, self.app, self.error = False, "click", "closed", None, None
        self.kick = asyncio.Event()

    def start(self):
        self.svc.spawn(self.run())

    async def stop(self):
        self.want, self.app = False, None
        self.kick.set()

    def names(self):
        return ["screen", "sound"]

    def state(self):
        return {"screen": {"state": self.phase, "error": self.error, "ratio": None, "corner": None}, "sound": True}

    def reask(self):
        if self.want:
            self.kick.set()

    def set_want(self, want, why):
        if want == self.want:
            return
        self.want, self.why = want, why
        if want:
            self.error, self.phase, self.app = None, "opening", None
        else:
            self.phase, self.app = "closed", None
            self.svc.parts.each("unwanted")
        self.svc.publish()
        self.kick.set()

    async def leave_app(self):
        if self.app is not None:
            self.svc.parts.each("stay_awake")
            self.app, self.want, self.phase = None, False, "closed"
            self.svc.publish()
            self.kick.set()

    async def run(self):
        while True:
            await self.kick.wait()
            self.kick.clear()
            while self.want:
                go = await self.svc.parts.gate(self.why)
                if not self.want:
                    break
                if go:
                    self.phase, self.error = "open", None
                    self.svc.parts.each("pictured")
                    self.svc.publish()
                    await self.kick.wait()
                    self.kick.clear()
                else:
                    if self.phase != "locked":
                        self.phase = "locked"
                        self.svc.publish()
                    await self.kick.wait()
                    self.kick.clear()

    def disconnected(self, side):
        if side == "bridge" and self.want:
            self.want, self.phase, self.app = False, "closed", None
            self.error = {"code": "screen_lost", "text": "Lost the connection to your phone's screen."}
            self.svc.parts.each("unwanted")
            self.svc.publish()

    def command(self, cmd, said):
        if cmd[0] == "modules":
            return True, " ".join(sorted(m for m in sys.modules if m.startswith("option_")))
        if cmd[0] == "screen" and len(cmd) == 2 and cmd[1] in ("open", "close", "toggle"):
            want = {"open": True, "close": False}.get(cmd[1], not self.want)
            self.set_want(want, "click")
            return True, ""
        return super().command(cmd, said)
'''


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.unlocks = []
        self.lock_pages = []
        self.sleeps = 0
        self.delay = 0.0

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["sdk"] = 36
            r["can"] = ["screen", "lock"]
            return r
        if do == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            return r
        if do == "lock-info":
            return {"re": m["id"], "ok": True, "locked": True, "awake": True, "kind": "pin",
                    "why": None, "wait": 0, "left": 4}
        if do == "lock-page":
            self.lock_pages.append(m)
            return {"re": m["id"], "ok": True, "page": True}
        if do == "unlock":
            self.unlocks.append(m.get("secret"))
            if self.delay:
                time.sleep(self.delay)
            return {"re": m["id"], "ok": True}
        if do == "sleep":
            self.sleeps += 1
            return {"re": m["id"], "ok": True}
        return super().answer(m)


def connect(box):
    p = Phone(box).dial()
    p.send({"type": "lock", "locked": True, "secure": True})
    p.send({"type": "lock-seen", "locked": True, "awake": True, "secure": True})
    if not box.wait_state(lambda s: s["phone"]["bridge"] and "lock" in s.get("ready", []), 8):
        raise AssertionError("lock not ready")
    time.sleep(0.1)
    return p


def card(box):
    return ((box.state() or {}).get("lock") or {}).get("card")


def restart(box, on=True):
    box.stop()
    conf = box.config / "settings.json"
    data = json.loads(conf.read_text())
    data.setdefault("on", {})["lock"] = on
    conf.write_text(json.dumps(data))
    box.start()
    box.cli("locked", "no")
    box.wait_state(lambda s: s.get("ready") is not None, 8)


box = L.Box(settings={"on": {"lock": True}})
sp = box.dir / "screen_lock_stop.py"
sp.write_text(SCREEN)
box.stand_ins = {"screen": str(sp)}
box.start()
box.cli("locked", "no")
try:
    # 1. service stopped with the card up: it does not come back by itself, no PIN is sent again
    p1 = connect(box)
    box.command(["screen", "open"])
    L.check("card up before the stop", bool(L.until(5, lambda: card(box) == "ask", 0.05)), card(box))
    restart(box, True)
    p2 = connect(box)
    time.sleep(0.5)
    L.check("after a service stop with the card up: no card comes back and nothing is sent",
            card(box) is None and not p2.unlocks and not p2.lock_pages
            and ((box.state() or {}).get("screen") or {}).get("state") == "closed",
            (card(box), p2.unlocks, p2.lock_pages, (box.state() or {}).get("screen")))

    # 2. switching the option off with the card up
    box.command(["screen", "open"])
    L.check("card up before switching off", bool(L.until(5, lambda: card(box) == "ask", 0.05)), card(box))
    r = box.cli("option", "lock", "off")
    L.check("switching lock off is accepted and asks for a restart",
            r.returncode == 0 and "lock is off" in r.stdout and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("the setting is written off", json.loads(
        (box.config / "settings.json").read_text())["on"]["lock"] is False)
    restart(box, False)
    ok, mods = box.command(["modules"])
    L.check("with lock off after the restart its package is not loaded and it has no state key",
            ok and "option_lock" not in mods and "lock" not in (box.state() or {}),
            (mods, sorted((box.state() or {}).keys())))
    r = box.cli("unlock", text=PIN + "\n")
    L.check("with lock off unlock is not understood and nothing is sent",
            r.returncode == 1 and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))

    # 3. service stopped during a try: no PIN sent again, no card back
    restart(box, True)
    p3 = connect(box)
    box.command(["screen", "open"])
    L.until(5, lambda: card(box) == "ask", 0.05)
    p3.delay = 1.0
    r = box.cli("unlock", text=PIN + "\n")
    L.check("a valid PIN starts a try", r.returncode == 0 and L.until(5, lambda: p3.unlocks == [PIN], 0.02),
            (r.returncode, p3.unlocks))
    box.stop()
    time.sleep(1.2)
    restart(box, True)
    p4 = connect(box)
    time.sleep(0.5)
    L.check("after stopping during a try: no PIN sent again, no card back and the window closed",
            not p4.unlocks and card(box) is None and ((box.state() or {}).get("screen") or {}).get("state") == "closed"
            and len(p4.lock_pages) == 0, (p4.unlocks, card(box), (box.state() or {}).get("screen")))
    # a late unlock answer cannot open the window of the restarted service
    L.check("the restarted service has no unlock of the old try", not p4.unlocks and card(box) is None,
            (p4.unlocks, card(box)))
finally:
    box.close()

# 4. Option.stop directly clears the card and puts a woken locked phone back to sleep
sys.path.insert(0, str(L.SRC / "service"))
import parts  # noqa: E402
folder = L.SRC / "options" / "lock"
parts.load_file("option_lock_stopcheck", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_lock_stopcheck"]


class FakeLink:
    def __init__(self):
        self.can = {"bridge": frozenset({"lock"})}
        self.bridge = object()
        self.sent = []

    async def request(self, do, **kw):
        self.sent.append(do)
        return {"ok": True}

    def connected(self):
        return True


class FakeScreen:
    want = True
    why = "click"
    phase = "locked"
    app = None
    calls = 0

    def reask(self):
        self.calls += 1


class FakeSvc:
    def __init__(self):
        self.link = FakeLink()
        self.screen = FakeScreen()
        self.tasks = []
        self.locked_state = False

    def part(self, name):
        return self.screen if name == "screen" else None

    def locked(self):
        return self.locked_state

    def spawn(self, coro):
        task = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(task)
        return task

    def publish(self):
        pass


async def stops():
    svc = FakeSvc()
    part = mod.Option(svc)
    part.known = (svc.link.bridge, {"locked": True, "awake": True})
    part.card = "ask"
    part.woke = svc.link.bridge
    await part.stop()
    await asyncio.gather(*svc.tasks, return_exceptions=True)
    return part.card, part.said, svc.link.sent


card_after, said_after, sent = asyncio.run(stops())
L.check("Option.stop clears the card and says nothing, and puts the woken locked phone to sleep",
        card_after is None and said_after is None and sent == ["sleep"], (card_after, said_after, sent))
L.finish()
