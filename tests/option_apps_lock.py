#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""apps together with lock: a click on an alert while the phone is locked and lock is on asks for the lock card
first; no app window starts until the phone is unlocked, then the same click's app window comes up."""
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
from _alerts_key import with_key  # noqa: E402


class Phone(W.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.app_starts = 0
        self.opens = []

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r.update(sdk=36, width=1080, height=2340, can=["screen", "apps", "lock"])
            return r
        if do == "ping":
            r = super().answer(m)
            r.update(sdk=36)
            return r
        if do == "lock-info":
            return {"re": m["id"], "ok": True, "locked": True, "awake": True, "kind": "pin",
                    "why": None, "wait": 0, "left": 4}
        if do == "lock-page":
            return {"re": m["id"], "ok": True, "page": True}
        if do == "app-start":
            args, tickets = m.get("args"), m.get("tickets")
            scid = next((a[5:] for a in args if isinstance(a, str) and a.startswith("scid=")), None)
            if not isinstance(tickets, list) or len(tickets) != 2 or not scid:
                return {"re": m["id"], "ok": False, "error": "bad_argument"}
            self.app_starts += 1
            threading.Thread(target=self.serve, args=(m["id"], args, tickets, scid), daemon=True).start()
            rid = m["id"]

            def ready():
                time.sleep(0.08)
                self.send({"type": "app-ready", "of": rid})
            threading.Thread(target=ready, daemon=True).start()
            return {"re": rid, "ok": True}
        if do == "app-open":
            self.opens.append(m)
            rid = m["id"]

            def opened():
                time.sleep(0.05)
                self.send({"type": "opened", "of": rid, "result": "ok", "moved": False})
            threading.Thread(target=opened, daemon=True).start()
            return {"re": rid, "ok": True}
        return super().answer(m)

    def tell_lock(self, locked):
        self.send({"type": "lock", "locked": locked, "secure": True})
        self.send({"type": "lock-seen", "locked": locked, "awake": True, "secure": True})


class App(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, who="app", **kw)

    def dial_app(self):
        self.dial()
        self.send({"type": "hello", "can": ["apps"], "battery": 80, "charging": False})
        L.until(5, lambda: any(m.get("do") == "hello" for m in self.seen))
        return self


box = L.Box(settings={"on": {"apps": True, "lock": True}},
            stand_ins={"screen": str(L.FAKE / "screen_probe.py")}, env={"FAKE_SCREEN": "1"}, network="wifi")
W.hypr_folder(box)
box.start()
box.cli("locked", "no")
phone = app = None
try:
    s = box.wait_state(lambda s: s is not None and s.get("on", {}).get("apps") is True
                       and s.get("on", {}).get("lock") is True
                       and not ({"apps", "lock"} & set(s.get("broken", []))), 8)
    L.check("apps and lock both load", bool(s), s and s.get("broken"))
    phone = Phone(box, width=1080, height=2340, corner=108).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True, 0.05)
    phone.tell_lock(True)
    app = App(box).dial_app()
    s = box.wait_state(lambda s: {"apps", "lock"} <= set(s.get("ready") or []), 8)
    L.check("apps and lock are both ready", bool(s), s and s.get("ready"))
    app.send(with_key({"type": "alert", "n": 1, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
                       "text": "Lunch", "when": 1_800_000_001, "ver": 1, "chat": "c1", "reply": False,
                       "clear": True, "open": True}))
    app.send({"type": "synced", "ids": [1]})
    box.wait_state(lambda s: any(a.get("id") == "test-boot:1" for a in s.get("alerts", [])), 8)

    ok, text = box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("the click is accepted while the phone is locked", ok and text == "", (ok, text))
    st = box.wait_state(lambda s: ((s.get("lock") or {}).get("card") == "ask"
                                   and (s.get("apps") or {}).get("state") == "card"), 8)
    L.check("the lock card comes up and no app window starts before the phone is open",
            bool(st) and phone.app_starts == 0 and W.scrcpy_runs(box) == 0,
            (box.state() and (box.state().get("lock"), box.state().get("apps")), phone.app_starts,
             W.scrcpy_runs(box)))
    L.check("the card is marked for an alert", bool(st) and (box.state().get("lock") or {}).get("for") == "alert",
            box.state() and box.state().get("lock"))

    phone.tell_lock(False)
    done = box.wait_state(lambda s: (s.get("apps") or {}).get("state") == "open"
                          and (s.get("lock") or {}).get("card") is None, 10)
    L.check("after unlocking the phone the same click's app window comes up and the card goes",
            bool(done) and phone.app_starts == 1 and len(phone.opens) == 1
            and phone.opens[0].get("open", {}).get("alert") == "test-boot:1",
            (box.state() and (box.state().get("lock"), box.state().get("apps")), phone.app_starts, phone.opens))
finally:
    if app:
        app.close()
    if phone:
        phone.close()
    box.close()
L.finish()
