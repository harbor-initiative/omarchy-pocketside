# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The empty default hooks of a part, the fault of a hook logged once, and Parts helpers that ask one
part by name, with may_app calling ok() itself (3 s) and gate asking apps first."""
import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

WORK = Path(tempfile.mkdtemp(prefix="coreb-hooks-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402
import alerting  # noqa: E402

LOGGED = []
common.log = lambda form, *values: LOGGED.append((form, values))


def new_parts():
    p = parts.Parts.__new__(parts.Parts)
    p.all, p.faults = {}, {}
    p.svc = SimpleNamespace(part=lambda name: p.all.get(name), publish=lambda: None, locked=lambda: False)
    return p


class Default(parts.Part):
    def __init__(self):
        self.svc = None


base = Default()
L.check("a part without the new hooks changes nothing",
        base.covering() is False and base.open_command("b:1", "1.c") is None
        and base.dnd_changed(True) is None and base.dnd_changed(False) is None
        and base.stay_awake() is None)


class Bad(parts.Part):
    def __init__(self, order=None):
        self.svc = None
        self.order = order

    def covering(self):
        raise ValueError("covering")

    def open_command(self, alert, seen):
        raise ValueError("open_command")

    def dnd_changed(self, on):
        raise ValueError("dnd")

    async def gate(self, why):
        raise ValueError("gate")


p = new_parts()
p.all["bad"] = Bad()
before = len(LOGGED)
for _ in range(2):
    L.check("a hook that throws counts as its default: covering is False", p.covering() is False)
    L.check("a hook that throws counts as its default: open_command is None", p.open_command("b:1", "1.c") is None)
L.check("a throwing covering/open_command hook is logged once", len([x for x in LOGGED[before:] if x[0] == "part_fault"]) == 2,
        LOGGED[before:])
p.each("dnd_changed", True)
p.each("dnd_changed", False)
L.check("a throwing dnd_changed is caught and logged once, with no traceback",
        len([x for x in LOGGED[before:] if x[0] == "part_fault"]) == 3, LOGGED[before:])
L.check("gate with a failing part is allowed through", asyncio.run(p.gate("click")) is True)

# the alerting part takes both dnd_changed values without a traceback
fake = SimpleNamespace(locked=lambda: False, option=lambda name: False, setting=lambda key: True,
                       parts=SimpleNamespace(open_command=lambda alert, seen: None))
part = alerting.Part(fake)
part.dnd_changed(True)
part.dnd_changed(False)
q = new_parts()
q.all["alerting"] = part
L.check("the alerting part receives dnd_changed(True) and dnd_changed(False) and both return without a traceback",
        q.each("dnd_changed", True) == [None] and q.each("dnd_changed", False) == [None])


class Hooked(parts.Part):
    def __init__(self, cover=False, cmd=None):
        self.cover, self.cmd = cover, cmd
        self.svc = None

    def covering(self):
        return self.cover

    def open_command(self, alert, seen):
        return self.cmd(alert, seen) if self.cmd else None


p = new_parts()
p.all["a"] = Hooked()
p.all["b"] = Hooked(True, lambda alert, seen: ["app", "open", alert, seen])
L.check("covering is true when one part covers", p.covering() is True)
L.check("open_command returns the first command a part gives",
        p.open_command("b:1", "1.c") == ["app", "open", "b:1", "1.c"])


class Apps(parts.Part):
    def __init__(self, answer="open", fail=None, delay=0):
        self.svc = None
        self.answer, self.fail, self.delay = answer, fail, delay
        self.calls = []

    async def ok(self):
        self.calls.append("ok")
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise self.fail
        return self.answer

    def newer(self, wish):
        self.calls.append(("newer", wish))
        if self.fail == "newer":
            raise ValueError("newer")
        return {"next": wish}

    def refused(self, error):
        self.calls.append(("refused", error))
        if self.fail == "refused":
            raise ValueError("refused")

    def guard(self, writer):
        self.calls.append("guard")
        if self.fail == "guard":
            raise ValueError("guard")
        return ("guard", writer)


p = new_parts()
apps = Apps("open")
p.all["apps"] = apps
L.check("may_app is True only for 'open'", asyncio.run(p.may_app()) is True and apps.calls == ["ok"])
for answer in ("card", "no", None):
    p.all["apps"] = Apps(answer)
    L.check(f"may_app for {answer!r} is False", asyncio.run(p.may_app()) is False)
p.all["apps"] = Apps("open", fail=ValueError("made up"))
before = len(LOGGED)
L.check("may_app with a throwing ok() is False", asyncio.run(p.may_app()) is False)
L.check("may_app with a throwing ok() is logged once",
        len([x for x in LOGGED[before:] if x[0] == "part_fault" and x[1][:2] == ("apps", "ok")]) == 1, LOGGED[before:])
p.all.pop("apps")
p.faults.clear()
before = len(LOGGED)
L.check("may_app with a missing apps part is False", asyncio.run(p.may_app()) is False)
L.check("may_app with a missing apps part is logged once",
        len([x for x in LOGGED[before:] if x[0] == "part_fault"]) == 1, LOGGED[before:])
p.all["apps"] = Apps("open", delay=4)
started = time.monotonic()
L.check("may_app with ok() that waits over 3 s is False", asyncio.run(p.may_app()) is False)
took = time.monotonic() - started
L.check("may_app waits about 3 s and no longer", 2.8 <= took < 4.5, round(took, 2))

p = new_parts()
apps = Apps()
p.all["apps"] = apps
w = object()
L.check("app_newer asks apps.newer", p.app_newer({"n": 1}) == {"next": {"n": 1}})
p.app_refused("call")
L.check("app_refused asks apps.refused",
        ("refused", "call") in apps.calls)
L.check("app_guard asks apps.guard", p.app_guard(w) == ("guard", w))
p.all.pop("apps")
L.check("missing apps gives None/nothing for the other helpers",
        p.app_newer({}) is None and p.app_guard(w) is None and p.app_refused("x") is None)
bad = Apps(fail="newer")
p.all["apps"] = bad
L.check("a fault in app_newer gives None", p.app_newer({}) is None)
bad.fail = "guard"
L.check("a fault in app_guard gives None", p.app_guard(w) is None)
bad.fail = "refused"
p.app_refused("x")
L.check("a fault in app_refused is caught", True)


class Kit(parts.Part):
    def __init__(self, apk=True, log=True, door=True, local=True, fail=False):
        self.svc = None
        self.apk_answer, self.log_answer, self.door_answer, self.local_answer, self.fail = apk, log, door, local, fail
        self.calls = []

    def apk(self, path):
        self.calls.append(("apk", path))
        if self.fail == "apk":
            raise ValueError("apk")
        return self.apk_answer

    async def applog(self, args, reader, writer):
        self.calls.append(("applog", args))
        if self.fail == "applog":
            raise ValueError("applog")
        return self.log_answer

    async def door(self, port, reader, writer):
        self.calls.append(("door", port))
        if self.fail == "door":
            raise ValueError("door")
        return self.door_answer

    def send_local(self, text, front):
        self.calls.append(("send_local", text, front))
        if self.fail == "send_local":
            raise ValueError("send_local")
        return self.local_answer


p = new_parts()
kit = Kit(apk=True, log=True, door=True, local=(True, "sent"))
p.all["kit"] = kit
r, w = object(), object()
L.check("apk asks kit.apk and returns its True", p.apk("/tmp/a.apk") is True)
L.check("applog asks kit.applog and returns its bool", asyncio.run(p.applog(["pkg"], r, w)) is True)
L.check("door asks kit.door and returns its bool", asyncio.run(p.door(1024, r, w)) is True)
L.check("send_local asks kit.send_local(text, front)", p.send_local("http://localhost:80/", True) == (True, "sent"))
L.check("the calls reach the kit part under its method names",
        kit.calls == [("apk", "/tmp/a.apk"), ("applog", ["pkg"]), ("door", 1024),
                      ("send_local", "http://localhost:80/", True)], kit.calls)
p.all.pop("kit")
L.check("missing kit gives the defaults",
        p.apk("/tmp/a.apk") is False and asyncio.run(p.applog([], r, w)) is False
        and asyncio.run(p.door(1024, r, w)) is False and p.send_local("x", False) is None)
bad = Kit(fail="apk")
p.all["kit"] = bad
L.check("a fault in apk gives False", p.apk("/tmp/a.apk") is False)
bad.fail = "applog"
L.check("a fault in applog gives False", asyncio.run(p.applog([], r, w)) is False)
bad.fail = "door"
L.check("a fault in door gives False", asyncio.run(p.door(1024, r, w)) is False)
bad.fail = "send_local"
L.check("a fault in send_local gives None", p.send_local("x", False) is None)


class Gate(parts.Part):
    def __init__(self, name, order, answer=True):
        self.name, self.order, self.answer = name, order, answer

    async def gate(self, why):
        self.order.append(self.name)
        return self.answer


order = []
p = new_parts()
p.all["lock"] = Gate("lock", order)
p.all["apps"] = Gate("apps", order)
asyncio.run(p.gate("click"))
L.check("gate asks apps before lock when both are loaded", order == ["apps", "lock"], order)
order.clear()
p.all["apps"] = Gate("apps", order, False)
L.check("gate stops when apps refuses and asks no lock card", asyncio.run(p.gate("click")) is False and order == ["apps"], order)
L.finish()
