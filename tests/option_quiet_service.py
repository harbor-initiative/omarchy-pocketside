#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Do Not Disturb on this computer quiets the phone through a lease: the readiness, the state, the first-time card
through quiet, the phone's own off, a lock cut to 120 s and never longer, an old app, no access and the lost link.
Also the computer option's own timer: renewal every 600 s, no timer at rest, and cuts never lengthen. Uses the real
service with a stand-in app and notification bus."""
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
CARD = "Your phone is quiet too. Calls won't ring."
NO_ACCESS = "Your phone couldn't go quiet. Run pocketside setup."


def rows(box, name):
    p = box.fake_dir / name
    if not p.exists():
        return []
    text = p.read_text()
    out = []
    for x in text[: text.rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def shown(box, body=None):
    return [r for r in rows(box, "notify.log") if body is None or r["body"] == body]


def set_dnd(box, on):
    f = box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dnd": on}))
    time.sleep(0.4)


class App(L.Peer):
    """The alerts app with the quiet part: records each quiet ask and answers as configured."""

    def __init__(self, box, can=("quiet",), answer=None, **kw):
        kw.setdefault("who", "app")
        super().__init__(box, **kw)
        self.can = list(can)
        self.answer_quiet = answer or {"ok": True, "on": True}
        self.quiet = []

    def dial(self, reading=True):
        super().dial(reading)
        self.send({"type": "hello", "can": self.can, "battery": 80, "charging": False})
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
            if m.get("on") is False:
                return {"re": m["id"], "ok": True}
            return {"re": m["id"], **self.answer_quiet}
        return super().answer(m)

    def asks(self):
        return list(self.quiet)


def start_box(quiet=True, dnd=None):
    box = L.Box(settings={"on": {"quiet": quiet}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND}).start()
    (box.home / ".local" / "state" / "omarchy" / "notifications").mkdir(parents=True, exist_ok=True)
    if dnd is not None:
        (box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json").write_text(
            json.dumps({"dnd": dnd}))
    box.command(["locked", "no"])
    return box


try:
    # ---------- the rows, with the app connected and the computer unlocked
    box = start_box(dnd=False)
    try:
        L.check("the service is up with quiet on", bool(box.wait_state(lambda s: s.get("ready") is not None, 8)))
        app = App(box).dial()
        s = box.wait_state(lambda s: "quiet" in s.get("ready", []), 8)
        L.check("quiet is ready once the app says it can", bool(s), (box.state() or {}).get("ready"))
        L.check("the state has the quiet key and phone.quiet false at rest",
                bool(s) and s.get("quiet") == {"on": False, "until": 0} and s["phone"].get("quiet") is False,
                s and (s.get("quiet"), s.get("phone")))
        L.until(5, lambda: app.asks() == [(False, None)])
        L.check("at connect with nothing to be quiet about: only an off", app.asks() == [(False, None)], app.asks())
        time.sleep(0.6)
        L.check("at rest no renewal or second ask runs", app.asks() == [(False, None)], app.asks())

        set_dnd(box, True)
        L.check("Do Not Disturb on here asks for a 1,800 s lease",
                bool(L.until(5, lambda: (True, 1800) in app.asks())), app.asks())
        s = box.wait_state(lambda s: s["phone"].get("quiet") is True, 5)
        L.check("the state says phone.quiet true and quiet on with an until ahead",
                bool(s) and s["quiet"]["on"] is True and time.time() < s["quiet"]["until"] <= time.time() + 1800,
                s and s.get("quiet"))
        card = L.until(5, lambda: shown(box, CARD))
        L.check("the first time: a card through Do Not Disturb with Keep it ringing, on the core popup default 8 s",
                bool(card) and card[-1]["app"] == "omarchy-action" and card[-1]["expire"] == 8000
                and card[-1]["actions"][0][0] == "Keep it ringing"
                and card[-1]["actions"][0][1][1:] == ["option", "quiet", "off"]
                and card[-1]["actions"][0][1][0].endswith("/pocketside"), card)
        L.check("the first-time card is remembered in quiet.json",
                json.loads((box.state_dir / "quiet.json").read_text()).get("quiet") is True,
                (box.state_dir / "quiet.json").exists())
        L.check("no log line is written for a normal quiet", "option quiet:" not in box.log(), box.log()[-400:])

        set_dnd(box, False)
        L.check("Do Not Disturb off rings the phone again at once",
                bool(L.until(5, lambda: app.asks()[-1] == (False, None))) and app.asks().count((False, None)) >= 2,
                app.asks())
        L.check("Do Not Disturb off clears phone.quiet and the state",
                bool(box.wait_state(lambda s: s["phone"].get("quiet") is False
                                    and s.get("quiet") == {"on": False, "until": 0}, 5)),
                (box.state() or {}).get("quiet"))

        set_dnd(box, True)
        L.check("Do Not Disturb on again asks for the lease", bool(L.until(5, lambda: (True, 1800) in app.asks())))
        L.until(5, lambda: (box.state() or {}).get("phone", {}).get("quiet") is True)
        time.sleep(0.4)
        L.check("the first-time card came once, not each time", len(shown(box, CARD)) == 1, len(shown(box, CARD)))

        app.send({"type": "quiet", "on": False})
        L.check("switched off on the phone: phone.quiet follows at once",
                bool(box.wait_state(lambda s: s["phone"].get("quiet") is False, 5)),
                (box.state() or {}).get("phone"))
        L.check("a phone off is logged as quiet: phone refused",
                box.log().count("option quiet: phone refused") == 1, box.log()[-400:])
        n = len(app.asks())
        time.sleep(0.5)
        L.check("switched off on the phone stays off until Do Not Disturb goes off and on",
                len(app.asks()) == n, app.asks()[n:])
        set_dnd(box, False)
        L.until(5, lambda: app.asks()[-1] == (False, None))
        set_dnd(box, True)
        L.check("after off and on here, a new lease is asked and quiet comes back",
                bool(L.until(5, lambda: len(app.asks()) > n and (True, 1800) in app.asks()[n:]))
                and bool(box.wait_state(lambda s: s["phone"].get("quiet") is True, 5)),
                app.asks()[n:])

        # a lock cuts the lease to 120 s, never longer, and no renewal runs while locked
        n = len(app.asks())
        box.command(["locked", "yes"])
        L.check("at a lock the lease is cut to 120 s",
                bool(L.until(5, lambda: len(app.asks()) > n and app.asks()[-1] == (True, 120))), app.asks()[n:])
        L.until(5, lambda: (box.state() or {}).get("quiet", {}).get("until", 0) <= int(time.time()) + 121)
        time.sleep(0.5)
        L.check("break: a long lease while locked: none is asked after the cut",
                all((on, sec) == (True, 120) for on, sec in app.asks()[n:]), app.asks()[n:])
        n = len(app.asks())
        box.command(["locked", "yes"])
        time.sleep(0.4)
        L.check("saying locked again sends nothing", app.asks()[n:] == [], app.asks()[n:])

        set_dnd(box, False)
        L.check("switched off while locked: off at once",
                bool(L.until(5, lambda: len(app.asks()) > n and app.asks()[-1] == (False, None))), app.asks()[n:])
        n = len(app.asks())
        set_dnd(box, True)
        time.sleep(0.5)
        L.check("switched on while locked: nothing is sent", app.asks()[n:] == [], app.asks()[n:])
        box.command(["locked", "no"])
        L.check("then on at the unlock: 1,800 s again",
                bool(L.until(5, lambda: len(app.asks()) > n and app.asks()[-1] == (True, 1800))), app.asks()[n:])
        L.until(5, lambda: (box.state() or {}).get("phone", {}).get("quiet") is True)

        # the app goes and comes back with Do Not Disturb still on
        app.close()
        L.check("the app gone: not ready and phone.quiet false",
                bool(box.wait_state(lambda s: "quiet" not in s.get("ready", [])
                                    and s["phone"].get("quiet") is False, 8)),
                (box.state() or {}).get("ready"))
        app = App(box).dial()
        L.check("the app back while Do Not Disturb is on: a new lease at once",
                bool(box.wait_state(lambda s: "quiet" in s.get("ready", []), 8))
                and bool(L.until(5, lambda: (True, 1800) in app.asks())),
                app.asks())
        L.until(5, lambda: (box.state() or {}).get("phone", {}).get("quiet") is True)
        L.check("the first-time card is not shown a second time after a reconnect", len(shown(box, CARD)) == 1,
                len(shown(box, CARD)))

        # an app that never said it can
        old = App(box, can=("share",)).dial()
        L.check("an app that lacks quiet: quiet is not ready, phone.quiet false and nothing is asked",
                bool(box.wait_state(lambda s: "quiet" not in s.get("ready", [])
                                    and s["phone"].get("quiet") is False, 8)),
                (box.state() or {}).get("ready"))
        app.close()
        time.sleep(0.4)
    finally:
        box.close()

    # ---------- no access: one card and a refused log, not quiet
    box = start_box(dnd=True)
    try:
        box.wait_state(lambda s: s.get("ready") is not None, 8)
        app = App(box, answer={"ok": False, "error": "no_access"}).dial()
        L.check("without access the lease is asked and refused",
                bool(L.until(6, lambda: (True, 1800) in app.asks())), app.asks())
        L.check("without access phone.quiet stays false and no state says on",
                bool(box.wait_state(lambda s: "quiet" in s.get("ready", [])
                                    and s["phone"].get("quiet") is False
                                    and s.get("quiet", {}).get("on") is False, 6)),
                (box.state() or {}).get("quiet"))
        L.check("the refusal is logged once as quiet: phone refused",
                box.log().count("option quiet: phone refused") == 1, box.log()[-400:])
        card = L.until(5, lambda: shown(box, NO_ACCESS))
        L.check("the person sees the no-access sentence once, on the core popup default 8 s",
                bool(card) and card[-1]["app"] == "omarchy-action" and card[-1]["actions"] == []
                and card[-1]["expire"] == 8000, card)
        set_dnd(box, False)
        time.sleep(0.4)
        set_dnd(box, True)
        L.until(6, lambda: app.asks().count((True, 1800)) >= 2)
        time.sleep(0.4)
        L.check("no access: the sentence is shown once, not again", len(shown(box, NO_ACCESS)) == 1,
                len(shown(box, NO_ACCESS)))
    finally:
        box.close()

    # ---------- app left out at setup: quiet on stays on, not ready and no lease
    box = L.Box(settings={"alerts": False, "on": {"quiet": True}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND}).start()
    try:
        (box.home / ".local" / "state" / "omarchy" / "notifications").mkdir(parents=True, exist_ok=True)
        (box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json").write_text(
            json.dumps({"dnd": True}))
        box.command(["locked", "no"])
        box.wait_state(lambda s: s.get("ready") is not None, 8)
        app = App(box).dial()
        s = box.wait_state(lambda s: s["phone"].get("app") is True, 8)
        time.sleep(0.6)
        s = box.state() or {}
        L.check("app left out: quiet is on but not ready, phone.quiet false and the state says off",
                bool(s) and s.get("on", {}).get("quiet") is True and "quiet" not in s.get("ready", [])
                and s["phone"].get("quiet") is False and s.get("quiet") == {"on": False, "until": 0},
                (s.get("on"), s.get("ready"), s.get("phone"), s.get("quiet")))
        L.check("app left out: no quiet lease is asked while Do Not Disturb is on",
                not any(on is True for on, _ in app.asks()), app.asks())
        set_dnd(box, False)
        set_dnd(box, True)
        time.sleep(0.5)
        L.check("app left out: toggling Do Not Disturb still asks no lease and quiet stays not ready",
                not any(on is True for on, _ in app.asks())
                and "quiet" not in (box.state() or {}).get("ready", [])
                and (box.state() or {}).get("phone", {}).get("quiet") is False,
                (app.asks(), (box.state() or {}).get("ready")))
    finally:
        box.close()

    # ---------- the first-time card waits for the unlock
    box = L.Box(settings={"on": {"quiet": True}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND}).start()
    try:
        (box.home / ".local" / "state" / "omarchy" / "notifications").mkdir(parents=True, exist_ok=True)
        (box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json").write_text(
            json.dumps({"dnd": True}))
        box.wait_state(lambda s: s.get("ready") is not None, 8)
        box.command(["locked", "yes"])
        app = App(box).dial()
        L.check("quiet is ready while locked", bool(box.wait_state(lambda s: "quiet" in s.get("ready", []), 8)))
        time.sleep(0.5)
        L.check("while the computer is locked no lease is asked and no card is shown",
                app.asks() == [] and not shown(box, CARD), (app.asks(), shown(box, CARD)))
        box.command(["locked", "no"])
        L.check("unlocked: the lease is asked and the card comes then",
                bool(L.until(5, lambda: (True, 1800) in app.asks()))
                and bool(L.until(5, lambda: shown(box, CARD))), (app.asks(), shown(box, CARD)))
    finally:
        box.close()

    # ---------- the option part on its own: renewal timer, cuts never lengthen, no timer at rest
    unit = Path(tempfile.mkdtemp(prefix="option-quiet-service-unit-"))
    try:
        for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                         ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
            os.environ[var] = str(unit / sub)
        sys.path.insert(0, str(L.SERVICE))
        spec = importlib.util.spec_from_file_location("option_quiet_service_unit",
                                                      L.SRC / "options" / "quiet" / "__init__.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["option_quiet_service_unit"] = mod
        spec.loader.exec_module(mod)

        class Link:
            can = {"app": frozenset({"quiet"})}

        class Alerting:
            def __init__(self, svc):
                self.svc = svc
                self.asks = []

            async def ask(self, do, limit=5, **kw):
                self.asks.append((kw.get("on"), kw.get("for")))
                return {"ok": True, "on": True}

        class Alerts:
            def __init__(self):
                self.cards = []

            def popup(self, key, body, buttons, app_name=None):
                self.cards.append((key, body, buttons, app_name))

        class Svc:
            def __init__(self):
                self.lock = False
                self.on = True
                self.link = Link()
                self.alerting = Alerting(self)
                self.alerts = Alerts()
                self.tasks = set()
                self.published = 0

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
                self.published += 1

        async def unit_cases():
            mod.RENEW = 0.15
            svc = Svc()
            o = mod.Option(svc)
            o.dnd_changed(True)
            await asyncio.sleep(0.1)
            L.check("Do Not Disturb on asks for 1,800 s and arms the renewal timer",
                    svc.alerting.asks == [(True, 1800)] and o.renew_timer.handle is not None,
                    (svc.alerting.asks, o.renew_timer.handle))
            await asyncio.sleep(0.35)
            L.check("the renewal timer asks again while quiet", svc.alerting.asks.count((True, 1800)) >= 3,
                    svc.alerting.asks)
            o.dnd_changed(False)
            await asyncio.sleep(0.05)
            L.check("Do Not Disturb off sends off and cancels the timer",
                    svc.alerting.asks[-1] == (False, None) and o.renew_timer.handle is None,
                    (svc.alerting.asks[-1], o.renew_timer.handle))
            n = len(svc.alerting.asks)
            await asyncio.sleep(0.3)
            L.check("break: a timer left: nothing is asked after off", len(svc.alerting.asks) == n,
                    svc.alerting.asks[n:])
            L.check("the first-time card came once through the loud sender and quiet.json remembers it",
                    len(svc.alerts.cards) == 1 and svc.alerts.cards[0][0] == "quiet"
                    and svc.alerts.cards[0][3] == "omarchy-action"
                    and json.loads((unit / "state" / "pocketside" / "quiet.json").read_text()) == {"quiet": True},
                    svc.alerts.cards)

            # cuts never lengthen a short lease
            o = mod.Option(Svc())
            o.dnd = True
            o.leased = True
            o.ends = mod.boottime() + 60
            o.locked = None
            o.svc.lock = True
            o.locked_changed()
            await asyncio.sleep(0.05)
            L.check("a lock does not lengthen a lease that is already under 120 s",
                    o.svc.alerting.asks == [], o.svc.alerting.asks)
            o.svc.lock = False
            o.locked_changed()
            await asyncio.sleep(0.05)
            L.check("unlocking asks for a new full lease", o.svc.alerting.asks == [(True, 1800)],
                    o.svc.alerting.asks)
            o.svc.alerting.asks.clear()
            o.locked = None
            o.svc.lock = True
            o.leased = True
            o.ends = mod.boottime() + 600
            o.locked_changed()
            await asyncio.sleep(0.05)
            L.check("a lock cuts a long lease to 120 s", o.svc.alerting.asks == [(True, 120)],
                    o.svc.alerting.asks)

            # sleep: cut long, leave short
            svc = Svc()
            o = mod.Option(svc)
            o.dnd = True
            o.leased = True
            o.ends = mod.boottime() + 600
            o.woke()
            await asyncio.sleep(0.05)
            L.check("after sleep a long lease is cut to 120 s, not lengthened to 1,800",
                    svc.alerting.asks == [(True, 120)], svc.alerting.asks)
            svc.alerting.asks.clear()
            o.leased = True
            o.ends = mod.boottime() + 60
            o.woke()
            await asyncio.sleep(0.05)
            L.check("after sleep a lease under 120 s is left alone, never lengthened",
                    svc.alerting.asks == [], svc.alerting.asks)

        asyncio.run(unit_cases())
    finally:
        shutil.rmtree(unit, ignore_errors=True)
except Exception:
    import traceback
    L.check("the checks run to their end", False, traceback.format_exc()[-900:])
finally:
    L.finish()
