#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option's gate and hooks without the service: an older phone part or no `lock` in can lets the window
through; a locked secure phone shows the card and holds the picture; a swipe-only lock is no lock; an unlocked phone
opens the picture; covering, stay_awake and the locked-computer masking of said hold."""
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

folder = L.SRC / "options" / "lock"
cls = parts.load_file("option_lock_gate", folder / "__init__.py", "Option", folder)


class Screen:
    def __init__(self):
        self.want = True
        self.why = "click"
        self.phase = "opening"
        self.app = None
        self.error = None
        self.reasked = 0

    def reask(self):
        self.reasked += 1


class Link:
    def __init__(self, svc):
        self.svc = svc
        self.bridge = object()
        self.can = {"bridge": frozenset()}
        self.requests = []

    async def request(self, do, **kw):
        self.requests.append((do, kw))
        if do == "lock-info":
            return {"ok": True, "locked": True, "awake": True, "kind": "pin", "why": None, "wait": 0, "left": 4}
        if do == "lock-page":
            return {"ok": True, "page": True}
        if do == "unlock":
            return {"ok": True}
        if do == "sleep":
            return {"ok": True}
        return None


class Svc:
    def __init__(self):
        self.screen = Screen()
        self.link = Link(self)
        self.locked_state = False
        self.tasks = []
        self.published = 0

    def part(self, name):
        return self.screen if name == "screen" else None

    def locked(self):
        return self.locked_state

    def spawn(self, coro):
        task = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(task)
        return task

    def publish(self):
        self.published += 1


async def sleep_task():
    await asyncio.sleep(0)


async def main():
    # no lock in can (older phone part): gate lets the picture through
    svc = Svc()
    part = cls(svc)
    svc.screen.want = True
    L.check("without lock in can the gate allows the window and shows no card",
            await part.gate("click") is True and part.state() == {"lock": None}
            and part.covering() is False, part.state())

    # locked and secure: card asks, gate holds, lock-page is asked for
    svc = Svc()
    svc.link.can["bridge"] = frozenset({"lock"})
    part = cls(svc)
    await sleep_task()
    L.check("locked and secure: the gate refuses and the card asks",
            await part.gate("click") is False and part.covering() is True
            and part.state()["lock"]["card"] == "ask",
            (part.state(), [r[0] for r in svc.link.requests]))
    await asyncio.sleep(0.1)
    L.check("lock-info and lock-page were asked when the card came up",
            [r[0] for r in svc.link.requests].count("lock-info") >= 1
            and [r[0] for r in svc.link.requests].count("lock-page") == 1,
            [r[0] for r in svc.link.requests])
    L.check("covering is true while the card stands", part.covering() is True)
    L.check("the state holds kind and left from lock-info", part.state()["lock"]["kind"] == "pin"
            and part.state()["lock"]["left"] == 4, part.state())

    # phone unlocked by hand: the picture comes by itself
    svc.screen.reasked = 0
    part.message("bridge", {"type": "lock-seen", "locked": False, "awake": True, "secure": True})
    L.check("an unlocked phone lets the picture come and asks the window to go again",
            part.state()["lock"]["card"] == "opening" and svc.screen.reasked == 1
            and await part.gate("click") is True, (part.state(), svc.screen.reasked))
    part.pictured()
    await asyncio.sleep(0.5)
    L.check("after the first frame the card goes", part.state()["lock"]["card"] is None, part.state())

    # swipe-only: counts as unlocked, no card and no lock-page
    svc = Svc()
    svc.link.can["bridge"] = frozenset({"lock"})
    part = cls(svc)
    part.message("bridge", {"type": "lock-seen", "locked": True, "awake": True, "secure": False})
    L.check("a swipe-only lock is no lock: gate passes with no card and no lock-page",
            await part.gate("click") is True and part.state()["lock"]["card"] is None
            and not svc.link.requests, (part.state(), svc.link.requests))

    # stay_awake forgets the woken connection; locked computer masks said
    svc = Svc()
    svc.link.can["bridge"] = frozenset({"lock"})
    part = cls(svc)
    part.woke = svc.link.bridge
    part.stay_awake()
    L.check("stay_awake forgets that we woke the phone", part.woke is None)
    svc.locked_state = True
    part.card = "ask"
    ok, text = part.command(["unlock"], "1234")
    L.check("unlock while locked says Unlock this computer first and sends nothing",
            ok is False and text == "Unlock this computer first." and not svc.link.requests, (ok, text))
    part.refuse("That isn't a PIN.")
    st = part.state()["lock"]
    L.check("while the computer is locked the state's said is null", st["said"] is None, st)
    part.said = {"n": 9, "text": "Stale refusal text"}
    st = part.state()["lock"]
    L.check("a refusal already in the part is masked from the state while the computer is locked",
            st["said"] is None and "Stale refusal text" not in json.dumps(st), st)
    svc.locked_state = False
    part.refuse("That isn't a PIN.")
    st = part.state()["lock"]
    L.check("unlocked, a refusal goes into the state with a count and text",
            isinstance(st["said"], dict) and st["said"]["n"] == 1 and st["said"]["text"] == "That isn't a PIN.", st)
    L.check("the lock state holds no name or PIN", "Example phone" not in json.dumps(st) and "1234" not in json.dumps(st),
            st)


asyncio.run(main())
L.finish()
