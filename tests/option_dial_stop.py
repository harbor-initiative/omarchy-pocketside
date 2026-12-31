#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial option stopped: a service restart drops the question (a late press says "That has run out. Send it
again." and no number reaches the bridge); switching the option off while a question is up and stopping the service
while a press waits leave no question that answers later; and Option.stop clears the question, its timer and a waiting
press at once."""
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SCREEN = '''import asyncio
import os
from pathlib import Path
import parts

FAKE = Path(os.environ.get("FAKE_DIR", "."))


class Part(parts.Part):
    def __init__(self, svc):
        self.svc = svc

    def names(self):
        return ["screen", "sound"]

    def state(self):
        opened = (FAKE / "screen_open").exists()
        return {"screen": {"state": "open" if opened else "closed", "error": None, "ratio": None, "corner": None},
                "sound": True}

    async def leave_app(self):
        await asyncio.sleep(0)

    def start(self):
        pass

    async def stop(self):
        pass
'''

LATE = "That has run out. Send it again."


class Phone(L.Peer):
    def __init__(self, box, can=None, **kw):
        super().__init__(box, **kw)
        self.can = list(can or ["screen", "dial"])
        self.delay = 0.0
        self.dials = []

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["can"] = self.can
            return r
        if do == "dial":
            if self.delay:
                time.sleep(self.delay)
            self.dials.append(m)
            return {"re": m["id"], "ok": True, "locked": False}
        return super().answer(m)


def connect(box, **kw):
    p = Phone(box, **kw).dial()
    if not box.wait_state(lambda s: s["phone"]["bridge"] and s["phone"]["name"] == "Example phone", 8):
        raise AssertionError("the bridge did not connect")
    return p


def rows(box):
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def ask(box, number):
    r = box.cli("dial", "number", text=f"tel:{number}\n")
    row = L.until(5, lambda: next((x for x in reversed(rows(box)) if x["body"] == f"Call {number} on your phone?"), None))
    if r.returncode != 0 or not row:
        raise AssertionError((r.returncode, r.stdout, rows(box)[-2:]))
    argv = next(a[1][1:] for a in row["actions"] if a[0] == "Open dialler")
    return argv


def restart(box, dial):
    box.stop()
    conf = box.config / "settings.json"
    data = json.loads(conf.read_text())
    data.setdefault("on", {})["dial"] = dial
    conf.write_text(json.dumps(data))
    box.start()
    box.cli("locked", "no")
    return box.wait_state(lambda s: s.get("ready") is not None, 8)


box = L.Box(settings={"on": {"dial": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py")})
binp = box.dir / "dialbin"
binp.mkdir()
(binp / "xdg-mime").symlink_to(HERE / "_stand_xdg.py")
box.env["PATH"] = f"{binp}:{box.env['PATH']}"
(box.dir / "screen_stand.py").write_text(SCREEN)
box.stand_ins["screen"] = str(box.dir / "screen_stand.py")
box.start()
try:
    box.cli("locked", "no")
    p = connect(box)

    # 1. service restarts with the question up: the old question is gone; a late press says run out, nothing is sent
    argv = ask(box, "5550100")
    mark = len(rows(box))
    restart(box, True)
    p2 = connect(box)
    r = box.cli(*argv)
    L.check("after a service restart a late press says run out and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LATE and p2.dials == [], (r.returncode, r.stdout, p2.dials))
    L.check("the restarted service shows no question and makes no new dial",
            not any("Call 5550100" in x["body"] for x in rows(box)[mark:]), rows(box)[mark:])

    # 1b. a new question after the restart has another id: the old card's button is still refused, the new one works
    argv_new = ask(box, "5550101")
    r = box.cli(*argv)
    L.check("an old question's button after a restart is refused even while a new question waits",
            r.returncode == 1 and r.stdout.strip() == LATE and p2.dials == [], (r.returncode, r.stdout, p2.dials))
    r = box.cli(*argv_new)
    L.until(5, lambda: len(p2.dials) == 1)
    L.check("the new question's own button still sends its number",
            r.returncode == 0 and len(p2.dials) == 1 and p2.dials[0].get("number") == "5550101",
            (r.returncode, p2.dials))

    # 2. option switched off while a question is up: after the restart the command is gone and no question answers
    argv2 = ask(box, "5550111")
    r = box.cli("option", "dial", "off")
    L.check("switching dial off is accepted and asks for a restart",
            r.returncode == 0 and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("the setting is written off",
            json.loads((box.config / "settings.json").read_text())["on"]["dial"] is False)
    restart(box, False)
    r = box.cli(*argv2)
    L.check("with dial off after the restart, its late button is not understood and sends nothing",
            r.returncode == 1 and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))

    # 3. service stopped while a press waits on the bridge: no ready card and no question survives the restart
    restart(box, True)
    p3 = connect(box)
    p3.delay = 1.0
    argv3 = ask(box, "5550122")
    r = box.cli(*argv3)
    L.until(5, lambda: any(m.get("do") == "dial" and m.get("number") == "5550122" for m in p3.seen))
    before = len(rows(box))
    box.stop()
    time.sleep(1.2)                              # the delayed bridge answer would have arrived by now
    L.check("stopped during a press: no ready card comes after the service is gone",
            not any("5550122" in x["body"] for x in rows(box)[before:]), rows(box)[before:])
    restart(box, True)
    p4 = connect(box)
    box.cli("locked", "no")
    r = box.cli(*argv3)
    L.check("after stopping during a press, its old button says run out and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LATE and p4.dials == [], (r.returncode, r.stdout, p4.dials))
finally:
    box.close()

# 4. Option.stop directly: the question, its timer and a waiting press end; a later yes is late and starts nothing
sys.path.insert(0, str(L.SRC / "service"))
import parts  # noqa: E402
folder = L.SRC / "options" / "dial"
parts.load_file("option_dial_stopcheck", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_dial_stopcheck"]


class FakeAlerts:
    def __init__(self):
        self.cards = []

    def popup(self, key, body, buttons, app_name=None):
        self.cards.append((key, body, buttons, app_name))


class FakeSvc:
    def __init__(self):
        self.alerts = FakeAlerts()
        self.loud = lambda: None

        class Link:
            can = {"bridge": frozenset({"dial"})}

            def connected(self):
                return True

        self.link = Link()
        self.spawned = 0

    def locked(self):
        return False

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def spawn(self, coro):
        self.spawned += 1
        return asyncio.get_running_loop().create_task(coro)


async def stops():
    svc = FakeSvc()
    part = mod.Option(svc)
    ok, text = part.command(["dial", "number"], "5550133")
    n = str(part.question["n"])
    waiting = asyncio.get_running_loop().create_task(asyncio.sleep(10))
    part.task = waiting
    await part.stop()
    stopped = (part.question is None, part.timer is None, part.task is None, waiting.cancelled())
    ok2, text2 = part.command(["dial", "yes", n], None)
    await asyncio.sleep(0.1)
    return ok, text, stopped, ok2, text2, svc.spawned, svc.alerts.cards


res = asyncio.run(stops())
L.check("Option.stop clears the question and cancels a waiting press",
        res[0] is True and res[2] == (True, True, True, True), res)
L.check("after Option.stop, an old yes says run out and starts no task",
        res[3] is False and res[4] == LATE and res[5] == 0, res)
L.finish()
