# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""App windows: a click on an alert opens that app on a display of its own on the phone, shown here.
Android's lock does not guard such a display, so one rule here does, and whatever is unknown means no.

The wish is the latest click. While there is none, this part has no task and no timer.
"""
import asyncio
import contextlib
import secrets
import struct
import time

import common
import touch
from common import log
from parts import Part

FACTS_WAIT = 0.5                # for the bridge's first word on the phone's lock
TICK = 1
OPENED_LIMIT = 6
LATE_CLICK = 0.8                # a window that is closed takes a moment to go: a click just before its end was for a new one

TEXT = {
    "title": "Alerts open here",
    "unlock": "Unlock the computer first.",
    "no_phone": "Can't reach your phone. Check that it's on and nearby.",
    "old": common.LINK_TEXT["phone_old"],
    "first": "Open your phone first.",
    "elsewhere": "This app only opens on the phone.",
    "profile": "This app can't be opened here.",
    "couldnt": "Couldn't open it here.",
    "one_place": "This app can only be open in one place.",
    "used": "Your phone was used. Click again to go on.",
    "slept": "Your phone went to sleep. Click again to go on.",
    "ringing": "Your phone is ringing.",
    "left_out": "Alerts open here needs Pocketside's app on your phone. Put it in with: pocketside setup app",
}
ON_PHONE = tuple(TEXT[k] for k in ("old", "first", "elsewhere", "profile", "couldnt"))  # offers "Open on phone"
ENDED = {"used": TEXT["used"], "slept": TEXT["slept"], "call": TEXT["ringing"], "empty": None,
         "server": TEXT["couldnt"]}
RESULTS = {"elsewhere": TEXT["elsewhere"], "profile": TEXT["profile"]}     # any other failure: couldnt
WHY = ("used", "slept", "call", "empty", "server")

# scrcpy 5.0.1's control messages: nothing reaches the phone that is not named here
KEY, MSG_TEXT, TOUCH, SCROLL, BACK_OR_ON = 0, 1, 2, 3, 4
PLAIN = (7, 17)                 # close the panels, a fresh picture
# Only keys to write and move about with: Back, the letters, digits, signs, arrows, Enter, Escape and their like, F1 to
# F12, the number block. No other: home, power, search, assistant, call and mail act outside this window.
KEYS = frozenset((4, *range(7, 24), *range(29, 63), *range(66, 78), 81, 92, 93, *range(111, 116), 122, 123, 124,
                  *range(131, 164)))
META, ALT, TAB = 0x10000, 0x02, 61      # Alt+Tab is the phone's app switch, and Meta its shortcuts
HOVER = (7, 9, 10)              # a pointer passing over is not use
MESSAGE_MOST = 1 << 19


def verdict(computer, phone):
    """The one rule, to open a window and to keep it open: "no", "open" or "card" (the PIN is asked for). The first
    two say "locked"; only exactly False counts."""
    if computer is not False:
        return "no"
    if phone is False:
        return "open"
    return "card"


def quietly(look):
    try:
        return look()
    except Exception:
        return None


class Filter:
    """Between scrcpy and the phone, in the place of the writer to the phone. In doubt the connection is closed."""

    def __init__(self, writer, apps):
        self.writer, self.apps, self.closed = writer, apps, apps.closed
        self.buf, self.dead = bytearray(), False

    def write(self, data):
        if self.dead:
            return
        try:
            if self.closed != self.apps.closed or not self.apps.wish:       # the window this was for is over
                return self.close()
            self.buf += data
            out = bytearray()
            while self.buf:
                n = touch.length(self.buf)
                if n is None or n > MESSAGE_MOST:
                    raise ValueError
                if not n or len(self.buf) < n:
                    break
                out += self.message(bytes(self.buf[:n]))
                del self.buf[:n]
            if out:
                self.writer.write(bytes(out))
        except Exception:                           # its kind only: the bytes may be what was typed
            self.close()

    def message(self, m):
        kind = m[0]
        if kind == BACK_OR_ON:                      # scrcpy's own would also wake the phone
            kind, m = KEY, struct.pack(">BBIII", KEY, m[1], 4, 0, 0)
        if kind == KEY:
            if m[1] > 1:
                raise ValueError
            key, held = int.from_bytes(m[2:6], "big"), int.from_bytes(m[10:14], "big")
            if key not in KEYS or held & META or key == TAB and held & ALT:
                return b""
        elif kind not in (MSG_TEXT, TOUCH, SCROLL):
            if kind in PLAIN:
                return m
            raise ValueError("unknown message kind")
        if not (kind == TOUCH and m[1] in HOVER):
            self.apps.touched = self.apps.now()
        return m

    async def drain(self):
        if self.dead:
            raise ConnectionResetError
        await self.writer.drain()

    def close(self):
        self.dead = True
        self.buf.clear()
        self.writer.close()


class Option(Part):
    COMMANDS = ("app",)

    def __init__(self, svc):
        super().__init__(svc)
        self.now = time.monotonic
        self.n = 0                  # rises with every click and every closing
        self.closed = 0             # closings only: what was begun for a closed window does nothing
        self.wish = None            # {"id", "seen", "package", "n"}
        self.step = None            # "waiting", "card", "opening", "open"
        self.last = None            # what the rule said last
        self.ready = self.sent = None       # ids: the app-start whose display is there, the app-open on its way
        self.watcher = self.sender = self.timer = None
        self.kick = asyncio.Event()
        self.touched = self.clicked = 0.0
        self.turned_back = None     # the click for which the bridge found the phone locked, against what we knew
        self.told = set()           # apps that the "one place" sentence was said for

    # ---------- what is known

    def computer(self):
        return quietly(self.svc.locked)

    def phone_locked(self):
        """True when the phone is locked, False when it is not, None when unknown. A swipe-only lock is no lock."""
        phone = getattr(getattr(self.svc, "link", None), "phone", None)
        if not isinstance(phone, dict):
            return None
        if phone.get("locked") is False or phone.get("secure") is False:
            return False
        if phone.get("locked") is True:
            return True
        return None

    async def rule(self):
        """The rule with everything asked afresh."""
        closed = self.closed
        said = verdict(self.computer(), self.phone_locked())
        if closed == self.closed:
            self.last = said
        return said

    async def ok(self):
        """Asked by the service directly before `app-start` (parts.may_app). Anything but "open" closes there."""
        closed = self.closed
        said = await self.rule()
        if closed != self.closed or not self.wish:
            return "no"
        if said == "open" and self.step != "open":
            self.step = "opening"
        elif said == "card":
            self.say(TEXT["first"], self.wish)
        return said

    # ---------- what the service asks

    def offered(self):
        if getattr(self.svc, "setting", lambda k: True)("alerts") is False:
            return False
        can = getattr(getattr(self.svc, "link", None), "can", {}) or {}
        return "apps" in can.get("bridge", ()) and "apps" in can.get("app", ())

    def names(self):
        return ["apps"] if self.offered() else []

    def open_command(self, alert, seen):
        if not self.offered():
            return None
        return ["app", "open", alert, seen] if seen else ["app", "open", alert]

    def state(self):
        if self.computer() is not False or not self.wish:
            return {"apps": None}
        w = self.wish
        return {"apps": {"state": self.step, "id": w["id"], "n": w["n"]}}

    def connected(self, side):
        self.svc.publish()

    def disconnected(self, side):
        if side == "app":
            screen = self.svc.part("screen")
            if screen is not None and getattr(screen, "app", None) is not None:
                screen.lost()
            self.drop()
        else:
            self.drop()             # the screen says that it lost the phone, and closes itself
        self.svc.publish()

    def option_changed(self, name):
        if name == "alerts":
            self.svc.publish()

    def locked_changed(self):
        if self.computer() is not False and self.wish:
            self.close(code="locked")

    def unwanted(self):
        """The screen ended a window. An older window ending under a newer wish leaves the newer one alone."""
        screen = self.svc.part("screen")
        if (screen is not None and getattr(screen, "ending", None) is not None
                and getattr(screen, "app", None) is not None and getattr(screen, "want", False)):
            return
        self.drop()

    async def stop(self):
        self.drop()
        screen = self.svc.part("screen")
        leave = getattr(screen, "leave_app", None)
        if screen is not None and getattr(screen, "app", None) is not None and leave is not None:
            await leave()

    def command(self, cmd, said):
        if cmd[:1] != ["app"]:
            return super().command(cmd, said)
        if self.svc.setting("alerts") is False:
            return False, TEXT["left_out"]
        match cmd:
            case ["app", "open", alert, *seen] if len(seen) <= 1:
                screen = self.svc.part("screen")
                if (screen is not None and getattr(screen, "want", False)
                        and getattr(screen, "app", None) is None):
                    # the phone's window is up: the alert opens there, as the core's "Open" does
                    return self.svc.parts.command(["alert", "open", alert, *seen], None)
                return self.click(alert, seen[0] if seen else None)
            case ["app", "close"]:
                self.close()
                return True, ""
        return super().command(cmd, said)

    def newer(self, wish):
        late = self.wish and self.wish is not wish and self.now() - self.clicked < LATE_CLICK
        return self.wish if late else None

    def refused(self, error):
        if self.wish:
            self.close(TEXT["ringing"] if error == "call" else TEXT["couldnt"],
                       code=error if error == "call" else "failed")

    def guard(self, writer):
        return Filter(writer, self)

    def message(self, side, m):
        if side != "bridge":
            return
        kind = m.get("type")
        if kind == "opened":
            if self.sent and m.get("of") == self.sent:
                self.opened(m.get("result"), m.get("moved"))
        elif kind in ("app-ready", "screen-ended") and self.wish:
            screen = self.svc.part("screen")
            s = getattr(screen, "session", None)
            if not (screen is not None and getattr(screen, "app", None) is not None and s
                    and s.get("app") is not None and m.get("of") == s.get("rid")):
                return
            if kind == "screen-ended":
                why = m.get("why")
                code = why if why in WHY else "server"
                self.close(ENDED.get(why, TEXT["couldnt"]) if isinstance(why, str) else TEXT["couldnt"], code=code)
            elif getattr(screen, "ending", None) is None and self.ready != s.get("rid"):
                self.ready = s.get("rid")
                self.show("opening")
                self.go()

    # ---------- the click and the way to the window

    def click(self, alert, seen):
        """(accepted, sentence) at once; a refusal is said in a pop-up too."""
        svc = self.svc
        if self.computer() is not False:
            return False, TEXT["unlock"]
        alerting = svc.part("alerting")
        if not svc.link.bridge or alerting is None or not alerting.connected():
            return self.refuse(TEXT["no_phone"])
        found, sentence = alerting.model.window(alert, seen)
        if not self.offered():
            return self.refuse(TEXT["old"], {"id": alert, "seen": seen or (found or {}).get("seen") or "-"})
        if not found:
            return self.refuse(sentence)
        self.clicked = self.now()
        screen = svc.part("screen")
        there = bool(self.wish and screen is not None and getattr(screen, "want", False)
                     and getattr(screen, "app", None) is not None)
        if not there:
            self.close()            # nothing of an earlier window stays
        self.n += 1
        self.wish = {"id": found["alert"], "seen": found["seen"], "package": found["package"], "n": self.n}
        if there:                   # a window, a card or a wait: the latest click is the one
            self.sent = None
            self.disarm()
            screen.show_app(self.wish)
            if self.up():
                self.step = "opening"
                self.go()
        else:
            self.step = "waiting"
            self.watcher = svc.spawn(self.watch())
            screen.show_app(self.wish)
        svc.publish()
        return True, ""

    async def gate(self, why):
        while True:
            screen = self.svc.part("screen")
            if screen is None or getattr(screen, "app", None) is None:
                return True
            if not self.wish:
                self.close()
                return False
            closed = self.closed
            go = await self.judge()
            if closed == self.closed:
                return go
            if screen is None or not getattr(screen, "want", False):
                return False        # else: closed and clicked again while we waited, a new window

    async def judge(self):
        """May this window start, or stand as a card? False: it was refused, or closed meanwhile."""
        closed, loop = self.closed, asyncio.get_running_loop()
        self.ready = self.sent = None
        self.disarm()
        standing = self.step == "card"              # its card is up: nothing to wait for before showing one
        if not standing:
            self.step = "waiting"
        said = await self.rule()
        if closed == self.closed and said == "card":
            able = "lock" in self.svc.parts.ready()
            end = loop.time() + FACTS_WAIT
            while able and closed == self.closed and self.phone_locked() is None and loop.time() < end:
                await asyncio.sleep(0.05)
            if closed == self.closed:
                if not able or self.phone_locked() is None:
                    self.close(TEXT["first"], code="locked")
                    return False
                said = await self.rule()
        if closed != self.closed:
            return False
        if said == "no":
            self.close(code="locked")
            return False
        self.show("opening" if said == "open" else "card")
        return True

    def up(self):
        """Is the display of the window that is there now ready for a link?"""
        screen = self.svc.part("screen")
        if screen is None:
            return False
        rid = screen.app_rid() if hasattr(screen, "app_rid") else None
        return bool(self.ready and rid and rid == self.ready and self.wish)

    def go(self):
        if self.up() and (not self.sender or self.sender.done()):
            self.sender = self.svc.spawn(self.send())

    async def send(self):
        """`app-open`, one at a time, each after a fresh ask. A click meanwhile is sent after it."""
        closed = self.closed
        while closed == self.closed and self.up():
            meant = self.n, self.ready
            said = await self.rule()
            if closed != self.closed:
                return
            if meant != (self.n, self.ready):
                continue
            if said == "no":
                return self.close(code="locked")
            if said == "card":              # the phone locked since the window came: the gate puts the card up
                self.ready = None
                screen = self.svc.part("screen")
                if screen is not None:
                    screen.reask()
                return
            if not self.up():
                return
            rid = self.sent = secrets.token_hex(16)
            self.touched = self.now()
            self.disarm()
            self.timer = asyncio.get_running_loop().call_later(OPENED_LIMIT, self.late, rid)
            self.show("opening")
            w = self.wish
            m = await self.svc.link.request("app-open", rid=rid,
                                            open={"alert": w["id"], "seen": w["seen"], "package": w["package"]})
            if closed != self.closed:
                return
            if meant[0] != self.n:
                continue
            if self.sent == rid and not (m and m.get("ok") is True):
                self.close(TEXT["couldnt"], code="failed")
            return

    def opened(self, result, moved):
        if self.computer() is not False:
            return self.close(code="locked")
        self.sent = None
        self.disarm()
        if result == "locked":              # it locked while the app was on its way: the gate puts the card up
            self.ready = None
            if self.turned_back == self.wish["n"]:      # once for a click: no going round without the lock's own word
                return self.close(TEXT["first"], code="locked")
            self.turned_back = self.wish["n"]
            screen = self.svc.part("screen")
            if screen is not None:
                screen.reask()
            return
        if result not in ("ok", "gone"):
            code = result if result in ("elsewhere", "profile", "locked") else "failed"
            return self.close(RESULTS.get(result, TEXT["couldnt"]) if isinstance(result, str) else TEXT["couldnt"],
                              code=code)
        self.show("open")
        if moved is True and self.wish["package"] not in self.told:
            self.told.add(self.wish["package"])
            self.say(TEXT["one_place"])

    def late(self, rid):
        if rid == self.sent:
            self.close(TEXT["couldnt"], code="late")

    # ---------- while there is a wish

    async def watch(self):
        closed = self.closed
        while closed == self.closed:
            self.kick.clear()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.kick.wait(), TICK)
            if closed != self.closed:
                return
            try:
                self.check()
            except Exception as e:
                self.svc.parts.fault("apps", "watch", e)
                self.close()

    def check(self):
        """Does the rule still hold? On an open phone a card or a locked picture asks the gates again."""
        screen = self.svc.part("screen")
        if (screen is None or not getattr(screen, "want", False) or getattr(screen, "app", None) is None
                or self.computer() is not False):
            return self.close(code="locked" if self.computer() is not False else None)
        locked = self.phone_locked()
        if locked is False:                          # the phone is open: a card or a waiting picture goes on
            if self.step == "card" or getattr(screen, "phase", None) == "locked":
                screen.reask()
            return
        if self.step not in ("opening", "open"):
            return
        if locked is not False:                      # locked, or its lock unknown: the card, or nothing
            if not self.svc.parts.covering():
                return self.close(TEXT["first"], code="locked")
            self.sent = None
            self.disarm()
            return self.show("card")

    # ---------- the end

    def show(self, step):
        self.step = step
        self.svc.publish()

    def disarm(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def drop(self):
        """The wish and everything that runs for it."""
        self.n += 1
        self.closed += 1
        self.wish = self.step = self.last = self.ready = self.sent = None
        self.disarm()
        for task in (self.watcher, self.sender):
            if task:
                task.cancel()
        self.watcher = self.sender = None

    def close(self, sentence=None, code=None):
        if code:
            log("option_note", "apps", "closed", code)
        if sentence:
            self.say(sentence, self.wish)
        had = self.wish is not None
        self.drop()
        screen = self.svc.part("screen")
        if screen is not None and getattr(screen, "want", False) and getattr(screen, "app", None) is not None:
            screen.set_want(False, "click")
        self.svc.publish()
        return had

    def refuse(self, sentence, wish=None):
        self.say(sentence, wish)
        return False, sentence

    def say(self, sentence, wish=None):
        """A pop-up of ours. Never over a locked computer, and never in the way of closing."""
        if self.computer() is not False:
            return
        buttons = []
        if wish and sentence in ON_PHONE:
            buttons = [{"label": "Open on phone", "cmd": ["alert", "open", wish["id"], wish["seen"]]}]
        alerts = self.svc.part("alerts")
        if alerts is None:
            return
        with contextlib.suppress(Exception):
            alerts.popup("apps", sentence, buttons, None)
