#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping quiet: the service stopped while the phone is quiet leaves a 120 s lease, never an off and never a long
lease, and a restarted service asks for a new lease while Do Not Disturb is still on. Switching the option off while
it runs is accepted and restarts; after the restart quiet is not loaded. The option part on its own: stop cuts a long
lease to 120 s, leaves a shorter one, sends no off, and cancels its timer."""
import asyncio
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")


def set_dnd(box, on):
    f = box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dnd": on}))
    time.sleep(0.4)


class App(L.Peer):
    def __init__(self, box, **kw):
        kw.setdefault("who", "app")
        super().__init__(box, **kw)
        self.quiet = []

    def dial(self, reading=True):
        super().dial(reading)
        self.send({"type": "hello", "can": ["quiet"], "battery": 80, "charging": False})
        return self

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            return {"re": m["id"], "ok": True, "battery": 80, "charging": False}
        if do == "ping":
            return {"re": m["id"], "ok": True, "battery": 80, "charging": False, "net": "wifi", "sound": False}
        if do == "quiet":
            self.quiet.append((m.get("on"), m.get("for")))
            return {"re": m["id"], "ok": True, "on": True} if m.get("on") is not False else {"re": m["id"], "ok": True}
        return super().answer(m)

    def asks(self):
        return list(self.quiet)


try:
    # 1. service stopped while the phone is quiet: a 120 s lease, not off, then a new lease after a restart
    box = L.Box(settings={"on": {"quiet": True}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND}).start()
    try:
        (box.home / ".local" / "state" / "omarchy" / "notifications").mkdir(parents=True, exist_ok=True)
        (box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json").write_text(
            json.dumps({"dnd": True}))
        box.command(["locked", "no"])
        box.wait_state(lambda s: s.get("ready") is not None, 8)
        app = App(box).dial()
        s = box.wait_state(lambda s: "quiet" in s.get("ready", []) and s["phone"].get("quiet") is True, 8)
        L.check("the phone is quiet before the stop", bool(s) and (True, 1800) in app.asks(),
                (s and s.get("phone"), app.asks()))
        n = len(app.asks())
        t0 = time.monotonic()
        box.stop()
        took = time.monotonic() - t0
        L.check("the service stops within 5 s", took < 5, round(took, 2))
        after = app.asks()[n:]
        L.check("break: a stop that ends quiet: the stop sends a lease, not off",
                (True, 120) in after and (False, None) not in after, after)
        L.check("break: a stop that leaves a long lease: the cut lease is 120 s, not 1,800",
                all(sec in (120, None) for _, sec in after), after)
        app.close()
        box.start()
        L.until(10, lambda: box.log().count("listening on the Tailscale address") >= 2)
        box.command(["locked", "no"])
        box.wait_state(lambda s: s.get("ready") is not None, 8)
        app = App(box).dial()
        L.check("after a restart while Do Not Disturb is still on, a new full lease is asked",
                bool(box.wait_state(lambda s: "quiet" in s.get("ready", []) and s["phone"].get("quiet") is True, 8))
                and (True, 1800) in app.asks(), app.asks())

        # 2. switched off while it runs: accepted, setting off, restart asked; after the restart not loaded
        r = box.cli("option", "quiet", "off")
        L.check("switching off while it runs is accepted and says it restarts",
                r.returncode == 0 and "quiet is off" in r.stdout and "restarting" in r.stdout,
                (r.returncode, r.stdout))
        L.check("switching off writes the setting off",
                json.loads((box.config / "settings.json").read_text())["on"]["quiet"] is False)
        L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
        L.check("switching off logs the change and the restart",
                "option quiet is off" in box.log() and "restarting itself after a change of quiet" in box.log(),
                box.log()[-400:])
        app.close()
        box.stop()
        box.start()
        s = box.wait_state(lambda s: s.get("ready") is not None, 8)
        ok, mods = box.command(["modules"])
        L.check("after switching off and restarting: not loaded, not ready, no state key",
                bool(s) and "option_quiet" not in mods and "quiet" not in s["ready"] and "quiet" not in s
                and s["on"]["quiet"] is False,
                s and (mods, s.get("ready"), sorted(s)))
    finally:
        box.close()

    # 3. the option part on its own: stop cuts only, never lengthens, never sends off, and cancels its timer
    unit = Path(tempfile.mkdtemp(prefix="option-quiet-stop-unit-"))
    try:
        for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                         ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
            os.environ[var] = str(unit / sub)
        sys.path.insert(0, str(L.SERVICE))
        spec = importlib.util.spec_from_file_location("option_quiet_stop_unit",
                                                      L.SRC / "options" / "quiet" / "__init__.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["option_quiet_stop_unit"] = mod
        spec.loader.exec_module(mod)

        class Link:
            can = {"app": frozenset({"quiet"})}

        class Alerting:
            def __init__(self):
                self.asks = []

            async def ask(self, do, limit=5, **kw):
                self.asks.append((limit, kw.get("on"), kw.get("for")))
                return {"ok": True, "on": True}

        class Alerts:
            def popup(self, *a):
                pass

        class Svc:
            def __init__(self):
                self.lock = False
                self.link = Link()
                self.alerting = Alerting()
                self.alerts = Alerts()
                self.tasks = set()

            def part(self, name):
                return {"alerting": self.alerting, "alerts": self.alerts}.get(name)

            def option(self, name):
                return name == "quiet"

            def setting(self, key):
                return True

            def locked(self):
                return self.lock

            def loud(self):
                return "omarchy-action"

            def spawn(self, coro):
                t = asyncio.get_running_loop().create_task(coro)
                self.tasks.add(t)
                t.add_done_callback(self.tasks.discard)
                return t

            def publish(self):
                pass

        async def stop_cases():
            svc = Svc()
            o = mod.Option(svc)
            o.leased = True
            o.ends = mod.boottime() + 1700
            o.renew_timer.set(0.15, o.renew)
            await o.stop()
            L.check("a stop with a long lease asks for 120 s with a 1 s limit, and not off",
                    svc.alerting.asks == [(1, True, 120)], svc.alerting.asks)
            L.check("a stop cancels the renewal timer", o.renew_timer.handle is None, o.renew_timer.handle)
            n = len(svc.alerting.asks)
            await asyncio.sleep(0.25)
            L.check("break: a timer left after stop: nothing more is asked",
                    len(svc.alerting.asks) == n, svc.alerting.asks[n:])

            svc = Svc()
            o = mod.Option(svc)
            o.leased = True
            o.ends = mod.boottime() + 60
            await o.stop()
            L.check("a stop with a lease under 120 s leaves it and sends nothing",
                    svc.alerting.asks == [], svc.alerting.asks)

            svc = Svc()
            o = mod.Option(svc)
            o.leased = False
            await o.stop()
            L.check("a stop with no lease sends nothing", svc.alerting.asks == [], svc.alerting.asks)

        asyncio.run(stop_cases())
    finally:
        shutil.rmtree(unit, ignore_errors=True)
except Exception:
    import traceback
    L.check("the checks run to their end", False, traceback.format_exc()[-900:])
finally:
    L.finish()
