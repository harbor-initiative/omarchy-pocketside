#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The battery notices: low at 15 % not charging is told once until the level has been over 25 %; charging seen to
rise to 100 %, or resting 20 minutes at 80, 85, 90 or 95, sets phone.charged and tells "charged" once; a locked
computer, Do Not Disturb and a pause hold the notice, and it is shown later only if it is still true; the low note
survives a restart. Uses the real service with a stand-in notification server and a stand-in nmcli."""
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


def rows(box, name):
    p = box.fake_dir / name
    if not p.exists():
        return []
    text = p.read_text()
    out = []
    for line in text[: text.rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def shown(box, body=None):
    return [r for r in rows(box, "notify.log") if body is None or r["body"] == body]


def held_battery(box):
    return [r for r in rows(box, "notify.held") if "Your phone" in r["body"]]


def low_memory(box):
    try:
        return json.loads((box.state_dir / "battery.json").read_text()).get("low")
    except (OSError, ValueError, AttributeError):
        return None


def set_dnd(box, on):
    f = box.home / ".local" / "state" / "omarchy" / "notifications" / "quiet.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dnd": on}))
    time.sleep(0.35)


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.level, self.charging = 80, False

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["battery"], r["charging"], r["can"] = self.level, self.charging, ["screen", "wifi-mark"]
            return r
        if do == "ping":
            return {"re": m["id"], "ok": True, "battery": self.level, "charging": self.charging,
                    "net": "wifi", "sound": False}
        if do == "wifi-mark":
            return {"re": m["id"], "ok": True, "mark": None}
        return super().answer(m)


work = Path(tempfile.mkdtemp(prefix="option-battery-level-"))
try:
    bin_dir = work / "bin"
    bin_dir.mkdir()
    nmcli_log = work / "nmcli.log"
    nmcli = bin_dir / "nmcli"
    nmcli.write_text("#!/bin/sh\n"
                     f"printf '%s\\n' \"$*\" >> {nmcli_log}\n"
                     "exit 1\n")
    nmcli.chmod(0o755)
    env = {"PATH": f"{bin_dir}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "PK_BATTERY_NMCLI_LOG": str(nmcli_log)}
    box = L.Box(settings={"on": {"battery": True}}, stand_ins={"bus": STAND}, env=env,
                patch={"link.PING_REST": 0.15})
    (box.home / ".local" / "state" / "omarchy" / "notifications").mkdir(parents=True)
    box.start()
    try:
        s = box.wait_state(lambda s: s.get("ready") is not None, 8)
        L.check("the service is up with battery on", bool(s))
        box.command(["locked", "no"])
        app = L.Peer(box, who="app").dial()
        app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
        L.until(5, lambda: ((box.state() or {}).get("phone") or {}).get("app") is True)
        p = Phone(box).dial()
        L.check("battery is ready while the phone is connected",
                bool(box.wait_state(lambda s: "battery" in s["ready"] and s["phone"]["bridge"], 8)),
                (box.state() or {}).get("ready"))

        # low: told once at 15, not again at 10, and only again after the level has been over 25
        p.level, p.charging = 15, False
        ok = L.until(6, lambda: len(shown(box, "Your phone is at 15%.")) >= 1)
        L.check("15 % not charging: the low notice is shown once", bool(ok), rows(box, "notify.log")[-2:])
        L.check("the low note is kept in battery.json", low_memory(box) is True, low_memory(box))
        L.check("the log has one option_note told low", box.log().count("option battery: told low") == 1,
                box.log()[-400:])
        L.check("notify.log has no name or secret in it", all("battery.json" not in r["body"] for r in rows(box, "notify.log")))
        p.level = 10
        time.sleep(0.5)
        L.check("10 % after 15 %: not told a second time while low",
                len(shown(box, "Your phone is at 10%.")) == 0 and len(shown(box, "Your phone is at 15%.")) == 1,
                rows(box, "notify.log"))
        p.level = 25
        time.sleep(0.4)
        L.check("25 % does not reset the low note: still true in memory", low_memory(box) is True, low_memory(box))
        p.level = 26
        L.check("26 % resets the low note to false", bool(L.until(4, lambda: low_memory(box) is False)),
                low_memory(box))
        p.level = 15
        ok = L.until(6, lambda: len(shown(box, "Your phone is at 15%.")) >= 2)
        L.check("15 % again after over 25 %: told again", bool(ok), len(shown(box, "Your phone is at 15%.")))
        L.check("the log has a second option_note told low", box.log().count("option battery: told low") == 2,
                box.log()[-400:])

        # charged: charging seen to rise to 100 sets phone.charged and tells once
        p.level, p.charging = 50, True
        L.check("charging at 50 % is seen", bool(box.wait_state(
            lambda s: s["phone"]["battery"] == 50 and s["phone"]["charging"] is True, 4)),
            (box.state() or {}).get("phone"))
        p.level = 51
        L.check("charging at 51 % is seen", bool(box.wait_state(lambda s: s["phone"]["battery"] == 51, 4)),
                (box.state() or {}).get("phone"))
        p.level = 100
        ok = L.until(6, lambda: len(shown(box, "Your phone is charged.")) >= 1)
        L.check("charging, seen to rise, to 100 %: the full notice is shown", bool(ok), rows(box, "notify.log")[-2:])
        L.check("100 % charging sets phone.charged true",
                bool(box.wait_state(lambda s: s["phone"].get("charged") is True, 4)),
                (box.state() or {}).get("phone"))
        L.check("the log has one option_note told full", box.log().count("option battery: told full") == 1,
                box.log()[-400:])
        time.sleep(0.5)
        L.check("100 % charging again: the full notice is not told twice",
                len(shown(box, "Your phone is charged.")) == 1, len(shown(box, "Your phone is charged.")))
        p.level, p.charging = 99, False
        L.check("unplugged: phone.charged goes false",
                bool(box.wait_state(lambda s: s["phone"].get("charged") is False, 4)),
                (box.state() or {}).get("phone"))
        # no rise: plugged in at 100 without having been seen to charge is no full notice
        p.level, p.charging = 90, False
        L.check("90 % not charging is seen", bool(box.wait_state(lambda s: s["phone"]["battery"] == 90, 4)),
                (box.state() or {}).get("phone"))
        p.level, p.charging = 100, True
        L.check("100 % charging is seen", bool(box.wait_state(
            lambda s: s["phone"]["battery"] == 100 and s["phone"]["charging"] is True, 4)),
            (box.state() or {}).get("phone"))
        time.sleep(0.5)
        L.check("100 % without a rise seen: no charged state and no second full notice",
                (box.state() or {})["phone"].get("charged") is False
                and len(shown(box, "Your phone is charged.")) == 1,
                ((box.state() or {}).get("phone"), shown(box, "Your phone is charged.")))

        # locked: the notice waits and is shown after unlocking if still true
        p.level, p.charging = 40, False
        L.check("40 % resets low before the lock test", bool(L.until(4, lambda: low_memory(box) is False)),
                low_memory(box))
        box.command(["locked", "yes"])
        p.level = 15
        L.check("the low note is saved while locked", bool(L.until(4, lambda: low_memory(box) is True)),
                low_memory(box))
        before = len(shown(box, "Your phone is at 15%."))
        time.sleep(0.7)
        L.check("locked: no low notice is shown and none is sent to the shell",
                len(shown(box, "Your phone is at 15%.")) == before and not held_battery(box),
                (rows(box, "notify.log")[-2:], rows(box, "notify.held")))
        box.command(["locked", "no"])
        L.check("unlocked later while still low: the notice is shown",
                bool(L.until(5, lambda: len(shown(box, "Your phone is at 15%.")) == before + 1)),
                len(shown(box, "Your phone is at 15%.")))

        # locked and no longer true: the waiting notice is not shown after unlocking
        box.command(["locked", "yes"])
        p.level = 40
        L.until(4, lambda: low_memory(box) is False)
        p.level = 15
        L.until(4, lambda: low_memory(box) is True)
        p.level = 30
        L.until(4, lambda: low_memory(box) is False)
        before = len(shown(box, "Your phone is at 15%."))
        box.command(["locked", "no"])
        time.sleep(0.7)
        L.check("the waiting notice is not shown when the battery is no longer low",
                len(shown(box, "Your phone is at 15%.")) == before, rows(box, "notify.log")[-2:])
        p.level = 15
        L.check("15 % again while unlocked: the notice is shown",
                bool(L.until(5, lambda: len(shown(box, "Your phone is at 15%.")) == before + 1)),
                len(shown(box, "Your phone is at 15%.")))

        # Do Not Disturb: the notice waits and appears when DND ends
        p.level = 40
        L.until(4, lambda: low_memory(box) is False)
        set_dnd(box, True)
        before = len(shown(box, "Your phone is at 15%."))
        p.level = 15
        L.check("the low note is saved while Do Not Disturb is on", bool(L.until(4, lambda: low_memory(box) is True)))
        time.sleep(0.7)
        L.check("Do Not Disturb: no low notice is shown",
                len(shown(box, "Your phone is at 15%.")) == before and not held_battery(box),
                (shown(box, "Your phone is at 15%."), held_battery(box)))
        set_dnd(box, False)
        L.check("when Do Not Disturb ends, the waiting notice is shown while still low",
                bool(L.until(5, lambda: len(shown(box, "Your phone is at 15%.")) == before + 1)),
                len(shown(box, "Your phone is at 15%.")))

        # alerts paused: the notice waits and appears after resume while still true
        p.level = 40
        L.until(4, lambda: low_memory(box) is False)
        ok, text = box.command(["alerts", "pause", "1h"])
        L.check("alerts can be paused", ok, text)
        before = len(shown(box, "Your phone is at 15%."))
        p.level = 15
        L.until(4, lambda: low_memory(box) is True)
        time.sleep(0.7)
        L.check("alerts paused: no low notice is shown", len(shown(box, "Your phone is at 15%.")) == before,
                shown(box, "Your phone is at 15%."))
        box.command(["alerts", "resume"])
        p.level = 14
        L.check("after resume, the waiting notice is shown with the level it has then",
                bool(L.until(5, lambda: len(shown(box, "Your phone is at 14%.")) >= 1)), rows(box, "notify.log")[-2:])

        # service restart: what was told about low is kept and not told again while low remains
        p.level = 15
        L.until(4, lambda: low_memory(box) is True)
        before = len(shown(box, "Your phone is at 15%."))
        p.close()
        listens = box.log().count("listening on the Tailscale address")
        box.stop()
        box.start()
        L.check("the service starts again after a restart",
                bool(L.until(8, lambda: box.log().count("listening on the Tailscale address") > listens
                             and box.state() is not None)), box.log()[-300:])
        box.command(["locked", "no"])
        p2 = Phone(box)
        p2.level, p2.charging = 15, False
        p2.dial()
        L.check("after restart battery is ready again",
                bool(box.wait_state(lambda s: "battery" in s["ready"] and s["phone"]["bridge"], 8)))
        time.sleep(0.7)
        L.check("after restart, a low battery already told is not told again",
                low_memory(box) is True and len(shown(box, "Your phone is at 15%.")) == before,
                (low_memory(box), len(shown(box, "Your phone is at 15%.")), before))
        p2.close()
    finally:
        box.close()

    # the 20-minute charge-limit rest, on the part itself with a short HELD
    unit = Path(tempfile.mkdtemp(prefix="option-battery-limit-"))
    try:
        for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                         ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
            os.environ[var] = str(unit / sub)
        sys.path.insert(0, str(L.SERVICE))
        spec = importlib.util.spec_from_file_location("option_battery_unit", L.SRC / "options" / "battery" / "__init__.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["option_battery_unit"] = mod
        spec.loader.exec_module(mod)
        mod.HELD = 0.08

        class Alerts:
            def __init__(self):
                self.cards = []

            def popup(self, key, body, buttons):
                self.cards.append((key, body))

        class Alerting:
            def __init__(self, svc):
                self.svc = svc

            def may_tell(self):
                return self.svc.lock is False

            def connected(self):
                return True

        class Link:
            def __init__(self):
                self.can = {"bridge": frozenset()}
                self.up = True

            def connected(self):
                return self.up

        class Svc:
            def __init__(self):
                self.lock = False
                self.link = Link()
                self.alerts = Alerts()
                self.alerting = Alerting(self)
                self.tasks = set()
                self.published = 0

            def part(self, name):
                return {"alerts": self.alerts, "alerting": self.alerting}.get(name)

            def locked(self):
                return self.lock

            def spawn(self, coro):
                t = asyncio.get_running_loop().create_task(coro)
                self.tasks.add(t)
                t.add_done_callback(self.tasks.discard)
                return t

            def publish(self):
                self.published += 1

        async def limit_cases():
            svc = Svc()
            o = mod.Option(svc)
            o.power(84, True)
            o.power(85, True)
            await asyncio.sleep(0.02)
            L.check("at a charge limit, the 20-minute wait starts without a notice yet",
                    not o.charged and not svc.alerts.cards, svc.alerts.cards)
            await asyncio.sleep(0.22)
            if svc.tasks:
                await asyncio.gather(*list(svc.tasks), return_exceptions=True)
            L.check("resting at 85 % while charging sets charged, publishes and tells full",
                    o.charged is True and svc.published >= 1
                    and any(body == "Your phone is charged." for _, body in svc.alerts.cards),
                    (o.charged, svc.published, svc.alerts.cards))
            svc2 = Svc()
            o2 = mod.Option(svc2)
            o2.power(84, True)
            o2.power(85, True)
            o2.power(86, True)
            await asyncio.sleep(0.22)
            L.check("leaving the limit before the wait ends cancels it: no charged notice",
                    not o2.charged and not svc2.alerts.cards, (o2.charged, svc2.alerts.cards))
            await o.stop()
            await o2.stop()

        asyncio.run(limit_cases())
    finally:
        shutil.rmtree(unit, ignore_errors=True)
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
