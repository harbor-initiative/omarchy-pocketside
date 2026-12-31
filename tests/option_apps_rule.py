#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The one rule of app windows, every row: the computer must be known unlocked, the phone is not locked only when
its locked or secure flag is False, and anything unknown is locked. The strict check before app-start; the gate
before the lock's gate; a missing part or a fault means no; ready and open_command; state has only state, id and n."""
import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
WORK = Path(tempfile.mkdtemp(prefix="option-apps-rule-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

spec = importlib.util.spec_from_file_location("option_apps_rule", HERE.parent / "options" / "apps" / "__init__.py")
M = importlib.util.module_from_spec(spec)
sys.modules["option_apps_rule"] = M
spec.loader.exec_module(M)


class Screen:
    def __init__(self):
        self.app = None
        self.want = False
        self.phase = "closed"
        self.session = None
        self.ending = None
        self.shown = []
        self.reasks = 0
        self.leaves = 0
        self.set_want_calls = []

    def show_app(self, wish):
        self.app = wish
        self.want = True
        self.phase = "opening"
        self.shown.append(wish)

    def app_rid(self):
        return self.session.get("rid") if self.session else None

    def reask(self):
        self.reasks += 1

    def set_want(self, want, why):
        self.want = want
        self.set_want_calls.append((want, why))
        if not want:
            self.app = None
            self.phase = "closed"

    async def leave_app(self):
        self.leaves += 1
        self.app = None
        self.want = False
        self.phase = "closed"


class Alerting:
    def __init__(self):
        self.connected_flag = True
        self.result = ({"alert": "test-boot:1", "seen": "1.c1", "package": "com.example.chat"}, "")

    def connected(self):
        return self.connected_flag

    @property
    def model(self):
        return SimpleNamespace(window=lambda alert, seen: self.result)


class Alerts:
    def __init__(self):
        self.popups = []

    def popup(self, key, body, buttons, app_name=None):
        self.popups.append({"key": key, "body": body, "buttons": buttons, "app_name": app_name})


class Parts:
    def __init__(self):
        self.ready_list = ["lock"]
        self.covering_flag = False
        self.cmds = []

    def ready(self):
        return list(self.ready_list)

    def covering(self):
        return self.covering_flag

    def command(self, cmd, said):
        self.cmds.append(cmd)
        return False, "That command wasn't understood."


class Link:
    def __init__(self):
        self.bridge = object()
        self.can = {"bridge": frozenset({"apps"}), "app": frozenset({"apps"})}
        self.phone = {"locked": False, "secure": True}


class Svc:
    def __init__(self):
        self.link = Link()
        self.screen = Screen()
        self.alerting = Alerting()
        self.alerts = Alerts()
        self.parts = Parts()
        self.locked_value = False
        self.raise_locked = False
        self.alerts_setting = True
        self.published = 0
        self.tasks = []
        self.loop = None

    def part(self, name):
        return {"screen": self.screen, "alerting": self.alerting, "alerts": self.alerts}.get(name)

    def setting(self, key):
        return self.alerts_setting if key == "alerts" else None

    def locked(self):
        if self.raise_locked:
            raise RuntimeError("fault")
        return self.locked_value

    def publish(self):
        self.published += 1

    def spawn(self, coro):
        t = self.loop.create_task(coro)
        self.tasks.append(t)
        return t


def fresh():
    svc = Svc()
    o = M.Option(svc)
    return o, svc


def arun(coro):
    async def go():
        loop = asyncio.get_running_loop()
        return await coro
    return asyncio.run(go())


L.check("the computer-side sentences are constants in one TEXT dict",
        isinstance(M.TEXT, dict) and M.TEXT["unlock"] == "Unlock the computer first."
        and M.TEXT["no_phone"] == "Can't reach your phone. Check that it's on and nearby."
        and M.TEXT["first"] == "Open your phone first."
        and M.TEXT["couldnt"] == "Couldn't open it here."
        and M.TEXT["left_out"] == "Alerts open here needs Pocketside's app on your phone. "
                                   "Put it in with: pocketside setup app"
        and not any(hasattr(M, n) for n in ("UNLOCK", "NO_PHONE", "FIRST", "COULDNT", "LEFT_OUT", "ONE_PLACE")),
        sorted(k for k in vars(M) if k.isupper()))

# the rule itself
L.check("computer locked or unknown is no, whatever the phone says",
        M.verdict(True, False) == "no" and M.verdict(None, False) == "no" and M.verdict(True, True) == "no")
L.check("phone not locked is open", M.verdict(False, False) == "open")
L.check("phone locked or its lock unknown is card",
        M.verdict(False, True) == "card" and M.verdict(False, None) == "card")

cases = [
    ({"locked": False, "secure": True}, False, "locked False"),
    ({"locked": False, "secure": None}, False, "locked False, secure unknown"),
    ({"locked": True, "secure": False}, False, "a swipe-only lock counts as unlocked"),
    ({"locked": True, "secure": True}, True, "locked and secure"),
    ({"locked": None, "secure": None}, None, "both unknown"),
    ({"locked": None, "secure": True}, None, "locked unknown"),
    ({"locked": True, "secure": None}, True, "secure unknown with locked true"),
]
for phone, want, what in cases:
    o, svc = fresh()
    svc.link.phone = phone
    got = o.phone_locked()
    L.check(f"phone_locked: {what} -> {want}", got is want, got)

# the rule with the service's state
for locked, phone, want, what in [
        (False, {"locked": False, "secure": True}, "open", "unlocked computer and phone"),
        (False, {"locked": True, "secure": True}, "card", "unlocked computer, locked phone"),
        (False, {"locked": None, "secure": None}, "card", "unlocked computer, unknown phone lock"),
        (True, {"locked": False, "secure": True}, "no", "locked computer"),
        (None, {"locked": False, "secure": True}, "no", "unknown computer lock")]:
    o, svc = fresh()
    svc.locked_value, svc.link.phone = locked, phone
    got = asyncio.run(o.rule())
    L.check(f"rule: {what} -> {want}", got == want, got)

# strict check ok()
o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
got = asyncio.run(o.ok())
L.check("ok() is open only with the computer and phone both known unlocked", got == "open" and o.step == "opening", got)
o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.link.phone = {"locked": None, "secure": None}
got = asyncio.run(o.ok())
L.check("break: unknown phone lock is card and never open", got == "card", got)
o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.locked_value = None
got = asyncio.run(o.ok())
L.check("break: unknown computer lock is no and never open", got == "no", got)
o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.raise_locked = True
got = asyncio.run(o.ok())
L.check("a fault reading the computer lock is no, never open", got == "no", got)

# core may_app: a missing part, throwing ok, timeout or any answer but open is False
class Throwing(parts.Part):
    def __init__(self):
        self.svc = None

    async def ok(self):
        raise ValueError("made up")


class Answer(parts.Part):
    def __init__(self, said):
        self.svc, self.said = None, said

    async def ok(self):
        return self.said


def core_parts(part):
    p = parts.Parts.__new__(parts.Parts)
    p.all = {} if part is None else {"apps": part}
    p.faults = {}
    p.svc = SimpleNamespace(part=lambda name: p.all.get(name), publish=lambda: None)
    return p


L.check("break: a throwing ok() makes may_app False, never True",
        asyncio.run(core_parts(Throwing()).may_app()) is False)
L.check("a missing apps part makes may_app False", asyncio.run(core_parts(None).may_app()) is False)
for said in ("card", "no", None, "open!"):
    L.check(f"may_app for {said!r} is False", asyncio.run(core_parts(Answer(said)).may_app()) is False)
L.check("may_app for an explicit open is True", asyncio.run(core_parts(Answer("open")).may_app()) is True)

# gate: card with lock on leaves the gate to the lock option; without lock or unknown phone lock closes
o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.screen.app, svc.screen.want = o.wish, True
svc.link.phone = {"locked": True, "secure": True}
svc.parts.ready_list = ["lock"]
got = asyncio.run(o.gate("alert"))
L.check("gate on a locked phone with lock ready returns True so the lock card is shown next, with step card",
        got is True and o.step == "card" and o.wish is not None and not svc.alerts.popups, (got, o.step, svc.alerts.popups))

o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.screen.app, svc.screen.want = o.wish, True
svc.link.phone = {"locked": True, "secure": True}
svc.parts.ready_list = []
got = asyncio.run(o.gate("alert"))
L.check("gate on a locked phone with lock off closes and says Open your phone first.",
        got is False and o.wish is None and svc.alerts.popups
        and svc.alerts.popups[-1]["body"] == "Open your phone first.", (got, o.wish, svc.alerts.popups))
L.check("the pop-up offers Open on phone with alert open ID SEEN",
        svc.alerts.popups[-1]["buttons"] == [{"label": "Open on phone",
                                              "cmd": ["alert", "open", "test-boot:1", "1.c1"]}],
        svc.alerts.popups[-1]["buttons"])

o, svc = fresh()
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.screen.app, svc.screen.want = o.wish, True
svc.link.phone = {"locked": None, "secure": None}
svc.parts.ready_list = ["lock"]
old_wait = M.FACTS_WAIT
M.FACTS_WAIT = 0.08
got = asyncio.run(o.gate("alert"))
M.FACTS_WAIT = old_wait
L.check("gate with the phone's lock still unknown after 0.5 s closes with Open your phone first.",
        got is False and o.wish is None and svc.alerts.popups[-1]["body"] == "Open your phone first.",
        (got, o.wish, svc.alerts.popups))

o, svc = fresh()
svc.screen.app = {"id": "x", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.screen.want = True
got = asyncio.run(o.gate("click"))
L.check("gate with no wish closes without opening", got is False and o.wish is None, got)

o, svc = fresh()
got = asyncio.run(o.gate("click"))
L.check("gate when no app window is wanted lets the phone's window through", got is True, got)

o, svc = fresh()
svc.locked_value = True
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
svc.screen.app, svc.screen.want = o.wish, True
got = asyncio.run(o.gate("alert"))
L.check("gate on a locked computer closes with no pop-up", got is False and o.wish is None and not svc.alerts.popups,
        (got, o.wish, svc.alerts.popups))

# ready, open_command, state
o, svc = fresh()
L.check("both sides with apps: ready, open_command gives app open id seen",
        o.names() == ["apps"] and o.open_command("test-boot:1", "1.c1") == ["app", "open", "test-boot:1", "1.c1"],
        o.names())
L.check("open_command without seen omits it", o.open_command("test-boot:1", None) == ["app", "open", "test-boot:1"])
svc.link.can["app"] = frozenset()
L.check("app side without apps: not ready and no open_command", o.names() == [] and o.open_command("b:1", "1.c1") is None)
o, svc = fresh()
svc.alerts_setting = False
L.check("alerts left out: not ready and no open_command", o.names() == [] and o.open_command("b:1", "1.c1") is None)

o, svc = fresh()
L.check("state without a wish is null", o.state() == {"apps": None})
o.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 4}
o.step = "opening"
L.check("state has only state, id and n", o.state() == {"apps": {"state": "opening", "id": "test-boot:1", "n": 4}},
        o.state())
svc.locked_value = True
L.check("state is null while the computer is locked", o.state() == {"apps": None}, o.state())

# click and command
o, svc = fresh()
svc.locked_value = None
ok, text = o.command(["app", "open", "test-boot:1", "1.c1"], None)
L.check("app open on an unknown computer lock refuses with the locked sentence",
        not ok and text == "Unlock the computer first." and not svc.alerts.popups, (ok, text, svc.alerts.popups))

o, svc = fresh()
svc.link.bridge = None
ok, text = o.command(["app", "open", "test-boot:1", "1.c1"], None)
L.check("app open with no bridge refuses with Can't reach your phone. and a pop-up",
        not ok and text == "Can't reach your phone. Check that it's on and nearby."
        and svc.alerts.popups and svc.alerts.popups[-1]["body"] == text, (ok, text, svc.alerts.popups))

o, svc = fresh()
o.offered_test = lambda: False
o.offered = lambda: False
ok, text = o.command(["app", "open", "test-boot:1", "1.c1"], None)
L.check("an older phone part says the core update sentence and offers Open on phone",
        not ok and text == "Your phone's copy of Pocketside needs an update. Run pocketside update."
        and svc.alerts.popups[-1]["buttons"][0]["cmd"] == ["alert", "open", "test-boot:1", "1.c1"],
        (ok, text, svc.alerts.popups))

o, svc = fresh()
async def click_run():
    svc.loop = asyncio.get_running_loop()
    ok, text = o.command(["app", "open", "test-boot:1", "1.c1"], None)
    o.close()
    for t in list(svc.tasks):
        t.cancel()
    await asyncio.gather(*svc.tasks, return_exceptions=True)
    return ok, text
ok, text = asyncio.run(click_run())
L.check("a valid click is accepted and shows the app window",
        ok and text == "" and svc.screen.shown and svc.screen.shown[0]["id"] == "test-boot:1",
        (ok, text, svc.screen.shown, svc.alerts.popups))
L.finish()
