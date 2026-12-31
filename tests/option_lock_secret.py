#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The PIN leaves no trace: it is sent to the bridge once for the one try, never appears in the state, the event
log, a log line or any file under the test home, and there is no kept PIN: commands without one change nothing on the
phone, and a phone that locks again is not opened by itself."""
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
from pathlib import Path
import parts


class Part(parts.Part):
    COMMANDS = ("screen", "sound")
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
        if cmd[0] == "screen" and len(cmd) == 2 and cmd[1] in ("open", "close", "toggle"):
            want = {"open": True, "close": False}.get(cmd[1], not self.want)
            self.set_want(want, "click")
            return True, ""
        return super().command(cmd, said)
'''


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.locked = True
        self.unlocks = []
        self.lock_pages = []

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
            return {"re": m["id"], "ok": True, "locked": self.locked, "awake": True, "kind": "pin",
                    "why": None, "wait": 0, "left": 4}
        if do == "lock-page":
            self.lock_pages.append(m)
            return {"re": m["id"], "ok": True, "page": True}
        if do == "unlock":
            self.unlocks.append(m.get("secret"))
            return {"re": m["id"], "ok": True}
        if do == "sleep":
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def tell_lock(self, locked):
        self.locked = locked
        self.send({"type": "lock", "locked": locked, "secure": True})
        self.send({"type": "lock-seen", "locked": locked, "awake": True, "secure": True})
        time.sleep(0.1)


box = L.Box(settings={"on": {"lock": True}})
sp = box.dir / "screen_lock_secret.py"
sp.write_text(SCREEN)
box.stand_ins = {"screen": str(sp)}
box.start()
box.cli("locked", "no")
try:
    p = Phone(box).dial()
    if not box.wait_state(lambda s: s["phone"]["bridge"] and "lock" in s.get("ready", []), 8):
        raise AssertionError("lock not ready")
    p.tell_lock(True)
    box.command(["screen", "open"])
    L.until(5, lambda: ((box.state() or {}).get("lock") or {}).get("card") == "ask", 0.05)

    # commands without a PIN change nothing on the phone
    for cmd in (["unlock", "remember", "on"], ["unlock", "remember", "off"], ["unlock", "forget"]):
        ok, text = box.command(cmd)
        L.check(f"{' '.join(cmd)} is not a command any more", not ok
                and text == "That command wasn't understood.", (ok, text))
    for bad in ("", "12", "123456789012345678901234567890123", "123\u00014"):
        r = box.cli("unlock", text=bad + "\n")
        L.check(f"an invalid PIN {bad[:4]!r}... sends no unlock",
                r.returncode == 1 and not p.unlocks, (r.returncode, r.stdout, p.unlocks))
    r = box.cli("unlock", "wake")
    L.check("unlock wake sends no unlock without a typed PIN", r.returncode == 0 and not p.unlocks,
            (r.returncode, r.stdout, p.unlocks))

    # the typed PIN goes once, and leaves no trace
    r = box.cli("unlock", text=PIN + "\n")
    L.check("the typed PIN is sent once as the secret", r.returncode == 0 and p.unlocks == [PIN],
            (r.returncode, r.stdout, p.unlocks))
    L.until(5, lambda: ((box.state() or {}).get("screen") or {}).get("state") == "open", 0.05)

    state_text = json.dumps(box.state(), ensure_ascii=False)
    log_text = box.log()
    L.check("the PIN is in no state value", PIN not in state_text, state_text[:200])
    L.check("the PIN is in no event log line and no bridge log line", PIN not in log_text and PIN not in p.box.log(),
            (log_text[-200:], p.box.log()[-200:]))
    leaks = []
    for f in box.dir.rglob("*"):
        if f.is_file():
            try:
                if PIN.encode() in f.read_bytes():
                    leaks.append(str(f.relative_to(box.dir)))
            except OSError:
                pass
    L.check("the PIN is in no file under the test home", not leaks, leaks)
    L.check("the PIN is in no command line argument of the service",
            all(PIN not in a for a in box.proc.args), box.proc.args)

    # a phone that locks again is not opened by itself: no kept PIN
    box.command(["screen", "close"])
    L.until(3, lambda: ((box.state() or {}).get("lock") or {}).get("card") is None, 0.05)
    p.tell_lock(True)
    before = len(p.unlocks)
    box.command(["screen", "open"])
    L.until(5, lambda: ((box.state() or {}).get("lock") or {}).get("card") == "ask", 0.05)
    r = box.cli("unlock", "wake")
    time.sleep(1.0)
    L.check("after the phone locks again it stays locked; no command opens it without a new PIN",
            r.returncode == 0 and len(p.unlocks) == before
            and ((box.state() or {}).get("lock") or {}).get("card") == "ask",
            (r.returncode, len(p.unlocks) - before, (box.state() or {}).get("lock")))
finally:
    box.close()
L.finish()
