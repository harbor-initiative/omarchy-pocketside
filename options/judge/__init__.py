# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What needs me?: the person presses it, the phone reads the alerts it has with its model, and this computer marks
the ones that may need the person. It marks and sorts; it never removes, answers, opens, clears or changes an alert.
Nothing runs between presses.

Marks are salted hashes of package, title and text, in memory only: a changed text has no mark, and a restart or
`judge clear` takes them away. Nothing of an alert's words goes into the log, a file or an argument."""
import asyncio
import contextlib
import hashlib
import json
import secrets
import time

import common
from common import log
from parts import Part

from . import judge_words

ASK_MAX = 25                    # alerts in one question: the newest that the filter keeps
ROWS_MAX = 7_600                # bytes of the rows (UTF-8) in one question; the rest are left out, and the list says so
LINE_MAX = 60_000               # bytes of the line to the bridge: refused here above that
WAIT = 115                      # seconds for the phone's answer; the phone itself gives up at 105
STOP_WAIT = 5                   # seconds for the phone to take a stop
BUSY_TRIES, BUSY_WAIT = 12, 0.5  # a phone still ending the press before this one is asked again, for 6 s
FAILED_LIFE = 60                # seconds a failure stays in the state
CODES = frozenset(("ok", "none", "busy", "missing", "call", "warm", "low", "saver", "stopped", "timeout",
                   "failed", "link", "memory", "unknown"))
TEXT = {"busy": "It's still looking.",
        "locked": "Unlock this computer first.",
        "link": "Can't reach your phone.",
        "nothing": "Nothing here to look at.",
        "model": "The model isn't on your phone. Run: pocketside model put",
        "failed": "That didn't work. Try again.",
        "idle": "Nothing is being looked at.",
        "old": common.LINK_TEXT["phone_old"]}
PHONE_SAYS = {"busy": TEXT["busy"], "missing": TEXT["model"], "call": "Not during a call.",
              "warm": "Your phone is too warm for this. Try again in a while.",
              "low": "Your phone's battery is too low for this.",
              "saver": "Your phone is saving battery.",
              "memory": "Your phone doesn't have enough memory for this."}


def note(code):
    """One option_note line for the judge, with only the closed words of its table."""
    log("option_note", "judge", "look", code if code in CODES else "failed")


class Option(Part):
    COMMANDS = ("judge",)

    def __init__(self, svc):
        super().__init__(svc)
        self.salt = secrets.token_bytes(16)
        self.marks = set()              # salted hashes of pkg, title and text: the alerts the last look marked
        self.look = None                # the look that runs: {"n", "at", "began", "keys", "more"} or None
        self.task = None
        self.done = None                # {"n", "marked", "more", "at"} of the last look that ended well
        self.failed = None              # (sentence, monotonic time it failed): until the next press or FAILED_LIFE
        self.fail_timer = None          # one call later that clears an expired failure and publishes
        self.seen, self.count = None, 0  # what can was counted from, and the count

    # ---------- what the service asks

    def ready(self):
        return self.svc.link.bridge is not None and "judge" in self.svc.link.can["bridge"]

    def names(self):
        return ["judge"] if self.ready() else []

    def need(self):
        """The model's sentence while the model is missing; an older dex asks for the update instead."""
        if self.svc.link.bridge is None:
            return None
        if "judge" in self.svc.link.failed:
            return {"code": "phone_old", "text": TEXT["old"], "action": "update", "label": "Update"}
        if "judge" not in self.svc.link.can["bridge"]:
            return {"code": "judge_model", "text": TEXT["model"], "action": "setup", "label": "Set up"}
        return None

    def state(self):
        if not self.ready():
            return {"judge": None}
        if self.svc.locked() is not False:
            self._cancel_fail_timer()
            self.marks, self.done, self.failed = set(), None, None
            return {"judge": {"state": None, "can": 0, "n": 0, "marked": 0, "more": False, "at": 0, "text": None}}
        return {"judge": self.shown()}

    def command(self, cmd, said):
        match cmd:
            case ["judge"]:
                return self.press()
            case ["judge", "stop"]:
                return self.stop_look()
            case ["judge", "clear"]:
                return self.clear()
        return super().command(cmd, said)

    def disconnected(self, side):
        """The phone is gone during a look: the look is over, and the phone's own watch ends its program."""
        if side == "bridge" and self.look:
            if self.task:
                self.task.cancel()
            self.task = None
            self.end(TEXT["link"], "link")

    def locked_changed(self):
        """Locked: the look stops at once, and the marks, done and failed state are gone."""
        if self.svc.locked() is not False:
            if self.look:
                self.halt()
            self._cancel_fail_timer()
            self.marks, self.done, self.failed = set(), None, None

    async def stop(self):
        was = self.look is not None
        task, self.task = self.task, None
        self.look = None
        self._cancel_fail_timer()
        self.marks, self.done, self.failed = set(), None, None
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if was and self.svc.link.bridge is not None:
            with contextlib.suppress(Exception):
                await self.svc.link.request("judge-stop", limit=STOP_WAIT)

    def mark_alert(self, alert):
        """Whether an alert of the list carries the mark of the last look: never while this computer is locked."""
        if self.svc.locked() is not False or not self.marks:
            return False
        m = self.model()
        if m is not None and m.locked:
            return False
        if not isinstance(alert, dict):
            return False
        pkg, title, text = alert.get("pkg"), alert.get("title"), alert.get("text")
        if not all(isinstance(x, str) for x in (pkg, title, text)):
            return False
        return self.mark_of(pkg, title, text) in self.marks

    # ---------- the user's commands

    def press(self):
        if self.look:
            note("busy")
            return False, TEXT["busy"]
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if self.svc.link.bridge is None:
            note("link")
            return False, TEXT["link"]
        if (self.svc.link.needs or {}).get("code") == "phone_old" or "judge" in self.svc.link.failed:
            return False, TEXT["old"]
        if "judge" not in self.svc.link.can["bridge"]:
            return False, TEXT["model"]
        now = time.time()
        picked, more = self.pick(now)
        if not picked:
            note("none")
            return False, TEXT["nothing"]
        asked, body = judge_words.request([q for _, q in picked], judge_words.stamp(now))
        if len(json.dumps({"id": "0" * 32, "do": "judge", "body": body}, ensure_ascii=False).encode()) + 1 > LINE_MAX:
            note("failed")
            return False, TEXT["failed"]
        self._cancel_fail_timer()
        self.failed = self.done = None
        self.marks = set()                      # the next press takes the last marks away
        self.look = {"n": len(picked), "at": int(now), "began": time.monotonic(), "more": more,
                     "keys": [(a["pkg"], a["title"], a["text"]) for a, _ in picked]}
        self.task = self.svc.spawn(self.run(self.look, asked, body, self.svc.link.bridge))
        self.svc.publish()
        return True, ""

    def stop_look(self):
        if not self.look:
            return False, TEXT["idle"]
        self.halt()
        return True, ""

    def clear(self):
        if self.look:
            return False, TEXT["busy"]
        self._cancel_fail_timer()
        self.marks, self.done, self.failed = set(), None, None
        self.svc.publish()
        return True, ""

    # ---------- the look

    async def run(self, look, asked, body, conn):
        answer = await self.svc.link.request("judge", limit=WAIT, utf8=True, body=body)
        for _ in range(BUSY_TRIES):             # pressed again right after a stop: the phone is still ending the last one
            if self.look is not look or not answer or answer.get("error") != "busy":
                break
            await asyncio.sleep(BUSY_WAIT)
            if self.look is look:
                answer = await self.svc.link.request("judge", limit=WAIT, utf8=True, body=body)
        if self.look is not look:               # stopped, locked or lost meanwhile: nothing of this answer counts
            return
        if answer is None:
            if self.svc.link.bridge is not conn:
                return self.end(TEXT["link"], "link")
            self.end(TEXT["failed"], "timeout")  # no answer in time: the phone is told to stop what runs
            self.svc.spawn(self.send_stop())
            return
        if answer.get("ok") is True:
            marked = judge_words.read(answer.get("content"), answer.get("probs"), asked)
            if marked is None:
                return self.end(TEXT["failed"], "failed")
            code = "unknown" if answer.get("memory") == "unknown" else "ok"
            return self.finish(look, marked, code)
        code = answer.get("error") if isinstance(answer.get("error"), str) else ""
        if code == "stopped":
            return self.end(None, "stopped")
        self.end(PHONE_SAYS.get(code, TEXT["failed"]), code if code in PHONE_SAYS else "failed")

    def finish(self, look, marked, code="ok"):
        """The marks of the alerts that are marked (by their numbers in the question) and what the panel says."""
        self.look = None
        self.marks = {self.mark_of(*look["keys"][n - 1]) for n in marked}
        self.done = {"n": look["n"], "marked": len(marked), "more": look["more"], "at": look["at"]}
        note(code)
        self.svc.publish()

    def end(self, text, code):
        """A look that ended without a usable answer: `text` is what the panel says (None: nothing), `code` the log's word."""
        if self.look is None:
            return
        self.look = None
        self._cancel_fail_timer()
        self.failed = (text, time.monotonic()) if text else None
        if self.failed:
            self._schedule_fail_timer()
        note(code)
        self.svc.publish()

    def _cancel_fail_timer(self):
        if self.fail_timer is not None:
            self.fail_timer.cancel()
            self.fail_timer = None

    def _schedule_fail_timer(self):
        """Publish once when a failure's line has stood for FAILED_LIFE, so it clears at once, not at the next clock."""
        self._cancel_fail_timer()
        if self.failed is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self.fail_timer = loop.call_later(FAILED_LIFE, self._fail_expired)

    def _fail_expired(self):
        self.fail_timer = None
        if self.failed is None:
            return
        left = self.failed[1] + FAILED_LIFE - time.monotonic()
        if left > 0:
            try:
                self.fail_timer = asyncio.get_running_loop().call_later(left, self._fail_expired)
            except RuntimeError:
                pass
            return
        self.failed = None
        self.svc.publish()

    def halt(self):
        """The user's stop or this computer's lock: the look ends, and the phone is told to stop what runs."""
        self.end(None, "stopped")
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None
        if self.svc.link.bridge is not None:
            self.svc.spawn(self.send_stop())

    async def send_stop(self):
        with contextlib.suppress(Exception):
            await self.svc.link.request("judge-stop", limit=STOP_WAIT)

    # ---------- the alerts of the question, and what the state shows

    def model(self):
        part = self.svc.part("alerting")
        return getattr(part, "model", None)

    def pick(self, now):
        """The alerts a look asks about, newest first, as (alert, its row of the question), and whether some were left out."""
        m = self.model()
        if m is None:
            return [], False
        picked, used, more = [], 0, False
        for a in sorted(m.items.values(), key=lambda a: (a["when"] or 0, a["n"]), reverse=True):
            if not fits(a, m.silenced):
                continue
            t = a["when"] if a["when"] is not None else a["came"]
            row = {"n": len(picked) + 1, "app": a["app"], "title": a["title"], "text": a["text"],
                   "ago": judge_words.ago(t, now)}
            kept = judge_words.judged([row])        # the filter, as the question has it: the alert is in or it is out
            if not kept:
                continue
            size = len(judge_words.row(kept[0]).encode()) + 1
            if len(picked) == ASK_MAX or used + size > ROWS_MAX:
                more = True
                break
            picked.append((a, row))
            used += size
        return picked, more

    def can(self):
        """How many alerts a look would ask about: 0 while this computer is locked. Counted again only when something
        that decides it has changed, since a count reads every text."""
        if self.svc.locked() is not False:
            return 0
        m = self.model()
        if m is None:
            return 0
        key = (frozenset(m.silenced), tuple(
            (a["n"], a["id"], a["when"], a["came"], a["title"], a["text"], a["app"], a["pkg"], a["status"], a["held"],
             a["own"], bool(a["code"]), a["ongoing"], a["call"]) for a in m.items.values()))
        if key != self.seen:
            self.seen, self.count = key, len(self.pick(time.time())[0])
        return self.count

    def shown(self):
        if self.failed and time.monotonic() - self.failed[1] >= FAILED_LIFE:
            self.failed = None
            self._cancel_fail_timer()
        base = {"state": None, "can": self.can(), "n": 0, "marked": 0, "more": False, "at": 0, "text": None}
        if self.look:
            return {**base, "state": "looking", "n": self.look["n"], "at": self.look["at"]}
        if self.failed:
            return {**base, "state": "failed", "text": self.failed[0]}
        if self.done:
            return {**base, "state": "done", **self.done}
        return base

    def mark_of(self, pkg, title, text):
        return hashlib.sha256(self.salt + json.dumps([pkg, title, text], ensure_ascii=False).encode()).hexdigest()[:32]


def fits(a, silenced):
    """Which alerts a look may ask about: not login codes, calls, ongoing ones, the person's own message, silenced
    apps, alerts that have left the phone, answered ones, and those with neither title nor text."""
    return not (a["code"] or a["call"] or a["ongoing"] or a["own"] or a["held"] or a["pkg"] in silenced
                or a["status"] in ("sending", "sent") or not (a["title"] or a["text"]))
