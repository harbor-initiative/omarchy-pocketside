# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Show_phone and open_on_phone leave an app window first; show_phone checks the computer's lock again after
the wait; may_tell checks lock, Do Not Disturb/full screen and pause; quiet_changed passes dnd_changed only when
Do Not Disturb itself changes, once at the start too."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-may-tell-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import alerting  # noqa: E402


class FakeScreen:
    def __init__(self, events, on_leave=None):
        self.want, self.phase, self.why = False, "closed", "click"
        self.events, self.on_leave = events, on_leave

    async def leave_app(self):
        self.events.append("leave_app")
        if self.on_leave is not None:
            self.on_leave()


class FakeParts:
    def __init__(self, events):
        self.events = events

    def each(self, hook, *args):
        self.events.append((hook, args))
        return [None]

    def open_command(self, alert, seen):
        return None


class FakeLink:
    def __init__(self, events):
        self.events = events
        self.can = {"bridge": frozenset(), "app": frozenset()}
        self.requests = []

    async def request(self, verb, **kw):
        self.events.append(verb)
        self.requests.append((verb, kw))
        return {"ok": True}


class Svc:
    def __init__(self, locked=False):
        self.events = []
        self.lock_state = locked
        self.screen = FakeScreen(self.events)
        self.parts = FakeParts(self.events)
        self.link = FakeLink(self.events)
        self.tasks = []
        self.do_calls = []
        self.tells = []

    def locked(self):
        return self.lock_state

    def option(self, name):
        return False

    def setting(self, key):
        return True if key == "alerts" else None

    def part(self, name):
        return self.screen if name == "screen" else None

    def spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self.tasks.append(t)
        return t

    def publish(self):
        pass

    def tell(self, text, pressed=False):
        self.tells.append((text, pressed))

    def do(self, cmd):
        self.do_calls.append(cmd)
        self.screen.want = True
        return True, ""


async def show_case(lock_after):
    svc = Svc(False)
    locked_to = {"value": lock_after}

    def after_leave():
        svc.lock_state = locked_to["value"]
    svc.screen.on_leave = after_leave
    part = alerting.Part(svc)
    await part.show_phone(False)
    return svc


svc = asyncio.run(show_case(True))
L.check("show_phone leaves the app first and finds the computer locked: no window and no toggle",
        svc.events == ["leave_app"] and svc.do_calls == [], (svc.events, svc.do_calls))
L.check("locked during the wait: no window is opened", svc.screen.want is False, svc.screen.want)

svc = asyncio.run(show_case(None))
L.check("unknown lock after the wait also means no window", svc.do_calls == [] and svc.screen.want is False,
        (svc.do_calls, svc.screen.want))

svc = asyncio.run(show_case(False))
L.check("the computer stays unlocked: leave_app runs first, then screen toggle opens the phone's window",
        svc.events == ["leave_app"] and svc.do_calls == [["screen", "toggle"]],
        (svc.events, svc.do_calls))
L.check("show_phone sets the window's why to alert", svc.screen.why == "alert", svc.screen.why)


async def open_case(lock_after):
    svc = Svc(False)
    svc.screen.on_leave = lambda: setattr(svc, "lock_state", lock_after) if lock_after is not False else None
    part = alerting.Part(svc)
    fut = asyncio.get_running_loop().create_future()
    fut.set_result(None)
    part.opens["r1"] = fut
    await part.open_on_phone({"id": "r1", "do": "open"})
    return svc


svc = asyncio.run(open_case(False))
verbs = [v for v in svc.events if isinstance(v, str) and v in ("leave_app", "open-window", "close-window")]
L.check("open_on_phone leaves the app window before it asks the phone to open the chat",
        verbs and verbs[0] == "leave_app" and "open-window" in verbs and verbs.index("leave_app") < verbs.index("open-window"),
        verbs)
svc = asyncio.run(open_case(True))
L.check("open_on_phone does not open the chat when the computer locks during the wait",
        "open-window" not in [v for v in svc.events if isinstance(v, str)], svc.events)


svc = Svc(False)
part = alerting.Part(svc)
part.quiet.dnd, part.quiet.outputs, part.quiet.focused = False, {}, None
part.model.paused_until = None
L.check("may_tell is true when unlocked, not quiet and not paused", part.may_tell() is True, part.may_tell())
svc.lock_state = True
L.check("may_tell is false when locked", part.may_tell() is False)
svc.lock_state = None
L.check("may_tell is false when the lock is unknown", part.may_tell() is False)
svc.lock_state = False
part.quiet.dnd = True
L.check("may_tell is false in Do Not Disturb", part.may_tell() is False)
part.quiet.dnd = False
part.quiet.outputs, part.quiet.focused = {"DP-1": True}, "DP-1"
L.check("may_tell is false over a full screen", part.may_tell() is False)
part.quiet.outputs, part.quiet.focused = {}, None
part.model.paused_until = 123
L.check("may_tell is false while alerts are paused", part.may_tell() is False)
part.model.paused_until = "resume"
L.check("may_tell is false while alerts are paused for good", part.may_tell() is False)

svc = Svc(False)
part = alerting.Part(svc)
part.quiet.dnd, part.quiet.outputs, part.quiet.focused = False, {}, None
part.dnd_passed = None
svc.events.clear()
part.quiet_changed()
dnd_calls = [e for e in svc.events if isinstance(e, tuple) and e[0] == "dnd_changed"]
L.check("the first quiet_changed calls dnd_changed(False) once when the watch starts",
        dnd_calls == [("dnd_changed", (False,))], dnd_calls)
svc.events.clear()
part.quiet_changed()
L.check("an unchanged Do Not Disturb calls no dnd_changed again",
        not [e for e in svc.events if isinstance(e, tuple) and e[0] == "dnd_changed"], svc.events)
svc.events.clear()
part.quiet.outputs, part.quiet.focused = {"DP-1": True}, "DP-1"
part.quiet_changed()
L.check("a full-screen change calls no dnd_changed", part.model.quiet is True
        and not [e for e in svc.events if isinstance(e, tuple) and e[0] == "dnd_changed"], svc.events)
svc.events.clear()
part.quiet.dnd = True
part.quiet_changed()
L.check("Do Not Disturb going on calls dnd_changed(True)",
        [e for e in svc.events if isinstance(e, tuple) and e[0] == "dnd_changed"] == [("dnd_changed", (True,))],
        svc.events)
svc.events.clear()
part.quiet.dnd = False
part.quiet_changed()
L.check("Do Not Disturb going off calls dnd_changed(False)",
        [e for e in svc.events if isinstance(e, tuple) and e[0] == "dnd_changed"] == [("dnd_changed", (False,))],
        svc.events)
L.check("dnd_changed(True) and dnd_changed(False) on the alerting part return without a traceback",
        part.dnd_changed(True) is None and part.dnd_changed(False) is None)
L.finish()
