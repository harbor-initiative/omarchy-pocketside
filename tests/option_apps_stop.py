#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping apps: its part stops with a window up, starting or waiting: the wish and the watcher go, the screen's
app window is left, and a new run does not open again; the service stopped with a window up closes it, and switching
the option off is accepted, restarts, and after the restart the option is not loaded and nothing reopens."""
import asyncio
import importlib.util
import json
import os
import ssl
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
from _alerts_key import with_key  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="option-apps-stop-unit-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
sys.path.insert(0, str(HERE.parent / "service"))
spec = importlib.util.spec_from_file_location("option_apps_stop_unit", HERE.parent / "options" / "apps" / "__init__.py")
M = importlib.util.module_from_spec(spec)
sys.modules["option_apps_stop_unit"] = M
spec.loader.exec_module(M)


class Screen:
    def __init__(self):
        self.app, self.want, self.phase = None, True, "opening"
        self.leaves = 0

    def app_rid(self):
        return "rid"

    def reask(self):
        pass

    def set_want(self, want, why):
        self.want = want
        if not want:
            self.app = None
            self.phase = "closed"

    async def leave_app(self):
        self.leaves += 1
        self.app = None
        self.want = False
        self.phase = "closed"


class Parts:
    def covering(self):
        return True

    def fault(self, *a):
        pass


class Link:
    phone = {"locked": False, "secure": True}


class Svc:
    def __init__(self):
        self.screen = Screen()
        self.parts = Parts()
        self.link = Link()
        self.published = 0
        self.closed = False
        self.tasks = []

    def part(self, name):
        return self.screen if name == "screen" else None

    def setting(self, key):
        return True

    def locked(self):
        return False

    def publish(self):
        self.published += 1

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(t)
        return t


async def stop_cases():
    for step in ("waiting", "opening", "open"):
        svc = Svc()
        o = M.Option(svc)
        o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
        o.step = step
        svc.screen.app, svc.screen.want = o.wish, True
        o.watcher = svc.spawn(o.watch())
        o.sender = svc.spawn(asyncio.sleep(30))
        watcher, sender = o.watcher, o.sender
        await asyncio.sleep(0.02)
        await o.stop()
        await asyncio.gather(watcher, sender, return_exceptions=True)
        L.check(f"stop with a {step} window clears the wish and the step",
                o.wish is None and o.step is None and o.state() == {"apps": None},
                (o.wish, o.step, o.state()))
        L.check(f"stop with a {step} window leaves the screen's app window and cancels its tasks",
                svc.screen.leaves == 1 and svc.screen.app is None
                and watcher.cancelled() and sender.cancelled(),
                (svc.screen.leaves, watcher.cancelled(), sender.cancelled()))
        gone = M.Option(svc)
        L.check(f"a new run after a stop with a {step} window has no wish and opens nothing",
                gone.wish is None and gone.state() == {"apps": None}, gone.state())


asyncio.run(stop_cases())


# service side: stopped and switched off with the app window up
class AppPhone(W.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.app_starts = 0
        self.opens = []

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
            args, tickets = m.get("args"), m.get("tickets")
            scid = next((a[5:] for a in args if isinstance(a, str) and a.startswith("scid=")), None)
            if not isinstance(tickets, list) or len(tickets) != 2 or not scid:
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
        if do == "app-open":
            self.opens.append(m)
            rid = m["id"]

            def opened():
                time.sleep(0.05)
                try:
                    self.send({"type": "opened", "of": rid, "result": "ok", "moved": False})
                except (OSError, ssl.SSLError):
                    pass
            threading.Thread(target=opened, daemon=True).start()
            return {"re": rid, "ok": True}
        return super().answer(m)


class App(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, who="app", **kw)

    def dial_app(self):
        self.dial()
        self.send({"type": "hello", "can": ["apps"], "battery": 80, "charging": False})
        L.until(5, lambda: any(m.get("do") == "hello" for m in self.seen))
        return self


def apps_state(box):
    return (box.state() or {}).get("apps")


def open_window(box, phone, app):
    app.send(with_key({"type": "alert", "n": 1, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
                       "text": "Lunch", "when": 1_800_000_001, "ver": 1, "chat": "c1", "reply": False,
                       "clear": True, "open": True}))
    app.send({"type": "synced", "ids": [1]})
    box.wait_state(lambda s: any(a.get("id") == "test-boot:1" for a in s.get("alerts", [])), 8)
    ok, text = box.command(["app", "open", "test-boot:1", "1.c1"])
    return ok and text == "" and L.until(8, lambda: phone.app_starts >= 1, 0.05)


box = L.Box(settings={"on": {"apps": True}}, stand_ins={"screen": str(L.FAKE / "screen_probe.py")},
            env={"FAKE_SCREEN": "1"}, network="wifi")
W.hypr_folder(box)
box.start()
box.cli("locked", "no")
phone = app = None
try:
    box.wait_state(lambda s: s is not None and s.get("on", {}).get("apps") is True
                   and "apps" not in s.get("broken", []), 8)
    phone = AppPhone(box, width=1080, height=2340, corner=108).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True, 0.05)
    phone.send({"type": "lock", "locked": False, "secure": True})
    app = App(box).dial_app()
    box.wait_state(lambda s: "apps" in (s.get("ready") or []), 8)
    L.check("window up before the service stop", open_window(box, phone, app) and phone.app_starts == 1)
    t0 = time.monotonic()
    box.stop()
    L.check("the service stops within 5 s with an app window up", time.monotonic() - t0 < 5,
            round(time.monotonic() - t0, 2))
    runs = W.scrcpy_runs(box)
    box.start()
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s is not None and s.get("ready") is not None, 8)
    time.sleep(0.5)
    L.check("break: after a service stop with a window up nothing reopens and no wish survives",
            bool(s) and apps_state(box) is None and W.screen(box).get("state") == "closed"
            and W.scrcpy_runs(box) == runs,
            (apps_state(box), W.screen(box), W.scrcpy_runs(box) - runs))
    if phone:
        phone.close()
    if app:
        app.close()
    phone = AppPhone(box, width=1080, height=2340, corner=108).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True, 0.05)
    phone.send({"type": "lock", "locked": False, "secure": True})
    app = App(box).dial_app()
    box.wait_state(lambda s: "apps" in (s.get("ready") or []), 8)
    L.check("window up before switching the option off",
            open_window(box, phone, app) and phone.app_starts == 1, phone.app_starts)
    r = box.cli("option", "apps", "off")
    L.check("switching apps off while it runs is accepted and says it restarts",
            r.returncode == 0 and "apps is off" in r.stdout and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("switching off writes the setting off",
            json.loads((box.config / "settings.json").read_text())["on"]["apps"] is False)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching off asks systemd to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"),
            box.calls("systemctl"))
    box.stop()
    box.start()
    s = box.wait_state(lambda s: s is not None and s.get("ready") is not None, 8)
    ok, mods = box.command(["modules"])
    L.check("after switching off and restarting: not loaded, not ready, no state key, no window",
            bool(s) and "option_apps" not in mods and "apps" not in s["ready"] and "apps" not in s
            and s["on"]["apps"] is False and W.screen(box).get("state") == "closed",
            (mods, s and s.get("ready"), s and sorted(s), W.screen(box)))
finally:
    if app:
        app.close()
    if phone:
        phone.close()
    box.close()
L.finish()
