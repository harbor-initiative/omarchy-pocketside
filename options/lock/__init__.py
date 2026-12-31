# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's lock: the picture runs only while the phone is unlocked and awake. Everything else is the card:
this part decides what `state.lock.card` says, and Window.qml draws it.

The phone's PIN goes from the command socket to the bridge's `unlock` for one try and is never kept. It is never
logged, written, put in the state, or given to another program. At rest this part has no timer and asks nothing."""
import asyncio
import contextlib
import ctypes
import resource
import time

from common import log
from parts import Part

LOOK = 0.5                      # how long a click waits to hear how the phone stands, when no line has said it
PAGE_LIMIT, UNLOCK_LIMIT = 6, 10
COVER = 0.6                     # the card is on the screen this long before the picture under it is stopped: it slides in
UNCOVER = 0.4                   # and stays this long under the picture that slides in over it: no bare desktop
WAIT_MOST = 86400
PR_SET_DUMPABLE = 4
KINDS = ("pin", "password", "pattern", "none")
ERRORS = ("wrong", "wait", "phone_only", "failed", "busy")      # the only words of the phone's that are logged

TEXT = {
    "locked": "Unlock this computer first.",
    "first": "Open your phone first.",
    "not_pin": "That isn't a PIN.",
}

libc = ctypes.CDLL(None, use_errno=True)


def is_pin(text):
    return isinstance(text, str) and 4 <= len(text) <= 32 and all(" " <= c <= "~" for c in text)


def whole(value, most):
    """A count from the phone: 0 to `most`, or None."""
    return min(value, most) if type(value) is int and value >= 0 else None


class Option(Part):
    COMMANDS = ("unlock",)

    def __init__(self, svc):
        super().__init__(svc)
        self.known = None               # (connection, {"locked", "awake"}): what it said last
        self.greeted = None             # the connection whose `can` has arrived
        self.hello = asyncio.Event()
        self.card = None
        self.kind = self.why = self.left = self.until = None
        self.n = 0                      # wrong tries, so that two in a row are seen
        self.turn = 0                   # counts closings: what was begun for an earlier window does nothing
        self.clicked = False            # the click of this window has been looked at
        self.for_alert = False
        self.passing = False            # a picture was let through: it is starting or up
        self.trying = None              # who the card is "opening" for: "typed"
        self.sent = False               # an `unlock` is on its way: one at a time
        self.woke = None                # the connection over which we woke the phone for a card
        self.page = None                # the task of `lock-page`
        self.cover_timer = self.wait_timer = self.uncover_timer = None
        self.step = 0                   # counts what the card was told: "ask", "opening", "ask" may be read as one
        self.alone = False              # the card came because the phone locked, not for a click
        self.failed = False             # the last typed PIN could not be tried: the card says so
        self.said = None                # last refusal shown on the card: {"n", "text"}
        self.said_n = 0

    def start(self):
        try:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
        except (OSError, ValueError):
            pass

    async def stop(self):
        self.turn += 1
        self.no_timers()
        self.card = self.until = self.trying = None
        self.passing = self.clicked = self.for_alert = self.alone = False
        self.said = None
        self.rest()
        self.svc.publish()

    # ---------- what the service asks

    def _screen(self):
        return self.svc.part("screen")

    def able(self):
        return "lock" in self.svc.link.can["bridge"]

    def names(self):
        return ["lock"] if self.able() else []

    def state(self):
        screen = self._screen()
        if screen is not None and not getattr(screen, "want", False):
            if self.card is not None or self.passing or self.clicked or self.woke is not None:
                self.unwanted(publish=False)
        if not self.able():
            return {"lock": None}
        locked_computer = self.svc.locked() is not False
        alert = self.card and (self.for_alert or (screen is not None and getattr(screen, "why", None) == "alert"))
        return {"lock": {
            "card": self.card, "kind": self.kind, "why": self.why, "until": self.until, "left": self.left,
            "for": "alert" if alert else None, "n": self.n, "failed": self.failed, "step": self.step,
            "alone": self.alone, "said": None if locked_computer else self.said}}

    def covering(self):
        return self.card is not None

    def stay_awake(self):
        self.woke = None

    def locked_changed(self):
        if self.svc.locked() is not False:
            self.said = None

    def connected(self, side):
        if side == "bridge":
            if self.greeted is not self.svc.link.bridge:
                self.kind = None
            self.greeted = self.svc.link.bridge
            self.hello.set()
            if self.able():
                self.svc.spawn(self.learn_kind())

    async def learn_kind(self):
        """Asked once a link: the card draws keys only when it knows the kind of lock, so a click must not have to
        wait for that. Nothing else is taken from this answer; how the phone stands is told by its `lock-seen` lines."""
        conn = self.svc.link.bridge
        m = await self.svc.link.request("lock-info")
        if m and m.get("ok") is True and conn is self.svc.link.bridge and m.get("kind") in KINDS:
            self.kind = m["kind"]
            self.svc.publish()

    def disconnected(self, side):
        if side == "bridge":
            self.known = self.greeted = self.kind = self.page = None

    def message(self, side, m):
        if side == "bridge" and m.get("type") == "lock-seen":
            said = [m.get(k) for k in ("locked", "awake", "secure")]
            if all(type(x) is bool for x in said):
                self.learn(*said)

    def command(self, cmd, said):
        match cmd:
            case ["unlock"]:
                return self.enter(said)
            case ["unlock", "wake"]:
                return self.wake()
        return super().command(cmd, said)

    def refuse(self, text):
        """A sentence for the card, kept in the state until the next change and never while locked."""
        if self.svc.locked() is False:
            self.said_n += 1
            self.said = {"n": self.said_n, "text": text}
            self.svc.publish()
        return False, text

    async def gate(self, why):
        while True:
            turn = self.turn
            go = await self.judge(why)
            if turn == self.turn:
                return go
            screen = self._screen()
            if screen is None or not screen.want:
                return False
            why = screen.why                  # closed and opened again while we waited: that is a new click

    def pictured(self):
        self.no_cover()
        if self.card and not self.passing:     # it locked or fell asleep while the picture was coming
            screen = self._screen()
            if screen is not None:
                screen.reask()
            return
        self.passing, self.woke, self.for_alert = True, None, False
        self.why = self.left = None
        if self.card and not self.uncover_timer:
            self.uncover_timer = asyncio.get_running_loop().call_later(UNCOVER, self.show, None)

    def unwanted(self, publish=True):
        self.turn += 1
        self.no_timers()
        self.passing = self.clicked = self.for_alert = False
        self.card = self.until = self.trying = self.said = None
        if not self.sent:                      # an `unlock` under way is let finish first
            self.rest()
        if publish:
            self.svc.publish()

    # ---------- how the phone stands

    def facts(self):
        return self.known[1] if self.known and self.known[0] is self.svc.link.bridge else None

    def learn(self, locked, awake, secure):
        before = self.facts()
        locked = locked and secure
        self.known = (self.svc.link.bridge, {"locked": locked, "awake": awake})
        if locked != bool(before and before["locked"]):
            self.svc.publish()
        screen = self._screen()
        if not self.able() or screen is None or not screen.want:
            return
        if self.passing and self.app():
            if locked:
                self.cover("ask")
        elif self.passing:
            if locked:
                self.cover("ask" if awake else "asleep")
            elif before and before["awake"] and not awake:
                self.cover("asleep")
        elif self.card:
            if not locked and (awake or self.card != "asleep"):
                self.open()                    # unlocked on the phone: the picture comes by itself
            elif not awake and self.card != "asleep":
                self.show("asleep", alone=self.alone)
            elif self.card == "asleep" and awake:
                self.show("ask")

    def ask_info(self, state=False):
        return self.svc.spawn(self.info(self.turn, state))

    async def info(self, turn, state):
        """`lock-info`: the card's kind, reason and limits. With `state`, how the phone stands is taken from it too:
        after an `unlock` without an answer the state is asked, the PIN is not sent again."""
        conn = self.svc.link.bridge
        m = await self.svc.link.request("lock-info")
        if not m or m.get("ok") is not True or conn is not self.svc.link.bridge:
            return None
        if m.get("kind") in KINDS:
            self.kind = m["kind"]
        if turn != self.turn:
            return None
        why = m.get("why") if m.get("why") in ("restart", "days") else None
        told = why, whole(m.get("left"), 4), whole(m.get("wait"), WAIT_MOST)
        locked, awake = m.get("locked"), m.get("awake")
        if type(locked) is bool and type(awake) is bool and (state or not self.facts()):
            self.learn(locked, awake, self.kind != "none")
        if self.card and not self.passing:
            self.limits(*told)
        return told

    def limits(self, why, left, wait):
        self.why, self.left = why, left
        if self.card in ("ask", "wrong") and not self.sent:
            if wait:
                return self.waiting(wait)
            if left == 0 or self.kind == "pattern":
                return self.show("phone_only")
        self.svc.publish()

    # ---------- the card

    def show(self, card, until=None, failed=False, alone=False):
        for t in (self.wait_timer, self.uncover_timer):
            if t:
                t.cancel()
        self.wait_timer = self.uncover_timer = None
        if card and not self.card:             # for as long as this card stands: its window reads it once
            self.alone = alone
        self.card, self.until, self.trying, self.failed = card, until, None, failed
        self.said = None
        self.step += 1
        self.svc.publish()

    def waiting(self, seconds):
        """Only the end is written down; the card counts down by itself."""
        self.show("wait", int(time.time()) + seconds)
        self.wait_timer = asyncio.get_running_loop().call_later(seconds, self.waited)

    def waited(self):
        self.wait_timer = None
        if self.card == "wait":
            self.show("ask")

    async def judge(self, why):
        """May the picture start? Also asked again, and by a stale kick: only the first ask of a window is a click."""
        svc, turn = self.svc, self.turn
        screen = self._screen()
        if svc.link.bridge and self.greeted is not svc.link.bridge:       # a click as the phone arrives: its `can` is coming
            self.hello.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.hello.wait(), LOOK)
        if not self.able():
            return True
        screen = self._screen()
        if turn != self.turn or screen is None or not screen.want:
            return False
        new, self.clicked = not self.clicked, True
        self.for_alert = self.for_alert or why == "alert"
        asked = None
        if new:
            self.why = self.left = None
            if not self.facts():
                asked = self.ask_info()
                await asyncio.wait({asked}, timeout=LOOK)
                if turn != self.turn or screen is None or not screen.want:
                    return False
        facts = self.facts()
        if facts and not facts["locked"] and (self.card != "asleep" or facts["awake"]):
            self.passing = True
            if self.card and self.card != "opening":
                self.show("opening")
            return True
        if self.card == "asleep":
            return False
        self.passing = False
        if not new:
            if self.card is None or self.card == "opening" and not self.trying and not self.sent:
                self.show("ask", alone=True)
            return False
        if self.sent:
            self.show("opening")               # an earlier window's `unlock` is still on its way
        else:
            self.begin()
        if not asked:
            self.ask_info()
        elif asked.done() and asked.result() and self.card:
            self.limits(*asked.result())
        return False

    def app(self):
        """An app window is wanted, not the phone's: Android's lock does not guard that one, apps does."""
        screen = self._screen()
        return screen is not None and getattr(screen, "app", None) is not None

    def begin(self):
        """What a click on a locked phone does once: the card asks and the phone brings up its PIN page."""
        self.show("ask")
        self.page = self.svc.spawn(self.ask_page(self.turn))

    async def ask_page(self, turn):
        conn = self.svc.link.bridge
        if turn != self.turn or not conn:
            return                             # closed before we got here: the phone stays asleep
        self.woke = conn
        m = await self.svc.link.request("lock-page", limit=PAGE_LIMIT)
        if turn != self.turn or conn is not self.svc.link.bridge or self.sent or self.passing:
            return
        if self.card in ("ask", "wrong", "opening") and (m is None or m.get("error") == "phone_only"):
            self.show("phone_only")

    def cover(self, card):
        """The phone locked or fell asleep under the picture: first the card, then the picture ends."""
        self.passing = False
        self.why = self.left = None
        self.show(card, alone=True)
        self.ask_info()
        self.cover_timer = asyncio.get_running_loop().call_later(COVER, self.end_picture)

    def end_picture(self):
        self.cover_timer = None
        if self.card and not self.passing:
            screen = self._screen()
            if screen is not None:
                screen.reask()

    def open(self):
        """The phone is open: the picture may come. The card stays until its first frame."""
        covered = self.cover_timer
        screen = self._screen()
        self.no_cover()
        self.passing = True
        if covered and screen is not None and getattr(screen, "phase", None) == "open":
            self.show(None)                    # the picture under the card was never stopped
            return
        self.show("opening")
        if not covered and screen is not None:
            screen.reask()

    def no_cover(self):
        if self.cover_timer:
            self.cover_timer.cancel()
            self.cover_timer = None

    def no_timers(self):
        self.no_cover()
        for t in (self.wait_timer, self.uncover_timer):
            if t:
                t.cancel()
        self.wait_timer = self.uncover_timer = None

    def rest(self, opened=False):
        """No window came of it: a phone that we woke goes back to sleep if it is still locked, or if we opened it."""
        conn, self.woke = self.woke, None
        facts = self.facts()
        if conn and conn is self.svc.link.bridge and (opened or not facts or facts["locked"]):
            self.svc.spawn(self.svc.link.request("sleep"))

    # ---------- the PIN

    def enter(self, said):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.able() or self.sent or self.card not in ("ask", "wrong"):
            return False, TEXT["first"]
        if not is_pin(said):
            return self.refuse(TEXT["not_pin"])
        self.show("opening")
        self.trying = "typed"
        self.svc.spawn(self.send(bytearray(said, "ascii"), "typed", self.turn))
        return True, ""

    async def send(self, pin, who, turn):
        """One `unlock` for one Enter. Nothing is ever sent a second time."""
        try:
            if self.page:
                await asyncio.wait({self.page})          # the phone does one thing at a time
            conn = self.svc.link.bridge
            if turn != self.turn or self.trying != who or self.card != "opening":
                return          # closed, unlocked by hand, something in the way, or a typed PIN took its place
            if not conn or self.sent or self.svc.locked() is not False:
                self.show("ask")
                return
            self.sent, self.woke = True, conn
            try:
                m = await self.svc.link.request("unlock", limit=UNLOCK_LIMIT, secret=pin.decode("ascii"))
            finally:
                self.sent = False
            self.answer(m if conn is self.svc.link.bridge else None, pin)
        finally:
            pin[:] = bytes(len(pin))

    def answer(self, m, pin):
        ok = bool(m) and m.get("ok") is True
        error = m.get("error") if m and not ok else None
        code = "opened" if ok else "no_answer" if m is None else error if error in ERRORS else "none"
        log("option_note", "lock", "try", code)
        if ok:
            facts = self.facts()
            if not facts or facts["locked"]:       # the line that says so may be behind the answer
                self.known = (self.svc.link.bridge, {"locked": False, "awake": True})
        elif error == "wrong":
            self.n += 1
            self.left = whole(m.get("left"), 4)
        screen = self._screen()
        if screen is None or not screen.want:
            self.rest(opened=ok and m.get("typed") is not False)
        elif self.card and not self.passing:
            if ok:
                self.open()
            elif error == "wrong":
                self.show("phone_only" if self.left == 0 else "wrong")
            elif error == "wait":
                self.waiting(whole(m.get("seconds"), WAIT_MOST) or 1)
            elif error == "phone_only":
                self.show("phone_only")
            else:
                self.show("ask", failed=True)
                if m is None:
                    self.ask_info(state=True)
        self.svc.publish()

    def wake(self):
        """The card's "Click to go on": a click like the first one."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        screen = self._screen()
        if not self.able() or screen is None or not screen.want:
            return False, TEXT["first"]
        again = self.card == "phone_only" and self.kind != "pattern" and self.left != 0      # the call may be over
        if self.card != "asleep" and not again:
            return True, ""                    # the second half of a double click
        facts = self.facts()
        if facts and not facts["locked"]:
            self.known = (self.svc.link.bridge, {"locked": False, "awake": True})     # the picture's start wakes it
            self.open()
        else:
            self.begin()
            self.ask_info()
        return True, ""
