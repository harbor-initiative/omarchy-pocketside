#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The judge option's computer side: readiness, state under one key, the mark carrier on alert rows, filtering,
marks, clear, lock, stop, busy retry, phone refusals, a half answer, memory unknown, the model need and the older
dex; then direct checks of held/silenced/answered filters, timeout, link loss and a late answer. The option never
sends an alert command and never puts alert words in its state or log."""
import asyncio
import json
import math
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
from _alerts_key import with_key  # noqa: E402
import parts  # noqa: E402

MODEL_TEXT = "The model isn't on your phone. Run: pocketside model put"
OLD_TEXT = "Your phone's copy of Pocketside needs an update. Run pocketside update."
TEXTS = {
    "busy": "It's still looking.",
    "missing": MODEL_TEXT,
    "call": "Not during a call.",
    "warm": "Your phone is too warm for this. Try again in a while.",
    "low": "Your phone's battery is too low for this.",
    "saver": "Your phone is saving battery.",
    "memory": "Your phone doesn't have enough memory for this.",
}


def judge_answer(n, marked=(1,), memory=None):
    lines = [f"{i} {'asks' if i in marked else 'ad'}" for i in range(1, n + 1)]
    content = "\n".join(lines)
    probs = []
    for i in range(1, n + 1):
        if i > 1:
            probs.append(["\n", []])
        probs += [[str(i), []], [" ", []],
                  ["asks" if i in marked else "ad",
                   [["asks", 0.0 if i in marked else -3.0], ["ad", -3.0 if i in marked else 0.0]]]]
    out = {"ok": True, "content": content, "probs": probs}
    if memory is not None:
        out["memory"] = memory
    return out


def rows_of(s):
    return {a.get("text"): a for a in (s or {}).get("alerts", [])}


class Bridge(L.Peer):
    """The phone's helper: answers hello with a chosen can/failed, judge with a chosen answer, and judge-stop."""

    def __init__(self, box, can=("judge",), failed=(), mode="ok", **kw):
        super().__init__(box, who="bridge", **kw)
        self.can = list(can)
        self.failed = list(failed)
        self.mode = mode
        self.judges = []
        self.stops = []
        self.pending = {}
        self.handler = None
        self.busy_once = False

    def reply_judge(self, rid, answer):
        self.send({"re": rid, **answer})

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            return {"re": m["id"], "ok": True, "name": "Example phone", "model": "Example 1", "sdk": 37,
                    "width": 1080, "height": 2340, "corner": None, "dialer": None, "can": list(self.can),
                    "failed": list(self.failed), "battery": 80, "charging": False, "net": "wifi",
                    "sound": False, "zone": "Europe/Example"}
        if do == "judge-stop":
            self.stops.append(m["id"])
            return {"re": m["id"], "ok": True}
        if do == "judge":
            body = m.get("body")
            self.judges.append(body)
            if self.mode == "hold":
                self.pending[m["id"]] = body
                return None
            if self.mode == "busy_once":
                if not self.busy_once:
                    self.busy_once = True
                    return {"re": m["id"], "ok": False, "error": "busy"}
                return {"re": m["id"], **self.judge_answer(body)}
            if self.mode in TEXTS:
                return {"re": m["id"], "ok": False, "error": self.mode}
            if self.mode == "half":
                return {"re": m["id"], "ok": True, "content": "1 asks", "probs": [["1", []]]}
            if self.mode == "memory_unknown":
                return {"re": m["id"], **self.judge_answer(body, memory="unknown")}
            return {"re": m["id"], **self.judge_answer(body)}
        return super().answer(m)

    def judge_answer(self, body, marked=(1,), memory=None):
        text = json.loads(body)["prompt"]
        part = text.rsplit("\nNow: ", 1)[1].split("<turn|>", 1)[0]
        n = sum(1 for line in part.splitlines() if line.startswith("["))
        return judge_answer(n, marked, memory)


def alert(n, title, text, when=None, **more):
    m = {"type": "alert", "n": n, "pkg": "com.example.chat", "app": "Chat", "title": title, "text": text,
         "when": when if when is not None else 1_800_000_000 + n, "ver": 1, "clear": True, "reply": False,
         "open": False, **more}
    return with_key(m)


def start(box, bridge_kw=None):
    box.command(["locked", "no"])
    app = L.Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})
    bridge = Bridge(box, **(bridge_kw or {})).dial()
    return app, bridge


def wait_judge(box, pred, limit=8):
    s = box.wait_state(lambda s: s.get("judge") is not None and pred(s["judge"]), limit)
    return s["judge"] if s else None


# ---------- direct checks of the option with a small fake service

class FakeLink:
    def __init__(self):
        self.bridge = object()
        self.can = {"bridge": frozenset({"judge"})}
        self.failed = []
        self.needs = None
        self.requests = []
        self.answers = []
        self.futures = []

    async def request(self, do, limit=None, **kw):
        self.requests.append((do, kw))
        if do == "judge-stop":
            return {"ok": True}
        if self.answers:
            nxt = self.answers.pop(0)
            if callable(nxt):
                return await nxt()
            return nxt
        fut = asyncio.get_running_loop().create_future()
        self.futures.append(fut)
        return await fut


class FakeModel:
    def __init__(self, items):
        self.items = {a["id"]: a for a in items}
        self.silenced = {}
        self.locked = False


class FakeAlerting:
    def __init__(self, model):
        self.model = model


class FakeSvc:
    def __init__(self, lock=False):
        self.link = FakeLink()
        self.lock = lock
        self.published = 0
        self.tasks = []
        self.alerting = FakeAlerting(FakeModel([]))

    def part(self, name):
        return self.alerting if name == "alerting" else None

    def locked(self):
        return self.lock

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(t)
        return t

    def publish(self):
        self.published += 1


def item(n, **kw):
    a = {"id": f"boot:{n}", "n": n, "pkg": "com.example.chat", "app": "Chat", "title": f"Title {n}",
         "text": f"Text {n}", "when": 1_800_000_000 + n, "came": 1_800_000_000, "code": False, "call": False,
         "ongoing": False, "own": False, "held": None, "status": None, "app_name": "Chat"}
    a.update(kw)
    return a


folder = HERE.parent / "options" / "judge"
parts.load_file("option_judge_service_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_judge_service_check"]


async def direct():
    svc = FakeSvc()
    svc.alerting.model = FakeModel([
        item(1),
        item(2, code=True, title="Code"),
        item(3, call=True),
        item(4, ongoing=True),
        item(5, own=True),
        item(6, held=10),
        item(7, pkg="com.example.silenced"),
        item(8, status="sending"),
        item(9, status="sent"),
        item(10, title="", text=""),
        item(11),
    ])
    svc.alerting.model.silenced = {"com.example.silenced": "Silenced"}
    o = mod.Option(svc)
    L.check("at rest the option starts nothing", svc.tasks == [], len(svc.tasks))
    L.check("names and need with judge able", o.names() == ["judge"] and o.need() is None)
    L.check("state has one judge key with all fields",
            set(o.state()["judge"]) == {"state", "can", "n", "marked", "more", "at", "text"}
            and o.state()["judge"]["can"] == 2, o.state())
    picked, more = o.pick(time.time())
    L.check("pick keeps only ordinary alerts, newest first, and drops the filtered ones",
            [a["n"] for a, _ in picked] == [11, 1] and more is False, [a["n"] for a, _ in picked])

    # model missing and older dex are told apart
    svc.link.can["bridge"] = frozenset()
    L.check("need with model missing is judge_model",
            o.need() == {"code": "judge_model", "text": MODEL_TEXT, "action": "setup", "label": "Set up"}
            and o.names() == [] and o.state() == {"judge": None}, (o.need(), o.names(), o.state()))
    L.check("judge with model missing says the model sentence", o.press() == (False, MODEL_TEXT), o.press())
    svc.link.failed = ["judge"]
    L.check("need with a failed dex is phone_old",
            o.need() == {"code": "phone_old", "text": OLD_TEXT, "action": "update", "label": "Update"} and o.names() == [],
            o.need())
    L.check("judge with a failed dex says the core phone_old sentence", o.press() == (False, OLD_TEXT))
    svc.link.failed = []
    svc.link.can["bridge"] = frozenset({"judge"})
    L.check("need with judge able is none", o.need() is None)

    # marks: same three share a mark, a changed word loses it, locked has none
    o.marks = {o.mark_of("com.example.chat", "Title 1", "Text 1")}
    L.check("mark_alert marks a matching alert and its twin, not another",
            o.mark_alert(item(1)) and o.mark_alert(item(99, title="Title 1", text="Text 1"))
            and not o.mark_alert(item(1, text="changed"))
            and not o.mark_alert(None) and not o.mark_alert({"pkg": 1}))
    svc.lock = True
    L.check("mark_alert never marks while locked", o.mark_alert(item(1)) is False)
    L.check("state while locked is all zeroes",
            o.state()["judge"] == {"state": None, "can": 0, "n": 0, "marked": 0, "more": False, "at": 0, "text": None},
            o.state())
    svc.lock = False
    L.check("marks are gone after a lock", o.mark_alert(item(1)) is False)

    # nothing to look at
    svc.alerting.model = FakeModel([item(2, code=True)])
    o.seen = None
    L.check("judge with nothing left says nothing to look at",
            o.press() == (False, "Nothing here to look at.") and svc.link.requests == [])
    svc.alerting.model = FakeModel([item(1), item(11)])

    # a look that times out tells the phone to stop and logs timeout
    old_wait, mod.WAIT = mod.WAIT, 0.05
    svc.link.answers = [lambda: asyncio.sleep(1)]
    async def timeout_answer():
        await asyncio.sleep(0.01)
        return None
    svc.link.answers = [timeout_answer]
    L.check("press starts a look", o.press() == (True, ""))
    await asyncio.sleep(0.2)
    L.check("a look without an answer fails with the sentence and sends judge-stop",
            o.state()["judge"]["state"] == "failed" and o.state()["judge"]["text"] == "That didn't work. Try again."
            and any(d == "judge-stop" for d, _ in svc.link.requests), (o.state(), svc.link.requests))
    mod.WAIT = old_wait

    # busy retry: one busy answer is asked again, then the answer counts
    mod.BUSY_WAIT = 0.01
    svc.link.requests.clear()
    svc.link.answers = [{"ok": False, "error": "busy"}, lambda: asyncio.sleep(0, {"ok": True, "content": "1 asks\n2 ad",
                        "probs": [["1", []], [" ", []], ["asks", [["asks", 0.0], ["ad", -9.0]]], ["\n", []],
                                  ["2", []], [" ", []], ["ad", [["ad", 0.0], ["asks", -9.0]]]]})]
    L.check("press before busy retry starts", o.press() == (True, ""))
    await asyncio.sleep(0.2)
    L.check("a busy answer is asked again and the second answer marks",
            sum(1 for d, _ in svc.link.requests if d == "judge") == 2
            and o.state()["judge"]["state"] == "done" and o.state()["judge"]["marked"] == 1,
            (svc.link.requests, o.state()))

    # stopped look: a late answer is not applied, and clear only when not looking
    svc.link.requests.clear()
    svc.link.answers = []
    L.check("press starts a held look", o.press() == (True, ""))
    await asyncio.sleep(0.05)
    L.check("judge clear while looking says it's still looking", o.clear() == (False, "It's still looking."))
    ended = o.stop_look()
    await asyncio.sleep(0.02)
    L.check("judge stop ends the look and sends judge-stop",
            ended == (True, "") and any(d == "judge-stop" for d, _ in svc.link.requests)
            and o.state()["judge"]["state"] is None, (o.state(), svc.link.requests))
    for fut in svc.link.futures:
        if not fut.done():
            fut.set_result({"ok": True, "content": "1 asks\n2 ad",
                            "probs": [["1", []], [" ", []], ["asks", [["asks", 0.0], ["ad", -9.0]]], ["\n", []],
                                      ["2", []], [" ", []], ["ad", [["ad", 0.0], ["asks", -9.0]]]]})
    await asyncio.sleep(0.1)
    L.check("a stopped look's late answer applies no mark", o.state()["judge"]["marked"] == 0
            and o.marks == set(), (o.state(), o.marks))

    # failure text goes after FAILED_LIFE and one publish clears it at that moment
    old_life, mod.FAILED_LIFE = mod.FAILED_LIFE, 0.05
    before_publish = svc.published
    o.look = {"n": 1, "at": 1, "began": 0.0, "more": False, "keys": []}
    o.end("That didn't work. Try again.", "failed")
    L.check("a failure sets its text and starts a clear timer",
            o.state()["judge"]["state"] == "failed" and o.state()["judge"]["text"] == "That didn't work. Try again.")
    await asyncio.sleep(0.15)
    L.check("a failure clears itself by a publish after FAILED_LIFE without another state read",
            o.failed is None and o.state()["judge"]["state"] is None and o.state()["judge"]["text"] is None
            and svc.published > before_publish, (o.failed, svc.published, before_publish))
    mod.FAILED_LIFE = old_life
    o.failed = ("That didn't work. Try again.", time.monotonic() - mod.FAILED_LIFE - 1)
    L.check("a failure's stale text is hidden on the next state read", o.state()["judge"]["text"] is None
            and o.state()["judge"]["state"] is None)

    # stop() clears marks and asks the phone to stop a look that runs
    svc.link.requests.clear()
    svc.link.answers = []
    o.marks = {o.mark_of("com.example.chat", "Title 1", "Text 1")}
    L.check("press starts a look before stop", o.press() == (True, ""))
    await asyncio.sleep(0.05)
    await o.stop()
    L.check("stop clears marks and tells the phone to stop",
            o.marks == set() and o.look is None and any(d == "judge-stop" for d, _ in svc.link.requests),
            (o.marks, o.look, svc.link.requests))

    # link lost during a look ends with the link sentence
    svc.link.requests.clear()
    svc.link.answers = []
    L.check("press starts a look before disconnect", o.press() == (True, ""))
    await asyncio.sleep(0.05)
    o.disconnected("bridge")
    await asyncio.sleep(0.05)
    L.check("a lost link ends the look with the link sentence and logged link",
            o.look is None and o.failed is not None and o.failed[0] == "Can't reach your phone.", o.failed)


asyncio.run(direct())

# ---------- the real service, alerts app and a stand-in bridge

box = L.Box(settings={"on": {"judge": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    app, bridge = start(box)
    L.check("judge is ready once the bridge says it can", bool(
        box.wait_state(lambda s: "judge" in (s.get("ready") or []), 8)), (box.state() or {}).get("ready"))

    # four ordinary alerts and several filtered ones, with the newest filtered ones first
    app.send(alert(20, "Code", "Your code is 123456", when=1_800_000_100))
    app.send(alert(21, "Calling", "Example caller", when=1_800_000_099, category="call"))
    app.send(alert(22, "Own", "my own message", when=1_800_000_098, own=True))
    app.send(alert(23, "Ongoing", "still going", when=1_800_000_097, ongoing=True))
    app.send(alert(24, "", "", when=1_800_000_096))
    app.send(alert(1, "Example One", "Are you free on Friday?", when=1_800_000_090))
    app.send(alert(2, "Example Shop", "URGENT sale ends tonight", when=1_800_000_080))
    app.send(alert(3, "Example Bank", "Payment refused. Update by tomorrow.", when=1_800_000_070))
    app.send(alert(4, "Example School", "Trip form: please sign by tonight.", when=1_800_000_060))
    s = box.wait_state(lambda s: len(s.get("alerts") or []) >= 9, 8)
    L.check("the alert rows are shown", bool(s) and len(s["alerts"]) >= 9, s and len(s.get("alerts", [])))
    L.until(8, lambda: (box.state() or {}).get("judge", {}).get("can") == 4)
    s = box.state()
    L.check("the judge state has can 4 and is idle at rest",
            s["judge"] == {"state": None, "can": 4, "n": 0, "marked": 0, "more": False, "at": 0, "text": None},
            s.get("judge"))
    time.sleep(0.4)
    L.check("no look starts by itself", bridge.judges == [], bridge.judges)

    # option on, model on phone, 4 alerts: the head button's condition is can >= 3 (QML reads this state)
    r = box.cli("judge")
    done = wait_judge(box, lambda j: j["state"] == "done")
    L.check("judge command starts one look and finishes with marks",
            r.returncode == 0 and bool(done) and done["n"] == 4 and done["marked"] == 1 and done["more"] is False
            and done["at"] > 0 and done["text"] is None, (r.returncode, r.stdout, done))
    L.check("the question carries the newest alert's words and none of the filtered alerts",
            len(bridge.judges) == 1 and "Are you free on Friday?" in bridge.judges[0]
            and "Your code is 123456" not in bridge.judges[0] and "my own message" not in bridge.judges[0]
            and "still going" not in bridge.judges[0], bridge.judges[0][-500:] if bridge.judges else "")
    L.check("the bridge got only judge and no alert command",
            [m.get("do") for m in bridge.seen if m.get("do") not in ("hello", "ping")] == ["judge"],
            [m.get("do") for m in bridge.seen])
    L.check("no alert command went to the app",
            not [m for m in app.seen if m.get("do") in ("reply", "clear", "open", "code")],
            [m.get("do") for m in app.seen])
    s = box.state()
    marked_row = rows_of(s).get("Are you free on Friday?")
    plain_row = rows_of(s).get("URGENT sale ends tonight")
    L.check("the marked alert row carries mark true and the rest do not",
            marked_row is not None and marked_row.get("mark") is True
            and plain_row is not None and "mark" not in plain_row, (marked_row, plain_row))
    L.check("the judge's state holds no alert words or app names",
            not any(x in json.dumps(s["judge"]) for x in ("Example", "Are you free", "Chat")), s["judge"])
    L.check("no judge_can key is in the state", "judge_can" not in s, sorted(s))
    L.check("the service log has option judge: look ok and no alert words",
            "option judge: look ok" in box.log() and "Are you free" not in box.log()
            and "Example Shop" not in box.log(), box.log()[-400:])

    # a twin with the same package, title and text shares the mark; a changed text loses it
    app.send(alert(30, "Example One", "Are you free on Friday?", when=1_800_000_050))
    L.until(5, lambda: rows_of(box.state()).get("Are you free on Friday?") is not None and
            sum(1 for a in box.state()["alerts"] if a.get("mark") is True) == 2)
    marked = [a for a in box.state()["alerts"] if a.get("mark") is True]
    L.check("twins with the same pkg, title and text share a mark", len(marked) == 2, marked)
    app.send(alert(1, "Example One", "Are you free on Saturday?", when=1_800_000_090, ver=2))
    L.until(5, lambda: "Are you free on Saturday?" in rows_of(box.state()))
    changed = rows_of(box.state()).get("Are you free on Saturday?")
    L.check("an alert whose text changed loses its mark",
            changed is not None and "mark" not in changed
            and sum(1 for a in box.state()["alerts"] if a.get("mark") is True) == 1,
            (changed, [a for a in box.state()["alerts"] if a.get("mark") is True]))

    # clear takes the marks away and the line goes
    r = box.cli("judge", "clear")
    s = box.wait_state(lambda s: s.get("judge", {}).get("state") is None and
                       not any(a.get("mark") for a in s.get("alerts") or []), 5)
    L.check("judge clear takes the marks away and leaves the state idle",
            r.returncode == 0 and bool(s) and s["judge"]["state"] is None
            and not any("mark" in a for a in s["alerts"]), (r.returncode, r.stdout, s and s.get("judge")))
    L.check("judge stop with nothing running says nothing is being looked at",
            box.cli("judge", "stop").stdout.strip() == "Nothing is being looked at.")

    # lock after done clears marks and reports zeroes; unlock has no marks
    box.cli("judge")
    L.until(8, lambda: (box.state() or {}).get("judge", {}).get("state") == "done")
    L.check("a look marked the newest alert before the lock",
            any(a.get("mark") is True for a in box.state()["alerts"]))
    box.cli("locked", "yes")
    s = box.wait_state(lambda s: s.get("locked") is True and s.get("judge", {}).get("can") == 0, 5)
    L.check("while locked the judge state is zero and no alert row has a mark",
            bool(s) and s["judge"] == {"state": None, "can": 0, "n": 0, "marked": 0, "more": False, "at": 0,
                                       "text": None} and all("mark" not in a for a in s["alerts"]),
            (s and s.get("judge"), s and s.get("alerts")))
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("locked") is False and s.get("judge", {}).get("can") == 5, 5)
    L.check("after unlock no marks return and can is counted again",
            bool(s) and s["judge"]["state"] is None and not any("mark" in a for a in s["alerts"]),
            (s and s.get("judge"), s and s.get("alerts")))

    # lock while looking stops it, tells the phone and keeps no marks
    bridge.mode = "hold"
    bridge.judges.clear()
    bridge.stops.clear()
    bridge.pending.clear()
    r = box.cli("judge")
    looking = wait_judge(box, lambda j: j["state"] == "looking")
    L.check("a held look shows looking with n and at", r.returncode == 0 and bool(looking)
            and looking["n"] == 5 and looking["at"] > 0, (r.returncode, looking))
    L.check("a second judge while looking says it's still looking",
            box.cli("judge").stdout.strip() == "It's still looking." and len(bridge.judges) == 1)
    L.check("judge clear while looking says it's still looking",
            box.cli("judge", "clear").stdout.strip() == "It's still looking.")
    box.cli("locked", "yes")
    L.until(5, lambda: bridge.stops)
    s = box.wait_state(lambda s: s.get("locked") is True and s.get("judge", {}).get("can") == 0, 5)
    L.check("lock while looking sends judge-stop and clears the look at once",
            bool(bridge.stops) and bool(s) and s["judge"]["state"] is None and s["judge"]["can"] == 0,
            (bridge.stops, s and s.get("judge")))
    # a late answer after the lock is not applied
    for rid, _ in list(bridge.pending.items()):
        bridge.reply_judge(rid, judge_answer(4))
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("locked") is False and s.get("judge", {}).get("can") == 5, 5)
    time.sleep(0.2)
    s = box.state()
    L.check("a look's late answer after lock applies no mark",
            s["judge"]["state"] is None and not any("mark" in a for a in s["alerts"]), (s.get("judge"), s["alerts"]))

    # stop while looking, and a late answer is ignored
    bridge.pending.clear()
    bridge.stops.clear()
    r = box.cli("judge")
    L.until(5, lambda: (box.state() or {}).get("judge", {}).get("state") == "looking")
    r = box.cli("judge", "stop")
    s = box.wait_state(lambda s: s.get("judge", {}).get("state") is None, 5)
    L.check("judge stop ends a look and the phone is told judge-stop",
            r.returncode == 0 and bool(bridge.stops) and bool(s) and s["judge"]["state"] is None,
            (r.returncode, r.stdout, bridge.stops, s and s.get("judge")))
    for rid, _ in list(bridge.pending.items()):
        bridge.reply_judge(rid, judge_answer(4, memory="unknown"))
    time.sleep(0.2)
    L.check("a stopped look's late answer applies no mark",
            box.state()["judge"]["state"] is None and not any("mark" in a for a in box.state()["alerts"]))

    # phone refusal codes and a half answer
    bridge.mode = "ok"
    for code, sentence in TEXTS.items():
        bridge.mode = code
        box.cli("judge")
        failed = wait_judge(box, lambda j, c=code: j["state"] == "failed")
        L.check(f"the phone's {code} refusal shows its sentence and logs the code",
                bool(failed) and failed["text"] == sentence and f"option judge: look {code}" in box.log(),
                (failed, box.log()[-300:]))
    bridge.mode = "half"
    box.cli("judge")
    failed = wait_judge(box, lambda j: j["state"] == "failed")
    L.check("a half answer is no answer: failed sentence and no mark",
            bool(failed) and failed["text"] == "That didn't work. Try again."
            and not any("mark" in a for a in box.state()["alerts"])
            and "option judge: look failed" in box.log(), (failed, box.log()[-300:]))

    # unreadable memory on the phone is logged unknown by the service and the marks still apply
    bridge.mode = "memory_unknown"
    box.cli("judge")
    done = wait_judge(box, lambda j: j["state"] == "done")
    L.check("unreadable phone memory logs judge look unknown and still marks",
            bool(done) and done["marked"] == 1 and "option judge: look unknown" in box.log()
            and any(a.get("mark") is True for a in box.state()["alerts"]), (done, box.log()[-400:]))

    # busy retry over the link
    bridge.mode = "busy_once"
    box.cli("judge")
    done = wait_judge(box, lambda j: j["state"] == "done", 10)
    L.check("a busy answer is asked again and finishes with marks",
            bool(done) and done["marked"] == 1 and bridge.busy_once, done)
    bridge.mode = "ok"

    # nothing to look at: all alerts leave the phone, then press
    for n in (1, 2, 3, 4, 20, 21, 22, 23, 24, 30):
        app.send({"type": "gone", "n": n})
    L.until(5, lambda: not (box.state() or {}).get("alerts"))
    L.until(5, lambda: (box.state() or {}).get("judge", {}).get("can") == 0)
    before = len(bridge.judges)
    r = box.cli("judge")
    L.check("judge with no alerts says nothing to look at and sends nothing",
            r.returncode == 1 and r.stdout.strip() == "Nothing here to look at."
            and len(bridge.judges) == before and "option judge: look none" in box.log(),
            (r.returncode, r.stdout, len(bridge.judges)))

    # phone away: command says can't reach your phone, state has no judge key
    bridge.close()
    s = box.wait_state(lambda s: (s.get("judge") is None) and "judge" not in s.get("ready", []), 5)
    L.check("phone away: judge is not ready and the command says it can't reach the phone",
            bool(s) and box.cli("judge").stdout.strip() == "Can't reach your phone.",
            (s and s.get("judge"), s and s.get("ready")))

    # model missing vs failed dex, on a new connection with hello's can/failed
    bridge2 = Bridge(box, can=["screen"], failed=[]).dial()
    s = box.wait_state(lambda s: s.get("needs", {}) and s["needs"].get("code") == "judge_model", 8)
    L.check("model missing: need is judge_model with the exact sentence and no judge key",
            bool(s) and s["needs"] == {"code": "judge_model", "text": MODEL_TEXT, "action": "setup", "label": "Set up"}
            and s.get("judge") is None and "judge" not in s.get("broken", []),
            (s and s.get("needs"), s and s.get("judge")))
    L.check("model missing: judge command says the model sentence",
            box.cli("judge").stdout.strip() == MODEL_TEXT)
    bridge2.close()
    bridge3 = Bridge(box, can=["screen"], failed=["judge"]).dial()
    s = box.wait_state(lambda s: "judge" in (s.get("broken") or []), 8)
    L.check("a dex that failed: broken names judge, phone_old need, not judge_model",
            bool(s) and s.get("needs", {}).get("code") == "phone_old"
            and box.cli("judge").stdout.strip() == OLD_TEXT,
            (s and s.get("needs"), s and s.get("broken")))
    bridge3.close()
finally:
    box.close()

L.finish()
