#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A click on an alert opens the app in a window here: app-start, app-open, opened; one window at a time; a second
click switches the same window to the newer alert; close paths: app close, computer lock, screen open (the phone's
window takes its place), and a service restart leaves no wish and opens nothing again."""
import json
import ssl
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
from _alerts_key import with_key  # noqa: E402


class AppPhone(W.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.app_starts = 0
        self.opens = []
        self.open_result = "ok"
        self.open_moved = False

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r.update(sdk=36, width=1080, height=2340, can=["screen", "apps"])
            return r
        if do == "ping":
            r = super().answer(m)
            r.update(sdk=36)
            return r
        if do == "app-start":
            return self.app_start(m)
        if do == "app-open":
            self.opens.append(m)
            rid = m["id"]
            result, moved = self.open_result, self.open_moved

            def later():
                time.sleep(0.05)
                try:
                    self.send({"type": "opened", "of": rid, "result": result, "moved": moved})
                except (OSError, ssl.SSLError):
                    pass
            threading.Thread(target=later, daemon=True).start()
            return {"re": rid, "ok": True}
        return super().answer(m)

    def app_start(self, m):
        args, tickets = m.get("args"), m.get("tickets")
        if not isinstance(tickets, list) or len(tickets) != 2:
            return {"re": m["id"], "ok": False, "error": "bad_argument"}
        scid = next((a[5:] for a in args if isinstance(a, str) and a.startswith("scid=")), None)
        if not scid:
            return {"re": m["id"], "ok": False, "error": "bad_argument"}
        self.app_starts += 1
        threading.Thread(target=self.serve, args=(m["id"], args, tickets, scid), daemon=True).start()
        rid = m["id"]

        def ready():
            time.sleep(0.08)
            try:
                self.send({"type": "app-ready", "of": rid})
            except (OSError, ssl.SSLError):
                pass
        threading.Thread(target=ready, daemon=True).start()
        return {"re": rid, "ok": True}


class App(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, who="app", **kw)

    def dial_app(self):
        self.dial()
        self.send({"type": "hello", "can": ["apps"], "battery": 80, "charging": False})
        L.until(5, lambda: any(m.get("do") == "hello" for m in self.seen))
        return self

    def alert(self, n, **more):
        m = {"type": "alert", "n": n, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
             "text": "Lunch at noon?", "when": 1_800_000_000 + n, "ver": 1, "chat": "c1", "reply": False,
             "clear": True, "open": True, **more}
        self.send(with_key(m))


def apps_state(box):
    return (box.state() or {}).get("apps")


box = L.Box(settings={"on": {"apps": True}}, stand_ins={"screen": str(L.FAKE / "screen_probe.py")},
            env={"FAKE_SCREEN": "1"}, network="wifi")
W.hypr_folder(box)
box.start()
box.cli("locked", "no")
phone = app = None
try:
    s = box.wait_state(lambda s: s is not None and s.get("on", {}).get("apps") is True
                       and "apps" not in s.get("broken", []), 8)
    L.check("the service is up with apps on", bool(s) and "apps" not in s.get("broken", []),
            s and s.get("broken"))
    phone = AppPhone(box, width=1080, height=2340, corner=108).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True, 0.05)
    phone.send({"type": "lock", "locked": False, "secure": True})
    app = App(box).dial_app()
    s = box.wait_state(lambda s: "apps" in (s.get("ready") or []), 8)
    L.check("apps is ready once the bridge and the app both can do it", bool(s), s and s.get("ready"))
    app.alert(1)
    app.send({"type": "synced", "ids": [1]})
    s = box.wait_state(lambda s: any(a.get("id") == "test-boot:1" and a.get("open") is True
                                     for a in s.get("alerts", [])), 8)
    L.check("the alert is listed and openable", bool(s), box.state() and box.state().get("alerts"))

    # click -> app-start -> app-open -> opened
    ok, text = box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("a click on the alert is accepted", ok and text == "", (ok, text))
    L.check("the app window starts with its own title, class and display, without sound",
            bool(L.until(10, lambda: phone.app_starts >= 1, 0.05)))
    win = W.window(box) or {}
    args, env = win.get("args", []), win.get("env", {})
    L.check("the app window is titled '<name> app', class pocketside-app and has no sound",
            "--window-title=Example phone app" in args and env.get("SDL_APP_ID") == "pocketside-app"
            and "--no-audio" in args, (args, env))
    L.check("the app window has its own display at the phone's shape",
            "--new-display=620x1344/270" in args and "--no-vd-system-decorations" in args, args)
    L.check("the state's screen.state says closed while the app window is up, and apps opens",
            bool(box.wait_state(lambda s: s.get("apps", {}).get("state") == "open"
                                and s.get("screen", {}).get("state") == "closed", 8)),
            box.state() and (box.state().get("apps"), box.state().get("screen")))
    L.check("app-open carried alert, seen and package and no lock field",
            len(phone.opens) == 1 and phone.opens[0].get("open") == {
                "alert": "test-boot:1", "seen": "1.c1", "package": "com.example.chat"}
            and "locked" not in phone.opens[0], phone.opens[:1])
    L.check("the state's apps key has only state, id and n",
            set(apps_state(box) or {}) == {"state", "id", "n"}
            and apps_state(box).get("id") == "test-boot:1" and isinstance(apps_state(box).get("n"), int),
            apps_state(box))

    # a second click while the window is up switches the same window
    ok, text = box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("a second click is accepted", ok and text == "", (ok, text))
    L.check("the same window gets another app-open, not a second window",
            bool(L.until(6, lambda: len(phone.opens) >= 2, 0.05)) and W.scrcpy_runs(box) == 1,
            (len(phone.opens), W.scrcpy_runs(box)))

    # app close
    ok, text = box.command(["app", "close"])
    L.check("app close is accepted", ok and text == "", (ok, text))
    L.check("app close closes the app window and clears the state",
            bool(L.until(8, lambda: apps_state(box) is None and W.screen(box).get("state") == "closed", 0.05)),
            (apps_state(box), W.screen(box)))

    # phone's button / lock under window: computer lock closes the window and wish at once
    box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("a new click after close opens a window again", bool(L.until(8, lambda: phone.app_starts >= 2, 0.05)))
    box.cli("locked", "yes")
    L.check("locking the computer closes the app window and its wish",
            bool(L.until(8, lambda: apps_state(box) is None and W.screen(box).get("state") == "closed"
                          and (box.state() or {}).get("locked") is True, 0.05)),
            (apps_state(box), W.screen(box), box.state() and box.state().get("locked")))
    runs = W.scrcpy_runs(box)
    box.cli("locked", "no")
    time.sleep(0.6)
    L.check("break: nothing comes back after unlocking", apps_state(box) is None and W.scrcpy_runs(box) == runs,
            (apps_state(box), W.scrcpy_runs(box) - runs))

    # screen open while an app window is up: the phone's window takes its place
    box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("click opens the app window before screen open", bool(L.until(8, lambda: phone.app_starts >= 3, 0.05)))
    ok, text = box.command(["screen", "open"])
    L.check("screen open is accepted while an app window is up", ok and text == "", (ok, text))
    L.check("the app window goes and the phone's window opens in its place",
            bool(L.until(8, lambda: apps_state(box) is None and W.screen(box).get("state") == "open", 0.05)),
            (apps_state(box), W.screen(box)))
    args = (W.window(box) or {}).get("args", [])
    L.check("the phone's window is the phone's, not the app class", "--window-title=Example phone" in args
            and (W.window(box) or {}).get("env", {}).get("SDL_APP_ID") == "pocketside",
            (args, (W.window(box) or {}).get("env")))
    box.command(["screen", "close"])
    L.until(5, lambda: W.screen(box).get("state") == "closed", 0.05)

    # a click while the phone's window is up opens on the phone (alert open ID SEEN), not an app window
    box.command(["screen", "open"])
    L.check("the phone's window is open before the alert click",
            bool(L.until(8, lambda: W.screen(box).get("state") == "open", 0.05)), W.screen(box))
    starts = phone.app_starts
    before = len(app.seen)
    ok, text = box.command(["app", "open", "test-boot:1", "1.c1"])
    sent_on = L.until(6, lambda: next((m for m in app.seen[before:] if m.get("do") == "open"), None), 0.05)
    L.check("app open while the phone's window is up is sent on as alert open ID SEEN",
            ok and text == "" and sent_on is not None
            and sent_on.get("alert") == 1 and sent_on.get("ver") == 1 and sent_on.get("chat") == "c1"
            and phone.app_starts == starts and apps_state(box) is None and W.screen(box).get("state") == "open",
            (ok, text, sent_on, phone.app_starts - starts, apps_state(box), W.screen(box)))
    box.command(["screen", "close"])
    L.until(5, lambda: W.screen(box).get("state") == "closed", 0.05)

    # a service restart with a window up leaves no wish and opens nothing again
    box.command(["app", "open", "test-boot:1", "1.c1"])
    L.check("click opens the app window before the restart", bool(L.until(8, lambda: phone.app_starts >= 4, 0.05)))
    runs = W.scrcpy_runs(box)
    box.stop()
    box.start()
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s is not None and s.get("ready") is not None, 8)
    time.sleep(0.6)
    L.check("break: a wish does not survive a service restart and nothing reopens",
            bool(s) and apps_state(box) is None and W.screen(box).get("state") == "closed"
            and W.scrcpy_runs(box) == runs,
            (apps_state(box), W.screen(box), W.scrcpy_runs(box) - runs))
finally:
    if app:
        app.close()
    if phone:
        phone.close()
    box.close()
L.finish()
