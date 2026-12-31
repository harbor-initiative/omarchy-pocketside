# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Quick add: a reminder, timer, alarm, event or note typed here lands in the phone's own apps.

The card (AddCard.qml) reads the sentence; here every field of what it makes of it is checked again, sent once,
and never sent again by itself. The words are in memory only while they are on their way: never in the log, in the
state or in a program's arguments. At rest this is nothing but a few numbers."""
import asyncio
import collections
import contextlib
import datetime
import json
import re
import time
import zoneinfo

import common
from parts import Part

try:
    import alerts as core_alerts
except Exception:
    core_alerts = None

LIMIT = 8                     # s for the phone's answer: its program gets 7
LATE = 60                     # s: an answer that comes after all is still heard, and told
UNDO, UNDO_CARD = 60, 60      # s: how long the phone keeps the handle; how long the button is offered
GAP, HOUR_MOST = 2, 30
TITLE, TEXT_MAX, LINE = 200, 4000, 300
KEYS = {"timer": {"kind", "title", "seconds"}, "alarm": {"kind", "title", "start"},
        "reminder": {"kind", "title", "start", "allDay"}, "event": {"kind", "title", "start", "end", "allDay"},
        "note": {"kind", "title", "text"}}
WHEN = ("year", "month", "day", "hour", "minute")
HANDLE = re.compile(r"[0-9a-f]{16}")
TEXT = {
    "on_phone": "On your phone",
    "undone": "Undone.",
    "exists_alarm": "That alarm is already on your phone.",
    "exists_timer": "That timer is already on your phone.",
    "phone_locked_undo": "Unlock your phone to undo that.",
    "phone_locked_add": "Unlock your phone, then try again.",
    "gone": "That can't be undone any more.",
    "missing": "Your phone doesn't have that app.",
    "failed": "Your phone didn't take it.",
    "no_answer": "No answer. Look on your phone before you add it again.",
    "no_answer_undo": "No answer. Look on your phone whether it is still there.",
    "old": common.LINK_TEXT["phone_old"],
    "away": "Your phone isn't connected.",
    "locked": "Unlock this computer first.",
    "not_understood": "That command wasn't understood.",
    "moment": "One moment.",
    "lot": "That's a lot at once. Try again later.",
}


def words(value, most, lines=False):
    """Text as the user may have typed it, counted in UTF-8 bytes: no control characters, none that turn the
    direction by force, no half characters."""
    if not isinstance(value, str):
        return False
    try:
        if len(value.encode("utf-8")) > most:
            return False
    except UnicodeEncodeError:
        return False
    return not any(
        (ord(c) < 32 and not (lines and c == "\n")) or 127 <= ord(c) < 160 or c in "\u2028\u2029"
        or "\u202a" <= c <= "\u202e" or "\u2066" <= c <= "\u2069" or "\ud800" <= c <= "\udfff" for c in value)


def line_ok(value):
    """One line for a pop-up: at most 300 code points, plain, one line."""
    return isinstance(value, str) and len(value) <= LINE and words(value, 4000) and bool(value.strip())


def moment(value):
    """{year, month, day, hour, minute} as a datetime, or None."""
    if not isinstance(value, dict) or set(value) != set(WHEN) or any(type(value[k]) is not int for k in WHEN):
        return None
    try:
        return datetime.datetime(*(value[k] for k in WHEN))
    except (ValueError, OverflowError):
        return None


def check(order, now):
    """Is this an order in its documented shape? `now`: the phone's wall time."""
    if not isinstance(order, dict) or not isinstance(order.get("kind"), str) or set(order) != KEYS.get(order["kind"]):
        return False
    kind = order["kind"]
    if not words(order["title"], TITLE) or not order["title"].strip() and kind not in ("timer", "alarm"):
        return False
    if kind == "timer":
        return type(order["seconds"]) is int and 1 <= order["seconds"] <= 86400
    if kind == "note":
        return words(order["text"], TEXT_MAX, lines=True) and bool(order["text"].strip())
    if kind == "reminder" and order["start"] is None:
        return order["allDay"] is False
    start = moment(order["start"])
    if start is None or not now - datetime.timedelta(days=1) <= start <= now + datetime.timedelta(days=3660):
        return False
    if kind == "alarm":
        return start <= now + datetime.timedelta(days=1)
    if type(order["allDay"]) is not bool or order["allDay"] and (start.hour or start.minute):
        return False
    if kind == "reminder":
        return True
    end = moment(order["end"])
    if end is None or end > start + datetime.timedelta(days=366):
        return False
    return end >= start and not (end.hour or end.minute) if order["allDay"] else end > start


def offset(zone):
    """How many minutes the wall clock in the phone's zone is ahead of the world's time now; None when the zone is
    not known here or none was told."""
    if not isinstance(zone, str) or not 1 <= len(zone) <= 64:
        return None
    with contextlib.suppress(ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        there = datetime.datetime.now(zoneinfo.ZoneInfo(zone))
        return round(there.utcoffset().total_seconds() / 60)
    return None


def ahead(zone):
    """By how many minutes a clock in the phone's zone is ahead of this computer's: zero when the zone is unknown."""
    time.tzset()                    # the user may have changed this computer's zone since we started
    there = offset(zone)
    if there is None:
        return 0
    here = round(datetime.datetime.now().astimezone().utcoffset().total_seconds() / 60)
    return max(-1620, min(1620, there - here))


def wall_now(zone):
    """The phone's wall time as a naive datetime: its zone's, or this computer's when the zone is not known."""
    there = offset(zone)
    if there is None:
        return datetime.datetime.now()
    return (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=there)).replace(tzinfo=None)


class Option(Part):
    COMMANDS = ("add",)

    def __init__(self, svc):
        super().__init__(svc)
        self.open = self.n = 0
        self.step = self.text = None
        self.handle = None              # (handle, was it a timer) of the last one
        self.undo_timer = None
        self.made = collections.deque(maxlen=HOUR_MOST)
        self.unseen = False             # the card was closed before the answer came: a no is said in a pop-up
        self.pending = None             # a refusal that came while the computer was locked: said after unlock
        self.jobs = set()
        self.stopped = False

    # ---------- what the service asks

    def able(self):
        return "add" in self.svc.link.can["bridge"]

    def names(self):
        return ["add"] if self.able() else []

    def can_undo(self):
        return bool(self.handle and self.able()
                    and (self.handle[1] or self.svc.link.phone.get("locked") is False))

    def state(self):
        if not self.able():
            return {"add": None}
        locked = self.svc.locked() is not False
        return {"add": {"open": self.open, "n": self.n,
                        "step": None if locked else self.step,
                        "text": None if locked else self.text,
                        "undo": False if locked else self.can_undo(),
                        "shift": ahead(self.svc.link.zone), "offset": offset(self.svc.link.zone)}}

    def locked_changed(self):
        if self.svc.locked() is not False:
            if self.step == "adding":
                self.unseen = True
            self.step = self.text = None
            if self.handle:
                self.forget()
            else:
                self.svc.publish()
        elif self.pending is not None:
            text, self.pending = self.pending, None
            if not self.stopped:
                self.spawn(self.card(None, text))

    def disconnected(self, side):
        if side == "bridge":
            self.forget()               # the handles went with the phone's run

    def command(self, cmd, said=None):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        match cmd:
            case ["add", "open"]:
                if not self.able():
                    return False, TEXT["old"] if self.svc.link.connected() else TEXT["away"]
                self.open += 1
                if self.step != "adding":
                    self.step = self.text = None
                self.svc.publish()
                return True, ""
            case ["add", "closed"]:
                self.unseen = self.step == "adding"
                return True, ""
            case ["add", "undo"]:
                if self.step == "adding" or not self.handle:
                    self.spawn(self.card(None, TEXT["gone"]))     # a button has no place for an answer
                    return False, TEXT["gone"]
                self.begin()
                self.spawn(self.undo(self.handle[0]))
                return True, ""
            case ["add"]:
                if not self.able():
                    return False, TEXT["old"] if self.svc.link.connected() else TEXT["away"]
                return self.add(said)
        return super().command(cmd, said)

    def add(self, said):
        try:
            m = json.loads(said)
            order, line = m["order"], m["line"]
            good = set(m) == {"order", "line"} and line_ok(line)
            good = good and check(order, wall_now(self.svc.link.zone))
        except (ValueError, TypeError, KeyError, RecursionError):
            good = False
        if not good:
            return False, TEXT["not_understood"]
        now = time.monotonic()
        if self.step == "adding":
            return False, ""                    # the key was pressed twice: the first one counts
        if self.made and now - self.made[-1] < GAP:
            return False, TEXT["moment"]
        if len(self.made) == HOUR_MOST and now - self.made[0] < 3600:
            return False, TEXT["lot"]
        self.made.append(now)
        self.forget()
        self.unseen = False
        self.n += 1
        self.begin()
        self.spawn(self.send(order, line))
        return True, ""

    # ---------- on its way

    def spawn(self, coro):
        task = self.svc.spawn(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    def begin(self):
        self.step, self.text = "adding", None
        self.svc.publish()

    def end(self, step, text=None):
        self.step, self.text = step, text
        self.svc.publish()

    def forget(self):
        self.handle = None
        if self.undo_timer:
            self.undo_timer.cancel()
            self.undo_timer = None
        self.svc.publish()

    async def ask(self, verb, what, late=None, **fields):
        """The phone's answer in our words: (ok, sentence, answer). One that comes after LIMIT goes to `late` in the
        same words: the thing may well have been made, and the user has been told that nobody knows."""
        began = time.monotonic()
        asked = self.spawn(self.svc.link.request(verb, limit=LATE if late else LIMIT, **fields))
        if late is None:
            m = await asked
            return self.said(verb, what, began, m)
        await asyncio.wait({asked}, timeout=LIMIT)
        if asked.done():
            return self.said(verb, what, began, asked.result())
        if self.svc.link.bridge:
            self.svc.link.bridge.kick.set()          # is the link still there?
        self.spawn(self.after_all(asked, late, verb, what, began))
        return self.said(verb, what, began, None)

    async def after_all(self, asked, late, verb, what, began):
        try:
            m = await asked
        except asyncio.CancelledError:
            raise
        except Exception:
            m = None
        if m is not None and not self.stopped:
            await late(*self.said(verb, what + " after all", began, m))

    def said(self, verb, what, began, m):
        ok = bool(m) and m.get("ok") is True
        error = m.get("error") if m and not ok else None
        common.log("option_note", "add", "order" if verb == "add" else "undo",
                   self.code_of(verb, ok, m, error))
        if ok:
            return True, None, m
        if verb == "add":
            if error == "locked":
                return False, TEXT["phone_locked_add"], m
            if error == "exists":
                return False, TEXT["exists_timer"] if "timer" in what else TEXT["exists_alarm"], m
            if error == "missing":
                return False, TEXT["missing"], m
            if m is None:
                return False, TEXT["no_answer"], m
        else:
            if error == "locked":
                return False, TEXT["phone_locked_undo"], m
            if error == "gone":
                return False, TEXT["gone"], m
            if m is None:
                return False, TEXT["no_answer_undo"], m
        return False, TEXT["failed"], m

    @staticmethod
    def code_of(verb, ok, m, error):
        if ok:
            return "ok"
        if m is None:
            return "no_answer"
        if verb == "add" and error in ("exists", "locked", "missing"):
            return error
        if verb == "add-undo" and error in ("gone", "locked"):
            return error
        return "failed"

    def made_it(self, m, kind):
        """It is on the phone: Undo is offered when there is a handle for it."""
        if self.svc.locked() is not False or kind not in ("timer", "alarm", "reminder"):
            return
        handle = m.get("handle")
        if isinstance(handle, str) and HANDLE.fullmatch(handle):
            self.handle = handle, kind == "timer"
            self.undo_timer = asyncio.get_running_loop().call_later(UNDO, self.forget)

    async def send(self, order, line):
        n = self.n
        kind = order["kind"]

        async def late(ok, text, m):
            if self.stopped:
                return
            if self.svc.locked() is not False:
                if ok:
                    self.pending = None
                elif self.unseen:
                    self.pending = text
                return
            mine = self.n == n and self.step == "failed"        # nothing else was added meanwhile
            if ok and mine:
                self.made_it(m, kind)
                self.end("done")
            await self.card(TEXT["on_phone"] if ok else None, line if ok else text,
                            ok and mine and self.can_undo())

        try:
            ok, text, m = await self.ask("add", f"add {kind}", late, order=order)
            if self.stopped:
                return
            if ok:
                self.made_it(m, kind)
            self.end("done" if ok else "failed", text)
            if ok:
                if self.svc.locked() is False:
                    await self.card(TEXT["on_phone"], line, self.can_undo())
            elif self.unseen:
                if self.svc.locked() is False:
                    await self.card(None, text)
                else:
                    self.pending = text
        except asyncio.CancelledError:
            raise
        except Exception:
            common.log("option_note", "add", "order", "failed")
            self.end("failed", TEXT["failed"])

    async def undo(self, handle):
        try:
            ok, text, _ = await self.ask("add-undo", "add undo", None, handle=handle)
            if self.stopped:
                return
            if ok or text != TEXT["phone_locked_undo"]:
                self.forget()                   # it is gone, or nobody can say whether it is
            self.end("done" if ok else "failed", text)
            if self.svc.locked() is False:
                await self.card(None, TEXT["undone"] if ok else text)
            elif not ok:
                self.pending = text
        except asyncio.CancelledError:
            raise
        except Exception:
            common.log("option_note", "add", "undo", "failed")
            self.end("failed", TEXT["failed"])

    async def card(self, head, body, undo=False):
        """One pop-up of this kind; out of the shell's history. A click on it does nothing: only its button undoes."""
        if self.stopped or self.svc.locked() is not False:
            return
        if core_alerts is not None:
            body = core_alerts.card_text(body)
            if hasattr(core_alerts, "no_shell_code"):
                body = core_alerts.no_shell_code(body)
        buttons = [{"label": "Undo", "cmd": ["add", "undo"]}] if undo else []
        phone_name = (common.PHONE.get("name") or self.svc.link.phone.get("name") or "Pocketside")
        part = self.svc.part("alerts")
        if part is not None:
            part.popup("add", body, buttons, app_name=phone_name, headline=head,
                       timeout_ms=UNDO_CARD * 1000, replace=None, click=False)

    async def stop(self):
        self.stopped = True
        self.pending = None
        self.unseen = False
        self.handle = None
        if self.undo_timer:
            self.undo_timer.cancel()
            self.undo_timer = None
        jobs = list(self.jobs)
        for task in jobs:
            task.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
        self.jobs.clear()
