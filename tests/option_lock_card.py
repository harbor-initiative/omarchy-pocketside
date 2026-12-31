#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock card on the computer side: every row of the lock table that the service decides. A phone blocked on a
locked, secure lock shows the card and wakes its PIN page; a swipe-only lock is no lock; pattern, call, SIM and no
tries left say "Unlock it on the phone"; PIN, wrong PIN, last try, waiting time, no answer and the state's refusals;
the card closing, the computer locking, the phone unlocking or locking under the window, sleep, alert and why."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SCREEN = r'''import asyncio
import json
import os
from pathlib import Path
import parts

FAKE = Path(os.environ.get("FAKE_DIR", "."))


class Part(parts.Part):
    COMMANDS = ("screen", "sound", "probe")
    def __init__(self, svc):
        super().__init__(svc)
        self.want = False
        self.why = "click"
        self.phase = "closed"
        self.app = None
        self.error = None
        self.kick = asyncio.Event()
        self.opens = 0
        self.reasks = 0
        self.unwanted = 0
        self.leaves = 0

    def start(self):
        self.svc.spawn(self.run())

    async def stop(self):
        self.want = False
        self.app = None
        self.kick.set()

    def names(self):
        return ["screen", "sound"]

    def state(self):
        return {"screen": {"state": self.phase, "error": self.error, "ratio": None, "corner": None}, "sound": True}

    def reask(self):
        self.reasks += 1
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
            self.unwanted += 1
            self.svc.parts.each("unwanted")
        self.svc.publish()
        self.kick.set()

    async def leave_app(self):
        self.leaves += 1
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
                    self.opens += 1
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
            self.unwanted += 1
            self.svc.parts.each("unwanted")
            self.svc.publish()

    def command(self, cmd, said):
        if cmd[0] == "screen" and len(cmd) == 2 and cmd[1] in ("open", "close", "toggle"):
            want = {"open": True, "close": False}.get(cmd[1], not self.want)
            if want:
                self.set_want(True, "alert" if self.why == "alert" else "click")
            else:
                self.set_want(False, "click")
            return True, ""
        if cmd[0] == "probe":
            what = cmd[1] if len(cmd) > 1 else ""
            if what == "open_alert":
                self.why = "alert"
                self.set_want(True, "alert")
                return True, ""
            if what == "stay_awake":
                self.svc.parts.each("stay_awake")
                return True, ""
            if what == "stats":
                return True, json.dumps({"opens": self.opens, "reasks": self.reasks, "unwanted": self.unwanted,
                                         "leaves": self.leaves, "phase": self.phase})
        return super().command(cmd, said)
'''


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.pstate = {"locked": True, "secure": True, "awake": True, "kind": "pin", "why": None, "wait": 0, "left": 4}
        self.can_list = ["screen", "lock"]
        self.unlocks = []
        self.lock_pages = []
        self.infos = 0
        self.sleeps = 0
        self.unlock_reply = {"ok": True}
        self.unlock_delay = 0.0
        self.unlock_silent = False
        self.lock_page_reply = {"ok": True, "page": True}
        self.info_reply = {}

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["sdk"] = 36
            r["can"] = list(self.can_list)
            return r
        if do == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            return r
        if do == "lock-info":
            self.infos += 1
            st = self.pstate
            r = {"re": m["id"], "ok": True, "locked": st["locked"], "awake": st["awake"], "kind": st["kind"],
                 "why": st["why"], "wait": st["wait"], "left": st["left"]}
            r.update(self.info_reply)
            return r
        if do == "lock-page":
            self.lock_pages.append(m)
            return dict({"re": m["id"]}, **self.lock_page_reply)
        if do == "unlock":
            self.unlocks.append(m.get("secret"))
            if self.unlock_delay:
                time.sleep(self.unlock_delay)
            if self.unlock_silent:
                return None
            return dict({"re": m["id"]}, **self.unlock_reply)
        if do == "sleep":
            self.sleeps += 1
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def tell_lock(self, locked=None, awake=None, secure=None):
        st = self.pstate
        vals = {"locked": st["locked"] if locked is None else locked,
                "awake": st["awake"] if awake is None else awake,
                "secure": st["secure"] if secure is None else secure}
        self.pstate.update({"locked": vals["locked"], "awake": vals["awake"], "secure": vals["secure"]})
        self.send({"type": "lock", "locked": vals["locked"], "secure": vals["secure"]})
        self.send({"type": "lock-seen", "locked": vals["locked"], "awake": vals["awake"], "secure": vals["secure"]})
        time.sleep(0.1)


def lock_state(box):
    return ((box.state() or {}).get("lock"))


def wait_lock(box, pred, limit=5):
    return L.until(limit, lambda: (st := lock_state(box)) is not None and pred(st) and st, 0.02)


def stats(box):
    ok, text = box.command(["probe", "stats"])
    return json.loads(text) if ok else {}


def screen_state(box):
    return ((box.state() or {}).get("screen") or {}).get("state")


def connect(box, **state):
    p = Phone(box).dial()
    p.pstate.update(state or {})
    if not box.wait_state(lambda s: s["phone"]["bridge"] and "lock" in s.get("ready", []), 8):
        raise AssertionError("the lock option did not become ready: " + json.dumps(box.state())[:400])
    p.tell_lock()
    L.until(5, lambda: lock_state(box) is not None, 0.02)
    return p


box = L.Box(settings={"on": {"lock": True}})
sp = box.dir / "screen_lock_card.py"
sp.write_text(SCREEN)
box.stand_ins = {"screen": str(sp)}
box.start()
box.cli("locked", "no")
try:
    s = box.wait_state(lambda s: "lock" in (s.get("ready") or []) or "lock" in s.get("broken", []) or True, 8)
    L.check("the service is up with lock on and no phone yet", bool(s) and s.get("on", {}).get("lock") is True,
            s and s.get("on"))
    p = connect(box)

    # 0. state schema and kind asked once for the link
    st = wait_lock(box, lambda st: st["card"] is None and st["kind"] == "pin" and p.infos >= 1)
    L.check("the lock state has exactly the documented keys", st is not None
            and set(st) == {"card", "kind", "why", "until", "left", "for", "n", "failed", "step", "alone", "said"}, st)
    L.check("lock-info was asked once for the link and kind is pin", p.infos == 1 and st["kind"] == "pin",
            (p.infos, st["kind"]))

    # 1. phone unlocked: the window, as without the option
    p.tell_lock(locked=False, awake=True, secure=True)
    box.command(["screen", "open"])
    L.check("phone unlocked: the window opens with no card", bool(L.until(5, lambda: screen_state(box) == "open", 0.02))
            and wait_lock(box, lambda st: st["card"] is None) is not None, (screen_state(box), lock_state(box)))
    box.command(["screen", "close"])
    L.until(3, lambda: screen_state(box) == "closed", 0.02)

    # 2. phone locked with a PIN: the card asks, wakes and asks for the PIN page
    p.tell_lock(locked=True, awake=True, secure=True)
    before_info = p.infos
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and screen_state(box) == "locked")
    L.check("phone locked and secure: the card asks", bool(st) and st["card"] == "ask"
            and screen_state(box) == "locked", (st, screen_state(box)))
    L.check("the card asks lock-info when it comes up", p.infos == before_info + 1, (before_info, p.infos))
    L.check("the phone wakes and asks for its PIN page", len(p.lock_pages) == 1 and p.sleeps == 0,
            (len(p.lock_pages), p.sleeps))
    L.check("the lock state holds no phone name and no PIN", "Example phone" not in json.dumps(st),
            json.dumps(st))

    # 3. PIN page does not come: "Unlock it on the phone"
    p.lock_page_reply = {"ok": False, "error": "phone_only"}
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "phone_only")
    L.check("when the PIN page does not come the card says unlock on the phone", bool(st), st)
    p.lock_page_reply = {"ok": True, "page": True}

    # 4. swipe page only counts as unlocked; nothing is dismissed
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    pages = len(p.lock_pages)
    p.tell_lock(locked=True, awake=True, secure=False)
    box.command(["screen", "open"])
    L.check("a swipe-only lock counts as unlocked: the window shows and waits, no card",
            bool(L.until(5, lambda: screen_state(box) == "open", 0.02)) and len(p.lock_pages) == pages
            and lock_state(box)["card"] is None, (screen_state(box), lock_state(box), len(p.lock_pages) - pages))
    L.check("a swipe-only lock sends no unlock and no lock-page", not p.unlocks and len(p.lock_pages) == pages,
            (p.unlocks, len(p.lock_pages) - pages))

    # 5. pattern, no tries left: unlock on the phone; click/Return wake does not retry those
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.tell_lock(locked=True, awake=True, secure=True)
    p.pstate.update({"kind": "pattern"})
    p.tell_lock()
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "phone_only")
    L.check("a pattern lock shows unlock on the phone", bool(st) and st["kind"] == "pattern", st)
    pages = len(p.lock_pages)
    ok, _ = box.command(["unlock", "wake"])
    L.check("a wake on a pattern lock sends no lock-page again", ok and len(p.lock_pages) == pages,
            (ok, len(p.lock_pages) - pages))
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.pstate.update({"kind": "pin", "left": 0})
    p.tell_lock()
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "phone_only")
    L.check("no tries left shows unlock on the phone", bool(st) and st["left"] == 0, st)

    # 6. why restart and days, and an alert click
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.pstate.update({"left": 4, "why": "restart"})
    p.tell_lock()
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["why"] == "restart")
    L.check("a phone restarted shows why restart", bool(st), st)
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.pstate.update({"why": "days"})
    p.tell_lock()
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["why"] == "days")
    L.check("a phone asking every three days shows why days", bool(st), st)
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.pstate.update({"why": None})
    p.tell_lock()
    box.command(["probe", "open_alert"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["for"] == "alert")
    L.check("a window opened by a click on an alert has for alert", bool(st), st)

    # 7. invalid PINs say "That isn't a PIN." into the state; no card says open your phone first
    r = box.cli("unlock", text="12\n")
    st = wait_lock(box, lambda st: isinstance(st["said"], dict) and st["said"]["text"] == "That isn't a PIN.")
    L.check("under 4 characters says That isn't a PIN in the state and on the command line",
            r.returncode == 1 and r.stdout.strip() == "That isn't a PIN." and bool(st) and not p.unlocks,
            (r.returncode, r.stdout, st, p.unlocks))
    r = box.cli("unlock", text="123456789012345678901234567890123\n")
    L.check("over 32 characters says That isn't a PIN", r.returncode == 1
            and r.stdout.strip() == "That isn't a PIN." and not p.unlocks, (r.returncode, r.stdout))
    r = box.cli("unlock", text="12\u000145\n")
    L.check("a non-printable character says That isn't a PIN", r.returncode == 1
            and r.stdout.strip() == "That isn't a PIN." and not p.unlocks, (r.returncode, r.stdout))

    # 8. PIN typed: opening, then the window; a second Return while Opening sends nothing again
    first_n = st["said"]["n"]
    p.unlock_reply = {"ok": True, "typed": False}
    p.unlock_delay = 1.0
    r = box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "opening")
    L.check("a valid PIN shows Opening... and sends one unlock", r.returncode == 0 and bool(st), (r.returncode, st))
    r2 = box.cli("unlock", text="1234\n")
    L.check("a second Return while Opening sends nothing again", len(p.unlocks) == 1,
            (len(p.unlocks), r2.returncode, r2.stdout))
    L.check("the PIN went to the phone as secret", p.unlocks == ["1234"], p.unlocks)
    L.check("the refusal in the state was cleared by the valid PIN", lock_state(box)["said"] is None,
            lock_state(box)["said"])
    L.check("the phone was open already (typed false): the card opens the window",
            bool(L.until(5, lambda: screen_state(box) == "open", 0.02)), screen_state(box))

    # 9. wrong PIN, last try, waiting time, other failure
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.unlock_delay = 0.0
    p.tell_lock()
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    p.unlock_reply = {"ok": False, "error": "wrong", "left": 3}
    r = box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "wrong")
    L.check("a wrong PIN shows wrong, with the tries left and the wrong count", bool(st) and st["left"] == 3
            and st["n"] == 1, st)
    L.check("a wrong PIN is a failed command on the command line", r.returncode == 0, (r.returncode, r.stdout))
    p.unlock_reply = {"ok": False, "error": "wrong", "left": 0}
    box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "phone_only")
    L.check("after the last try the card says unlock on the phone", bool(st) and st["left"] == 0
            and st["n"] == 2, st)
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.tell_lock()
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    p.unlock_reply = {"ok": False, "error": "wait", "seconds": 1}
    box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "wait")
    L.check("a wait shows Too many tries with its end time", bool(st) and st["until"] is not None
            and abs(st["until"] - (time.time() + 1)) < 3, st)
    st = wait_lock(box, lambda st: st["card"] == "ask", 4)
    L.check("after the waiting time the card asks again", bool(st), st)
    p.unlock_reply = {"ok": False, "error": "failed"}
    box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["failed"] is True)
    L.check("another failure asks again with failed true", bool(st), st)

    # 10. no answer to a try: asks again with failed, asks lock-info, never sends the PIN twice
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.tell_lock()
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    count = len(p.unlocks)
    infos = p.infos
    p.unlock_silent = True
    t0 = time.monotonic()
    box.cli("unlock", text="1234\n")
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["failed"] is True, 12)
    asked = L.until(5, lambda: p.infos >= infos + 1, 0.02)
    L.check("no answer to a try asks again with failed true and asks how the phone stands",
            bool(st) and bool(asked) and len(p.unlocks) == count + 1 and p.infos >= infos + 1
            and time.monotonic() - t0 >= 9.5, (st, len(p.unlocks) - count, p.infos - infos, time.monotonic() - t0))
    time.sleep(0.5)
    L.check("no answer never sends the PIN a second time", len(p.unlocks) == count + 1,
            len(p.unlocks) - count)
    p.unlock_silent = False

    # 11. a click on phone_only when kind is pin and tries left asks for the PIN page again
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.pstate.update({"left": 3})
    p.tell_lock()
    p.lock_page_reply = {"ok": False, "error": "phone_only"}
    box.command(["screen", "open"])
    st = wait_lock(box, lambda st: st["card"] == "phone_only")
    pages = len(p.lock_pages)
    p.lock_page_reply = {"ok": True, "page": True}
    box.command(["unlock", "wake"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and len(p.lock_pages) == pages + 1)
    L.check("with phone_only and tries left, wake asks for the PIN page again", bool(st),
            (st, len(p.lock_pages) - pages))

    # 12. phone unlocked by hand while the card shows: the window comes by itself
    box.command(["screen", "close"])
    L.until(3, lambda: lock_state(box)["card"] is None, 0.02)
    p.tell_lock(locked=True, awake=True, secure=True)
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    p.tell_lock(locked=False, awake=True, secure=True)
    L.check("a phone unlocked by hand: the window comes by itself and the card goes",
            bool(L.until(6, lambda: screen_state(box) == "open" and lock_state(box)["card"] is None, 0.05)),
            (screen_state(box), lock_state(box)))

    # 13. phone locks while the window shows: card over it (alone), picture ends 0.6 s later
    p.tell_lock(locked=True, awake=True, secure=True)
    st = wait_lock(box, lambda st: st["card"] == "ask" and st["alone"] is True)
    L.check("phone locks under the window: the card comes over it with alone true", bool(st), st)
    L.check("the picture ends after the card slides in", bool(L.until(4, lambda: screen_state(box) == "locked", 0.05)),
            screen_state(box))
    L.check("the card is still there after the picture ends", lock_state(box)["card"] == "ask", lock_state(box))

    # 14. phone sleeps under the card: asleep, click to go on
    p.tell_lock(locked=True, awake=False, secure=True)
    st = wait_lock(box, lambda st: st["card"] == "asleep")
    L.check("phone asleep: the card says it went to sleep", bool(st), st)
    pages = len(p.lock_pages)
    box.command(["unlock", "wake"])
    st = wait_lock(box, lambda st: st["card"] == "ask" and len(p.lock_pages) == pages + 1)
    L.check("a click on asleep wakes the phone and asks for the PIN page again", bool(st), (st, len(p.lock_pages) - pages))

    # 15. closing the card: screen close, unwanted, and a woken locked phone goes back to sleep
    before_sleep = p.sleeps
    box.command(["screen", "close"])
    st = wait_lock(box, lambda st: st["card"] is None)
    slept = L.until(3, lambda: p.sleeps == before_sleep + 1, 0.02)
    L.check("closing the card clears it and puts a woken locked phone back to sleep",
            bool(st) and bool(slept), (st, p.sleeps - before_sleep))

    # 16. stay_awake forgets that we woke the phone
    p.pstate.update({"awake": False})
    p.tell_lock()
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    box.command(["probe", "stay_awake"])
    before_sleep = p.sleeps
    box.command(["screen", "close"])
    wait_lock(box, lambda st: st["card"] is None)
    L.check("stay_awake forgets the wake: closing the card sends no sleep", p.sleeps == before_sleep,
            p.sleeps - before_sleep)

    # 17. computer locks: said null, unlock and unlock wake refuse with the locked sentence
    p.pstate.update({"awake": True})
    p.tell_lock()
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    box.cli("unlock", text="12\n")               # a refusal into the state first
    wait_lock(box, lambda st: st["said"] is not None)
    box.cli("locked", "yes")
    st = wait_lock(box, lambda st: st["said"] is None)
    L.check("computer locked: the refusal text is cleared from the state", bool(st) and st["said"] is None, st)
    count = len(p.unlocks)
    r = box.cli("unlock", text="1234\n")
    L.check("unlock while this computer is locked refuses with its sentence",
            r.returncode == 1 and r.stdout.strip() == "Unlock this computer first." and len(p.unlocks) == count,
            (r.returncode, r.stdout, len(p.unlocks) - count))
    r = box.cli("unlock", "wake")
    L.check("unlock wake while locked refuses with its sentence",
            r.returncode == 1 and r.stdout.strip() == "Unlock this computer first.", (r.returncode, r.stdout))
    st = lock_state(box)
    L.check("a refusal while this computer is locked leaves said null in the state",
            st["said"] is None, st)
    box.cli("locked", "no")

    # 18. unlock with no card asking says Open your phone first
    box.command(["screen", "close"])
    wait_lock(box, lambda st: st["card"] is None)
    r = box.cli("unlock", text="1234\n")
    L.check("unlock with no card asking says Open your phone first",
            r.returncode == 1 and r.stdout.strip() == "Open your phone first." and len(p.unlocks) == count,
            (r.returncode, r.stdout))

    # 19. phone gone: card closes, window closes
    box.command(["screen", "open"])
    wait_lock(box, lambda st: st["card"] == "ask")
    p.close()
    gone = L.until(8, lambda: lock_state(box) is None and screen_state(box) == "closed", 0.05)
    L.check("phone gone: the card closes and the window closes", bool(gone),
            (lock_state(box), screen_state(box)))
finally:
    box.close()
L.finish()
