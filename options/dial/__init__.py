# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A number from a tel: link goes to the phone's dialler, and never places a call.

A link first asks on a card for 60 s; only the press sends the number to the phone through the bridge's `dial`
verb. The number is in memory and on the cards only; there is no state, no file and no log line."""
import asyncio
import contextlib
import re
import secrets
import time
import unicodedata
from urllib.parse import unquote

import common
from parts import Part

TEXT = {
    "locked": "Unlock this computer first.",
    "number": "That isn't a phone number.",
    "no_route": "Can't reach your phone.",
    "failed": "That didn't work. Try again.",
    "old": common.LINK_TEXT["phone_old"],
    "late": "That has run out. Send it again.",
}
ASK_LIFE = 60
NUMBER = re.compile(r"\+?[0-9][0-9*#]{1,19}")
ASK_KEY = "dial:ask"
SAY_KEY = "dial:say"


def check_number(text):
    """The number for the phone's dialler from a tel: address, or None."""
    if not isinstance(text, str) or len(text) > 200:
        return None
    s = text.strip(" \t\r\n")
    if s[:4].lower() == "tel:":
        s = s[4:]
    s = unquote(s).split(";", 1)[0]               # once; then "; and what follows" is dropped
    s = re.sub(r"^([ ]*\+[0-9 .\-/]*)\([ ]*0[ ]*\)", r"\1", s)       # +44 (0)20 ...
    s = "".join(c for c in s if c not in "./()[]" and unicodedata.category(c) not in ("Zs", "Pd"))
    # a number starts with a digit (or + and a digit): a code that starts with * or # is refused
    if len(s) > 20 or not NUMBER.fullmatch(s):
        return None
    return s


class Refused(Exception):
    """A press that ends before the phone's dialler opens; why is a key of TEXT."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


class Option(Part):
    COMMANDS = ("dial",)

    def __init__(self, svc):
        super().__init__(svc)
        self.question = None            # {"n", "number", "until"} of the one card waiting for a press
        # a fresh 9-digit start per process: an old card's button cannot match a question after a restart
        self.n = secrets.randbelow(900_000_000) + 99_999_999
        self.timer = None               # ends the question after ASK_LIFE
        self.task = None                # the press that asks the phone

    # ---------- what the service asks

    def names(self):
        return ["dial"] if "dial" in self.svc.link.can["bridge"] else []

    def locked_changed(self):
        if self.svc.locked() is not False and self.question is not None:
            self.clear(close=True)

    async def stop(self):
        self.clear(close=True)
        self.close_card(SAY_KEY)
        task, self.task = self.task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.gather(task, return_exceptions=True)

    def command(self, cmd, said):
        match cmd:
            case ["dial", "number"]:
                return self.ask(said)
            case ["dial", "link", url]:
                return self.ask(url)
            case ["dial", ("yes" | "no") as verb, n]:
                return self.answer(verb, n)
        return False, "That command wasn't understood."

    # ---------- the question and its answer

    def ask(self, said):
        """A tel: link: validate the number and show the question; nothing goes to the phone yet."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        number = check_number(said)
        if number is None:
            self.fail(TEXT["number"])
            return False, TEXT["number"]
        if self.svc.link.connected() and "dial" not in self.svc.link.can["bridge"]:
            self.fail(TEXT["old"])
            return False, TEXT["old"]
        self.clear(close=True)
        self.n += 1
        if self.n > 999_999_999:
            self.n = secrets.randbelow(900_000_000) + 100_000_000
        n = self.n
        self.question = {"n": n, "number": number, "until": time.monotonic() + ASK_LIFE}
        self.timer = asyncio.get_running_loop().call_later(ASK_LIFE, self.expire, n)
        self.card(ASK_KEY, f"Call {number} on your phone?",
                  [{"label": "Open dialler", "cmd": ["dial", "yes", str(n)]},
                   {"label": "No", "cmd": ["dial", "no", str(n)]}],
                  timeout_ms=ASK_LIFE * 1000)
        return True, ""

    def answer(self, verb, n):
        """dial yes|no N: the press on the question card, or a late one."""
        if verb == "yes" and self.svc.locked() is not False:
            return False, TEXT["locked"]
        q = self.question
        if q is None or str(q["n"]) != n:
            self.fail(TEXT["late"])
            return False, TEXT["late"]
        if time.monotonic() > q["until"]:
            self.clear(close=True)
            self.fail(TEXT["late"])
            return False, TEXT["late"]
        if verb == "no":
            self.clear(close=True)
            return True, ""
        number = q["number"]
        self.clear(close=False)
        self.close_card(ASK_KEY)
        if not self.svc.link.connected():
            self.fail(TEXT["no_route"])
            return False, TEXT["no_route"]
        if "dial" not in self.svc.link.can["bridge"]:
            self.fail(TEXT["old"])
            return False, TEXT["old"]
        self.task = self.svc.spawn(self.dial(number))
        return True, ""

    def clear(self, close=True):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        had = self.question is not None
        self.question = None
        if close and had:
            self.close_card(ASK_KEY)

    def expire(self, n):
        if self.question is not None and self.question["n"] == n:
            self.question = None
            self.timer = None
            self.close_card(ASK_KEY)

    # ---------- the phone

    async def dial(self, number):
        try:
            locked = await self.ask_bridge("dial", number=number)
        except Refused as e:
            if e.why != "locked":
                self.fail(TEXT.get(e.why, TEXT["failed"]))
            return
        except Exception:
            self.fail(TEXT["failed"])
            return
        if self.svc.locked() is not False:
            return
        body = f"{number}\nUnlock your phone to see it." if locked else number
        self.card(SAY_KEY, body, [], headline="Ready to call on your phone")

    async def ask_bridge(self, verb, **what):
        """A verb that brings something up on the phone: is the phone locked?"""
        if self.svc.locked() is not False:
            raise Refused("locked")
        screen = self.svc.part("screen")
        leave = getattr(screen, "leave_app", None)
        if leave is not None:
            await leave()                           # an app window goes first: it keeps the phone's own screen dark
        if self.svc.locked() is not False:
            raise Refused("locked")
        # a phone that sleeps wakes first and starts the dialler then: it takes up to 12 s
        m = await self.svc.link.request(verb, limit=20, wake=not self.screen_open(), **what)
        if self.svc.locked() is not False:
            raise Refused("locked")
        if m is None:
            raise Refused("no_route")
        if m.get("ok") is not True:
            raise Refused("failed")
        return m.get("locked") is True

    def screen_open(self):
        """Whether the phone's window is open here: the phone then needs no wake-up."""
        screen = self.svc.part("screen")
        if screen is None:
            return False
        try:
            return (screen.state().get("screen") or {}).get("state") == "open"
        except Exception:
            return False

    # ---------- cards

    def fail(self, text):
        if self.svc.locked() is not False:
            return
        self.card(SAY_KEY, text, [])

    def card(self, key, body, buttons, timeout_ms=None, headline=None):
        """A card for a press here: loud (through Do Not Disturb) as svc.loud() names; none while locked."""
        if self.svc.locked() is not False:
            return
        part = self.svc.part("alerts")
        if part is None:
            return
        app = self.svc.part("alerting")
        name = self.svc.loud()
        if ((timeout_ms is not None or headline is not None)
                and app is not None and getattr(app, "model", None) is not None):
            d = app.model.popup(key, body, buttons, name)
            if timeout_ms is not None:
                d["timeout_ms"] = timeout_ms
            if headline is not None:
                d["headline"] = headline
            app.show_card(d)
        else:
            part.popup(key, body, buttons, name)

    def close_card(self, key):
        app = self.svc.part("alerting")
        popups = getattr(app, "popups", None) if app is not None else None
        if popups is not None:
            with contextlib.suppress(Exception):
                popups.close(key)
