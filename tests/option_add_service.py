#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The add option on the computer: every row that the service decides. Ready only with add in the bridge's can;
add open/closed/undo and add JSON stdin; state shape and the phone's zone; pop-ups through the core alerts part
with Undo offered 60 s only for timers, alarms and reminders, a click doing nothing; rate limits; no answer in 8 s
and a late answer; phone errors and their sentences; undo while the phone is locked; computer lock clears
step/text/undo, hides pop-ups and says a refusal after unlock in one pop-up; no typed word in state, log or files."""
import asyncio
import collections
import contextlib
import datetime
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")
NOTE = {"kind": "note", "title": "Example note", "text": "Buy milk"}
TIMER = {"kind": "timer", "title": "Tea", "seconds": 600}


def _start(hours_from_now=2):
    d = (datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=hours_from_now)).replace(
        minute=0, second=0, microsecond=0)
    return {"year": d.year, "month": d.month, "day": d.day, "hour": d.hour, "minute": d.minute}


def _day():
    d = (datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1)).date()
    return {"year": d.year, "month": d.month, "day": d.day, "hour": 0, "minute": 0}


ALARM = {"kind": "alarm", "title": "Wake", "start": _start(2)}
EVENT = {"kind": "event", "title": "Example event", "allDay": True, "start": _day(), "end": _day()}
HANDLE = "0123456789abcdef"


def rows(box, name):
    p = box.fake_dir / name
    if not p.exists():
        return []
    out = []
    for x in p.read_text()[: p.read_text().rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def popups(box):
    return rows(box, "notify.log")


def json_cmd(order, line="Example line"):
    return json.dumps({"order": order, "line": line})


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.adds = []
        self.undos = []
        self.reply = {"ok": True, "handle": None}
        self.undo_reply = {"ok": True}
        self.silent = False
        self.delay = 0.0

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["sdk"] = 36
            r["can"] = ["screen", "add"]
            r["zone"] = "Europe/Paris"
            r["name"] = "Example phone"
            return r
        if do == "ping":
            r = super().answer(m)
            r["sdk"] = 36
            r["zone"] = "Europe/Paris"
            return r
        if do == "add":
            self.adds.append(m)
            if self.delay:
                time.sleep(self.delay)
            return dict({"re": m["id"]}, **self.reply)
        if do == "add-undo":
            self.undos.append(m)
            if self.delay:
                time.sleep(self.delay)
            return dict({"re": m["id"]}, **self.undo_reply)
        return super().answer(m)


# ---------- the real service with a stand-in bridge and the notification bus

box = L.Box(settings={"on": {"add": True}},
            stand_ins={"screen": str(L.FAKE / "stand_in.py"), "bus": STAND},
            env={"TZ": "UTC"}).start()
phone = None
try:
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("on", {}).get("add") is True and "add" not in s.get("broken", []), 8)
    L.check("on: add loads", bool(s), s and s.get("broken"))
    L.check("on without a bridge: add is not ready and its state key is null",
            bool(s) and "add" not in s["ready"] and s.get("add") is None, s and (s.get("ready"), s.get("add")))
    ok, text = box.command(["add", "open"])
    L.check("add open without a bridge says the phone isn't connected",
            not ok and text == "Your phone isn't connected.", (ok, text))

    phone = Phone(box).dial()
    s = box.wait_state(lambda s: "add" in s.get("ready", []) and isinstance(s.get("add"), dict), 8)
    L.check("ready names add once the bridge says can add", bool(s), s and s.get("ready"))
    st = s and s.get("add")
    L.check("the add state has exactly the documented keys",
            isinstance(st, dict) and set(st) == {"open", "n", "step", "text", "undo", "shift", "offset"}, st)
    L.check("the state has the phone's zone offset and shift in minutes",
            st["offset"] == 60 and st["shift"] == 60 and st["open"] == 0 and st["n"] == 0
            and st["step"] is None and st["text"] is None and st["undo"] is False, st)

    # add open counts up; add closed while adding is taken
    ok, text = box.command(["add", "open"])
    s = box.wait_state(lambda s: s.get("add", {}).get("open") == 1, 5)
    L.check("add open counts an opening", ok and text == "" and bool(s), (ok, text, s and s.get("add")))
    ok, text = box.command(["add", "closed"])
    L.check("add closed is accepted", ok and text == "", (ok, text))

    # a note: order only (never the line) to the bridge; pop-up "On your phone" with the line; no handle, no Undo
    before = len(popups(box))
    ok, text = box.command(["add"], json_cmd(NOTE, "Note · Buy milk"))
    L.check("an order is accepted at once", ok and text == "", (ok, text))
    s = box.wait_state(lambda s: s.get("add", {}).get("step") == "done", 8)
    L.check("the order is sent to the bridge with only order, id and do",
            len(phone.adds) == 1 and set(phone.adds[0]) == {"id", "do", "order"}
            and phone.adds[0]["order"] == NOTE and "line" not in phone.adds[0]
            and phone.adds[0]["do"] == "add", phone.adds)
    L.check("after a note: n 1, done, no undo; no title or note in the state",
            bool(s) and s["add"]["n"] == 1 and s["add"]["undo"] is False
            and "Buy milk" not in json.dumps(s) and "Example note" not in json.dumps(s), s and s.get("add"))
    card = L.until(5, lambda: next((r for r in popups(box)[before:] if r["body"] == "Note · Buy milk"), None))
    L.check("the pop-up says On your phone and the line it read, lasts 60 s, click does nothing, no Undo",
            bool(card) and card["summary"].startswith("On your phone") and card["expire"] == 60000
            and card["click"] is False and card["actions"] == [] and card["app"] == "Example phone", card)
    log = box.log()
    L.check("the log says option add: order ok and no typed word",
            "option add: order ok" in log and "Buy milk" not in log and "Example note" not in log, log[-300:])

    # a timer with a handle: Undo offered 60 s; add undo takes it back
    time.sleep(2.05)                                  # one order per 2 s
    phone.reply = {"ok": True, "handle": HANDLE}
    before = len(popups(box))
    ok, _ = box.command(["add"], json_cmd(TIMER, "Timer · 10 min · Tea"))
    s = box.wait_state(lambda s: s.get("add", {}).get("step") == "done" and s["add"]["n"] == 2, 8)
    L.check("a timer with a handle offers Undo", bool(s) and s["add"]["undo"] is True, s and s.get("add"))
    card = L.until(5, lambda: next((r for r in popups(box)[before:] if r["body"] == "Timer · 10 min · Tea"), None))
    L.check("the timer pop-up has the Undo button, lasts 60 s and its click does nothing",
            bool(card) and card["expire"] == 60000 and card["click"] is False
            and [a[0] for a in card["actions"]] == ["Undo"]
            and card["actions"][0][1][1:] == ["add", "undo"], card)
    ok, text = box.command(["add", "undo"])
    L.check("add undo is accepted", ok and text == "", (ok, text))
    s = box.wait_state(lambda s: s.get("add", {}).get("step") == "done" and s["add"]["undo"] is False, 8)
    L.check("add undo sends the handle to the bridge and clears Undo",
            len(phone.undos) == 1 and set(phone.undos[0]) == {"id", "do", "handle"}
            and phone.undos[0]["handle"] == HANDLE and phone.undos[0]["do"] == "add-undo"
            and bool(s), phone.undos)
    card = L.until(5, lambda: next((r for r in popups(box) if r["body"] == "Undone."), None))
    L.check("the undo pop-up says Undone.", bool(card), popups(box)[-3:])

    # break: an event with a handle from the bridge still offers no Undo
    time.sleep(2.05)
    phone.reply = {"ok": True, "handle": "fedcba9876543210"}
    before = len(popups(box))
    box.command(["add"], json_cmd(EVENT, "Event · Example event"))
    s = box.wait_state(lambda s: s.get("add", {}).get("n") == 3 and s["add"]["step"] == "done", 8)
    card = L.until(5, lambda: next((r for r in popups(box)[before:] if r["body"] == "Event · Example event"), None))
    L.check("break: an event never offers Undo even if the phone returned a handle",
            bool(s) and s["add"]["undo"] is False and bool(card) and card["actions"] == [], (s and s.get("add"), card))

    # a second order within 2 s says One moment and sends nothing
    time.sleep(2.05)
    phone.reply = {"ok": True, "handle": None}
    before_adds = len(phone.adds)
    box.command(["add"], json_cmd(NOTE, "Note · First"))
    L.check("first order of the pair accepted", bool(L.until(5, lambda: len(phone.adds) == before_adds + 1)))
    L.until(5, lambda: (box.state() or {}).get("add", {}).get("step") == "done")
    ok, text = box.command(["add"], json_cmd(NOTE, "Note · Second"))
    L.check("break: a second order within 2 s says One moment and sends nothing",
            not ok and text == "One moment." and len(phone.adds) == before_adds + 1, (ok, text, len(phone.adds)))

    # phone errors: alarm exists, timer exists, locked, missing, failed
    phone.reply = {"ok": False, "error": "exists"}
    time.sleep(0.05)
    # the rate limit is still open, so send after it: use the same order shape; wait past 2 s only once
    time.sleep(2.05)
    ok, text = box.command(["add"], json_cmd(ALARM, "Alarm · 7:00 AM"))
    st = box.wait_state(lambda s: s.get("add", {}).get("step") == "failed"
                        and s["add"]["text"] == "That alarm is already on your phone.", 8)
    L.check("phone error exists for an alarm says That alarm is already on your phone.",
            bool(st) and st["add"]["undo"] is False, (ok, text, st and st.get("add")))

    # computer locks: state clears step/text/undo; commands refuse; card pop-ups are not drawn
    phone.reply = {"ok": True, "handle": None}
    time.sleep(2.05)
    box.command(["add"], json_cmd(NOTE, "Note · While open"))
    L.until(5, lambda: (box.state() or {}).get("add", {}).get("step") == "done")
    box.cli("locked", "yes")
    s = box.wait_state(lambda s: s.get("locked") is True, 5)
    L.check("while locked the state clears step, text and undo",
            bool(s) and s["add"]["step"] is None and s["add"]["text"] is None and s["add"]["undo"] is False
            and s["add"]["open"] == 1 and s["add"]["n"] >= 1, s and s.get("add"))
    before = len(popups(box))
    for cmd, body in ((["add", "open"], None), (["add", "undo"], None), (["add"], json_cmd(NOTE, "Note · Locked")),
                      (["add", "closed"], None)):
        ok, text = box.command(cmd, body)
        L.check(f"while locked {cmd[1] if len(cmd) > 1 else 'add'} refuses with its sentence",
                not ok and text == "Unlock this computer first.", (cmd, ok, text))
    L.check("no pop-up is drawn while locked", len(popups(box)) == before, popups(box)[before:])
    box.cli("locked", "no")
    box.wait_state(lambda s: s.get("locked") is False, 5)

    # a handle does not survive a service restart: add undo says gone
    time.sleep(2.05)
    phone.reply = {"ok": True, "handle": HANDLE}
    box.command(["add"], json_cmd(TIMER, "Timer · Tea"))
    s = box.wait_state(lambda s: (s.get("add") or {}).get("undo") is True, 8)
    L.check("a handle is offered before the restart", bool(s), s and s.get("add"))
    phone.close()
    box.stop()
    box.start()
    box.cli("locked", "no")
    phone = Phone(box).dial()
    s = box.wait_state(lambda s: "add" in s.get("ready", []) and (s.get("add") or {}).get("undo") is False, 8)
    L.check("after a restart add has no handle from before", bool(s) and s["add"]["n"] == 0, s and s.get("add"))
    ok, text = box.command(["add", "undo"])
    L.check("break: add undo after a restart says That can't be undone any more.",
            not ok and text == "That can't be undone any more.", (ok, text))
finally:
    if phone:
        phone.close()
    box.close()

# ---------- unit: times, late answers, lock, rate limits, undo expiry, stop

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402

folder = L.SRC / "options" / "add"
cls = parts.load_file("option_add_service_unit", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_add_service_unit"]
L.check("the option part is a Part that takes the add command",
        issubclass(cls, parts.Part) and cls.COMMANDS == ("add",), getattr(cls, "COMMANDS", None))
L.check("the constants are as documented",
        mod.LIMIT == 8 and mod.LATE == 60 and mod.UNDO == 60 and mod.UNDO_CARD == 60
        and mod.GAP == 2 and mod.HOUR_MOST == 30 and mod.TITLE == 200 and mod.TEXT_MAX == 4000
        and mod.LINE == 300,
        (mod.LIMIT, mod.LATE, mod.UNDO, mod.UNDO_CARD, mod.GAP, mod.HOUR_MOST, mod.TITLE, mod.TEXT_MAX, mod.LINE))
L.check("every refusal sentence is a constant in TEXT",
        mod.TEXT.get("locked") == "Unlock this computer first."
        and mod.TEXT.get("away") == "Your phone isn't connected."
        and mod.TEXT.get("not_understood") == "That command wasn't understood."
        and mod.TEXT.get("no_answer") == "No answer. Look on your phone before you add it again."
        and mod.TEXT.get("no_answer_undo") == "No answer. Look on your phone whether it is still there."
        and mod.TEXT.get("phone_locked_undo") == "Unlock your phone to undo that."
        and mod.TEXT.get("on_phone") == "On your phone", mod.TEXT)

L.check("words counts UTF-8 bytes and refuses controls and direction marks",
        mod.words("x" * 200, 200) and not mod.words("é" * 101, 200) and not mod.words("a\x00b", 200)
        and not mod.words("a\u202eb", 200) and mod.words("a\nb", 10, lines=True)
        and not mod.words("a\nb", 10), "")
L.check("offset and ahead use the phone's zone, and unknown is null or zero",
        mod.offset("UTC") == 0 and mod.offset("Europe/Paris") in (60, 120) and mod.offset(None) is None
        and mod.offset(5) is None and mod.offset("Bad/Zone") is None
        and mod.ahead(None) == 0 and -1620 <= mod.ahead("Europe/Paris") <= 1620, (mod.offset("UTC"), mod.ahead(None)))
now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None, minute=0, second=0, microsecond=0)
def _at(d):
    return {"year": d.year, "month": d.month, "day": d.day, "hour": d.hour, "minute": d.minute}
_day0 = now.replace(hour=0, minute=0)
_tomorrow = _day0 + datetime.timedelta(days=1)
_yesterday = _day0 - datetime.timedelta(days=1)
_soon = (now + datetime.timedelta(hours=1)).replace(minute=0)
_far = now + datetime.timedelta(days=2)
_old = now - datetime.timedelta(days=2)
L.check("check refuses a note over 4,000 bytes, a title over 200 bytes and a wrong date",
        mod.check(NOTE, now) and not mod.check(dict(NOTE, text="é" * 4000), now)
        and not mod.check(dict(NOTE, title="é" * 101), now)
        and not mod.check(dict(NOTE, title=""), now)
        and mod.check(dict(TIMER, title=""), now) and mod.check(dict(ALARM, title=""), now)
        and mod.check(dict(ALARM, start=_at(_soon)), now)
        and not mod.check(dict(ALARM, start=_at(_far)), now)
        and not mod.check(dict(ALARM, start=_at(_old)), now)
        and mod.check(dict(EVENT, start=_at(_tomorrow), end=_at(_tomorrow)), now)
        and not mod.check(dict(EVENT, start=_at(_tomorrow), end=_at(_yesterday)), now)
        and not mod.check(dict(EVENT, allDay=False), now), "")


class Kick:
    def __init__(self):
        self.kick = self
        self.set = lambda: None


class Link:
    def __init__(self):
        self.can = {"bridge": frozenset({"add"})}
        self.phone = {"locked": False, "name": "Example phone"}
        self.zone = "UTC"
        self.bridge = Kick()
        self.asks = []
        self.reply = {"ok": True, "handle": None}
        self.delay = 0.0
        self.connected_now = True
        self.fail_on = None

    def connected(self):
        return self.connected_now

    async def request(self, do, limit=None, **kw):
        self.asks.append((do, limit, kw))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail_on == do:
            raise OSError("link gone")
        r = self.reply
        return r(do, kw) if callable(r) else r


class Alerts:
    def __init__(self):
        self.cards = []

    def popup(self, key, body, buttons, app_name=None, headline=None, timeout_ms=None, replace=None, click=True):
        self.cards.append({"key": key, "body": body, "buttons": buttons, "app_name": app_name,
                           "headline": headline, "timeout_ms": timeout_ms, "replace": replace, "click": click})


class Svc:
    def __init__(self):
        self.lock = False
        self.link = Link()
        self.alerts = Alerts()
        self.tasks = set()
        self.published = 0

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def locked(self):
        return self.lock

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    def publish(self):
        self.published += 1


async def settle(o, limit=1.0):
    end = time.monotonic() + limit
    while o.jobs and time.monotonic() < end:
        await asyncio.gather(*list(o.jobs), return_exceptions=True)
    await asyncio.sleep(0)


async def unit():
    saved = {k: getattr(mod, k) for k in ("GAP", "HOUR_MOST", "LIMIT", "LATE", "UNDO")}
    try:
        # state while not able is null
        svc = Svc()
        o = cls(svc)
        svc.link.can["bridge"] = frozenset()
        svc.link.connected_now = False
        L.check("not able: the state key is null", o.state() == {"add": None}, o.state())
        L.check("not able: add open says the phone isn't connected", o.command(["add", "open"]) == (
            False, "Your phone isn't connected."))
        L.check("not able and not connected: add order says the phone isn't connected",
                o.command(["add"], json_cmd(NOTE)) == (False, "Your phone isn't connected."))
        svc.link.connected_now = True
        L.check("older phone part: add open says the core phone_old sentence",
                o.command(["add", "open"]) == (False, mod.TEXT["old"]))

        # rate limits: one per 2 s and 30 in an hour
        svc = Svc()
        o = cls(svc)
        mod.GAP = 0.2
        mod.HOUR_MOST = 30
        o.made = collections.deque(maxlen=30)
        svc.link.reply = {"ok": True, "handle": None}
        ok, text = o.command(["add"], json_cmd(NOTE))
        L.check("a valid order is accepted", ok and text == "", (ok, text))
        await settle(o)
        ok2, text2 = o.command(["add"], json_cmd(NOTE))
        L.check("break: a second order within 2 s says One moment", not ok2 and text2 == "One moment."
                and len(svc.link.asks) == 1, (ok2, text2, len(svc.link.asks)))
        mod.GAP = 0
        o.made.extend([time.monotonic()] * 30)
        ok3, text3 = o.command(["add"], json_cmd(NOTE))
        L.check("break: the 31st order in an hour says That's a lot at once. Try again later.",
                not ok3 and text3 == "That's a lot at once. Try again later.", (ok3, text3))
        o.made.clear()
        o.step = "adding"
        ok4, text4 = o.command(["add"], json_cmd(NOTE))
        L.check("a second send while Adding is refused quietly and sends nothing",
                not ok4 and text4 == "" and len(svc.link.asks) == 1, (ok4, text4, len(svc.link.asks)))
        o.step = None
        ok5, text5 = o.command(["add"], json_cmd(NOTE, "x" * 300))
        L.check("a line of 300 code points is taken", ok5 and text5 == "", (ok5, text5))
        await settle(o)
        ok6, text6 = o.command(["add"], json_cmd(NOTE, "x" * 301))
        L.check("a line over 300 code points is not understood", not ok6 and text6 == "That command wasn't understood.")
        ok7, text7 = o.command(["add"], json_cmd(NOTE, "bad\u202eline"))
        L.check("a control or direction character is not understood",
                not ok7 and text7 == "That command wasn't understood.")

        # bad orders are refused before the phone
        svc = Svc()
        o = cls(svc)
        mod.GAP = 0
        o.made.clear()
        for label, bad in (
            ("wrong key", {"kind": "timer", "title": "x", "seconds": 10, "extra": 1}),
            ("timer over 24h", {"kind": "timer", "title": "x", "seconds": 86401}),
            ("timer 0", {"kind": "timer", "title": "x", "seconds": 0}),
            ("title over 200 bytes", {"kind": "note", "title": "é" * 101, "text": "x"}),
            ("note over 4000 bytes", {"kind": "note", "title": "x", "text": "é" * 4000}),
            ("event end before start", {"kind": "event", "title": "x", "allDay": False,
                                        "start": {"year": 2026, "month": 12, "day": 31, "hour": 10, "minute": 0},
                                        "end": {"year": 2026, "month": 12, "day": 31, "hour": 9, "minute": 0}}),
        ):
            ok, text = o.command(["add"], json_cmd(bad))
            L.check(f"break: {label} is refused before the phone", not ok and text == "That command wasn't understood."
                    and not svc.link.asks, (label, ok, text))

        # popups and Undo; Undo expiry after 60 s (shortened here)
        svc = Svc()
        o = cls(svc)
        mod.GAP = 0
        mod.UNDO = 0.15
        o.made.clear()
        svc.link.reply = lambda do, kw: {"ok": True, "handle": HANDLE} if do == "add" else {"ok": True}
        o.command(["add"], json_cmd(TIMER, "Timer · 10 min · Tea"))
        await settle(o)
        L.check("a handle offers Undo in the state and in the pop-up",
                o.state()["add"]["undo"] is True and svc.alerts.cards
                and svc.alerts.cards[-1]["body"] == "Timer · 10 min · Tea"
                and svc.alerts.cards[-1]["timeout_ms"] == 60000
                and svc.alerts.cards[-1]["buttons"] == [{"label": "Undo", "cmd": ["add", "undo"]}]
                and svc.alerts.cards[-1]["headline"] == "On your phone"
                and svc.alerts.cards[-1]["click"] is False, svc.alerts.cards)
        await asyncio.sleep(0.25)
        L.check("break: the handle is gone after 60 s and Undo is no longer offered",
                o.state()["add"]["undo"] is False, o.state()["add"])
        ok, text = o.command(["add", "undo"])
        await settle(o)
        L.check("add undo with no handle is refused and says gone in a pop-up",
                not ok and text == "That can't be undone any more."
                and svc.alerts.cards[-1]["body"] == "That can't be undone any more.", (ok, text, svc.alerts.cards[-1]))
        mod.UNDO = 60

        # events and notes with a handle still offer none
        svc = Svc()
        o = cls(svc)
        svc.link.reply = {"ok": True, "handle": HANDLE}
        o.made.clear()
        o.command(["add"], json_cmd(EVENT, "Event · Example event"))
        await settle(o)
        L.check("break: an event never offers Undo", o.state()["add"]["undo"] is False, o.state()["add"])
        ok, text = o.command(["add", "undo"])
        await settle(o)

        # no answer in 8 s and a late answer within 60 s (shortened); closed card gets the no-answer pop-up
        svc = Svc()
        o = cls(svc)
        mod.LIMIT, mod.LATE = 0.05, 0.5
        svc.link.delay = 0.2
        svc.link.reply = {"ok": True, "handle": HANDLE}
        o.made.clear()
        o.command(["add"], json_cmd(TIMER, "Timer · Tea"))
        await asyncio.wait_for(asyncio.sleep(0.08), 1)
        L.check("no answer in time: the state says No answer and no pop-up yet",
                o.state()["add"]["step"] == "failed"
                and o.state()["add"]["text"] == "No answer. Look on your phone before you add it again."
                and not svc.alerts.cards, (o.state()["add"], svc.alerts.cards))
        await settle(o, 1)
        L.check("an answer that comes after says the true result and offers Undo",
                o.state()["add"]["step"] == "done" and o.state()["add"]["undo"] is True
                and svc.alerts.cards and svc.alerts.cards[-1]["body"] == "Timer · Tea", (o.state()["add"], svc.alerts.cards))

        # card closed before the no-answer came: the no-answer is said in a pop-up
        svc = Svc()
        o = cls(svc)
        svc.link.delay = 0.2
        svc.link.reply = {"ok": False, "error": "failed"}
        o.made.clear()
        o.command(["add"], json_cmd(TIMER, "Timer · Closed"))
        ok, text = o.command(["add", "closed"])
        await asyncio.wait_for(asyncio.sleep(0.08), 1)
        L.check("card closed before no answer: the no-answer comes as a pop-up",
                ok and text == "" and svc.alerts.cards
                and svc.alerts.cards[-1]["body"] == "No answer. Look on your phone before you add it again.",
                svc.alerts.cards)
        await settle(o, 1)

        # phone errors and their sentences
        cases = [
            ("timer", TIMER, {"ok": False, "error": "exists"}, "That timer is already on your phone."),
            ("alarm", ALARM, {"ok": False, "error": "exists"}, "That alarm is already on your phone."),
            ("locked", NOTE, {"ok": False, "error": "locked"}, "Unlock your phone, then try again."),
            ("missing", NOTE, {"ok": False, "error": "missing"}, "Your phone doesn't have that app."),
            ("failed", NOTE, {"ok": False, "error": "failed"}, "Your phone didn't take it."),
        ]
        for label, order, reply, sentence in cases:
            svc = Svc()
            o = cls(svc)
            svc.link.reply = reply
            o.made.clear()
            o.command(["add"], json_cmd(order, "Line"))
            await settle(o)
            L.check(f"phone error {label} says its sentence",
                    o.state()["add"]["step"] == "failed" and o.state()["add"]["text"] == sentence,
                    (label, o.state()["add"]))

        # phone locked while undo waits: handle stays, Undo says unlock your phone; works once unlocked
        svc = Svc()
        o = cls(svc)
        svc.link.reply = {"ok": True, "handle": HANDLE}
        o.made.clear()
        o.command(["add"], json_cmd(ALARM, "Alarm · 7:00 AM"))
        await settle(o)
        svc.link.phone["locked"] = True
        L.check("phone locked: an alarm's Undo is not offered in the state, but the handle remains",
                o.state()["add"]["undo"] is False and o.handle is not None, (o.state()["add"], o.handle))
        svc.link.reply = {"ok": False, "error": "locked"}
        ok, text = o.command(["add", "undo"])
        await settle(o)
        L.check("undo while the phone is locked says Unlock your phone to undo that. and keeps the handle",
                ok and text == "" and o.state()["add"]["text"] == "Unlock your phone to undo that."
                and o.handle is not None and svc.alerts.cards[-1]["body"] == "Unlock your phone to undo that.",
                (ok, text, o.state()["add"], o.handle, svc.alerts.cards[-1:]))
        svc.link.phone["locked"] = False
        L.check("unlocking the phone offers Undo again", o.state()["add"]["undo"] is True)
        svc.link.reply = {"ok": True}
        ok, text = o.command(["add", "undo"])
        await settle(o)
        L.check("then add undo takes it back and says Undone.",
                o.state()["add"]["undo"] is False and svc.alerts.cards[-1]["body"] == "Undone.", o.state()["add"])

        # computer lock: state clears; a refusal while locked is said after unlock in one pop-up
        svc = Svc()
        o = cls(svc)
        svc.link.delay = 0.1
        svc.link.reply = {"ok": False, "error": "failed"}
        o.made.clear()
        o.command(["add"], json_cmd(NOTE, "Note · Locked"))
        svc.lock = True
        o.locked_changed()
        st = o.state()["add"]
        L.check("while locked the state clears step, text and undo, and no pop-up is drawn",
                st["step"] is None and st["text"] is None and st["undo"] is False and not svc.alerts.cards, st)
        await settle(o, 1)
        L.check("a refusal while locked is held and not drawn", not svc.alerts.cards, svc.alerts.cards)
        svc.lock = False
        o.locked_changed()
        await settle(o)
        L.check("unlocked, the refusal is said in one pop-up",
                len(svc.alerts.cards) == 1 and svc.alerts.cards[0]["body"] == "Your phone didn't take it.",
                svc.alerts.cards)

        # stop cancels timers and jobs; nothing is shown afterwards
        svc = Svc()
        o = cls(svc)
        svc.link.delay = 0.3
        svc.link.reply = {"ok": True, "handle": HANDLE}
        o.made.clear()
        o.command(["add"], json_cmd(TIMER, "Timer · Stop"))
        await asyncio.sleep(0.02)
        await o.stop()
        L.check("break: stop cancels the request, its timer and makes no pop-up",
                not o.jobs and o.handle is None and not svc.alerts.cards
                and o.undo_timer is None, (o.jobs, o.handle, svc.alerts.cards))
        await asyncio.sleep(0.35)
        L.check("nothing is applied after stop", not svc.alerts.cards and o.state()["add"]["undo"] is False)
    finally:
        for k, v in saved.items():
            setattr(mod, k, v)


asyncio.run(unit())
L.finish()
