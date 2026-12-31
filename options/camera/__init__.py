# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone as a camera of this computer. The phone's camera opens only while the user's `on` stands, this computer is
unlocked, both links are there, and the sign on this screen has been seen first. Nothing runs while it is off: no
task, no timer, no process.

One life at a time (`Option.run`, one task). Its states:
  OFF      nothing runs. Also after an end, while the program may still stay dark for those who look at it.
  STARTING a ping, `on` in the state, the sign seen on the screen, the program (built when missing or older than its
           source, checked for VA-API, started in its box), the notice on the phone, a ticket, camera-start, the
           phone's data stream, and the first picture within 8 s.
  LIVE     pictures flow. The keeper (beat every 2 s, the sign every 3 s, the timers) and the stream and the phone's
           messages post signals.
  BREAK    dark first, then camera-stop and the notice off. It starts again by itself while `on` stands: after the bridge
           comes back (`link`), after 2, 5 and 10 s (`taken`, the fourth one ends it), at once (`failed`, `dark`, `stall`
           and a program that died once). Twice `failed` or `stall` within 30 s ends it.
  END      dark first, then camera-stop and the notice off, then the words; the program stays dark while it is looked at.
A signal (`signal`) comes from any task and is read after the next wait (`look`): an end outranks a break. Every end and
break takes back what was done. Times are on CLOCK_BOOTTIME, so a sleep counts."""
import asyncio
import contextlib
import hashlib
import json
import os
import shutil
import struct
import time
from pathlib import Path

import bus
import common
from common import log
from parts import Part

VERSION = "5.0.1"                       # the scrcpy server the phone runs: the same one as the window's
FRAME = (1280, 720)
MAX_PACKET = 4 << 20
LINE = 256                              # longest note of the program; a longer one ends it as broken
MARK = "pocketside-camera"              # the namespace of the sign on this screen, on layer 3 (overlay)
PORTAL = "org.freedesktop.impl.portal.PermissionStore"
PORTAL_PATH = "/org/freedesktop/impl/portal/PermissionStore"
BROWSERS = {"firefox": "firefox", "chrome": "google-chrome"}     # the name in the panel -> the app's id in the store
OPTION = Path(__file__).resolve().parent
PROGRAM = common.DATA / "camera" / "pocketside-camera"
BUILD = OPTION / "build.sh"
SOURCE = OPTION / "pocketside-camera.c"
HASH = PROGRAM.parent / "source.sha256"
BWRAP = shutil.which("bwrap")
# seconds; the keeper and the life use these
TIMES = {"ping": 3, "notice": 3, "mark": 3, "look": 0.2, "build": 60, "chip": 10, "start": 6, "ticket": 10,
         "picture": 8, "pipe": 1, "beat": 2, "beat_wait": 4, "watch": 3,
         "nobody": 120, "link": 120, "app": 20, "two": 7200, "ask": 60, "twice": 30, "linger": 3600,
         "after_look": 3, "stop": 4, "cause": 1, "again": 1, "stall": 5, "taken": (2, 5, 10), "held": 10}
TEXT = {
    "locked": "Unlock this computer first.",
    "reach": "Can't reach your phone.",
    "old": common.LINK_TEXT["phone_old"],
    "data": "For the camera, put your phone and this computer on the same Wi-Fi.",
    "program": "The camera couldn't start on this computer. Try again.",
    "chip": "This computer's graphics chip can't decode the camera picture, so the camera stays off.",
    "notice": "Your phone couldn't show that its camera is in use, so it stays off.",
    "sign": "The “Phone camera on” note couldn't be shown on this screen, so the camera is off.",
    "didnt": "Your phone's camera didn't start.",
    "nobody": "Your phone's camera is off: nothing was using it.",
    "gone": "Your phone's camera is off: your phone can't be reached.",
    "taken": "Another app on your phone took the camera.",
    "policy": "Your phone doesn't allow the camera right now.",
    "hot": "Your phone is too warm for the camera.",
    "low": "Your phone's battery is too low for the camera.",
    "two": "Your phone's camera is off after 2 hours.",
    "broke": "Your phone's camera stopped working. Try again.",
    "lock": "Your phone's camera was switched off when this computer locked.",
    "forget": "That didn't work. Try again.",
}
REFUSED = {"locked": TEXT["locked"], "reach": TEXT["reach"], "old": TEXT["old"], "data": TEXT["data"]}
START_CODES = {"no_notice": ("notice", TEXT["notice"]), "hot": ("hot", TEXT["hot"]), "low": ("low", TEXT["low"])}
CODES = {"locked", "reach", "old", "data", "program", "chip", "sign", "notice", "didnt", "stop", "nobody", "gone",
         "taken", "policy", "hot", "low", "two", "broke", "lock"}
BREAK_CODES = {"link": "gone", "taken": "taken", "failed": "broke", "pipe": "broke", "stall": "broke",
               "program": "program", "dark": "none"}


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def note(event, code=None):
    """One option_note line for the camera, with only the closed words of its table."""
    log("option_note", "camera", event, code if code in CODES else "none")


class Halt(Exception):
    """The life ends or breaks here. `kind` is "end" or "break"; `why` is the word of the log; `words` the user's."""

    def __init__(self, kind, why, words=None):
        super().__init__(why)
        self.kind, self.why, self.words = kind, why, words


def kept():
    """What stays for next time: which camera, and whether the page about the browsers was seen."""
    try:
        p = common.STATE / "camera.json"
        d = json.loads(p.read_text()) if p.stat().st_size <= 1024 else {}
        return "front" if d.get("facing") == "front" else "back", d.get("told") is True
    except (OSError, ValueError, AttributeError):
        return "back", False


def mark_up(text):
    """Whether the sign is on some screen's overlay in `hyprctl layers -j`, and big enough to be seen. Anything else is
    not: it fails closed. (The name alone is no proof against a program of this user; the phone's own notice is.)"""
    try:
        d = json.loads(text)
        return any(layer.get("namespace") == MARK and layer["w"] >= 24 and layer["h"] >= 16
                   for screen in d.values() for layer in screen["levels"].get("3", []))
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):   # json gives up on very deep nesting
        return False


def source_hash():
    """The digest of the C source and its build script: a change means the program is rebuilt."""
    h = hashlib.sha256()
    for p in (SOURCE, BUILD):
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def stale():
    """The program is missing, or built from another source than this one."""
    try:
        if not PROGRAM.exists():
            return True
        return HASH.read_text().strip() != source_hash()
    except OSError:
        return True


def box_command(args, data_dir=None, runtime=None):
    """The command that runs the decoder, or its --check, inside bubblewrap; None without bwrap."""
    if not BWRAP:
        return None
    data_dir = Path(data_dir) if data_dir is not None else PROGRAM.parent
    runtime = Path(runtime) if runtime is not None else common.RUN.parent
    return [BWRAP, "--unshare-all", "--new-session", "--clearenv",
            "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64",
            "--symlink", "usr/bin", "/bin",
            "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
            "--proc", "/proc", "--dev", "/dev",
            "--dev-bind", "/dev/dri", "/dev/dri",
            "--ro-bind", "/sys", "/sys",
            "--tmpfs", "/tmp",
            "--ro-bind", str(data_dir), "/app",
            "--bind", str(runtime / "pipewire-0"), str(runtime / "pipewire-0"),
            "--setenv", "XDG_RUNTIME_DIR", str(runtime),
            "/app/pocketside-camera", *args]


def chip_verdict(text):
    """The decoder's --check answer: "ok", "no", or None when it said neither."""
    lines = [x.strip() for x in (text or "").splitlines()]
    return "ok" if "chip ok" in lines else "no" if "chip no" in lines else None


class Option(Part):
    COMMANDS = ("camera",)

    def __init__(self, svc):
        super().__init__(svc)
        self.facing, self.told = kept()     # "back" or "front", and the page was seen; the rest is for one run only
        self.turn = 0                       # quarter turns clockwise for the picture: camera-up, or `turn`
        self.wish = False                   # the user's `on` stands (`off` clears it at once)
        self.over = None                    # the phone's connection that this start goes over
        self.on = False                     # in the state: from after the ping until the end
        self.life = None                    # the one task of a life
        self.note = None                    # (kind, why, words) from a signal, read by `look`
        self.wake = asyncio.Event()         # set with `note`: the life looks
        self.tick = asyncio.Event()         # the keeper looks at its timers again
        self.linkev = asyncio.Event()       # set while both links are there
        self.pic = asyncio.Event()          # the program has a picture on
        self.look_ev = asyncio.Event()      # the program's look changed: the linger looks again
        self.proc = None                    # the program (kept dark after an end, while looked at)
        self.epoch = 0                      # one number for each try: a signal of an older one is none
        self.phase = "off"                  # starting | live | link | taken | dark | off: what the panel says
        self.wait = None                    # the wait before the next start: "link" or seconds
        self.live = False                   # the program's picture is on
        self.looked = False                 # the program's: a program looks at the picture
        self.open_now = False               # the phone's camera server runs: beats are asked
        self.asking = False                 # 2 hours: the question is on the mark
        self.ask_at = None
        self.denied = []                    # the browsers whose answer to the camera question is no
        self.since = None                   # epoch seconds of the `on`, for the state
        self.since_boot = None              # the same on CLOCK_BOOTTIME, for the timers and the log
        self.unlooked = None                # CLOCK_BOOTTIME since nobody looked
        self.link_since = self.app_since = None
        self.noticed = True                 # the notice may stand on the phone, also from the run before: it goes at the
                                            # end, or when the app is back
        self.lock_off = False               # switched off by the lock: the sentence comes after unlocking
        self.came = None                    # the ticket of the phone's stream, while one is asked for
        self.keeper_task = self.pump_task = self.linger_task = None
        self.taken = self.deaths = self.pictures = self.ended_n = 0
        self.fails, self.links = [], []
        self.again = False                  # this start is not the first of its life
        self.gap = None                     # open false from the phone: a break unless it says camera-ended
        self.clicked = None                 # monotonic time of the `on`, for the log of the first picture
        self.quickest = None                # the smallest (arrival - the phone's time stamp) of this stream, in ms
        self.heard = None                   # CLOCK_BOOTTIME of the last piece of the phone's stream, while it is read
        self.behind = []                    # a second's worth of pictures apart: how much later than the quickest

    # ---------- what the service asks

    def able(self):
        """Both sides of the phone can."""
        can = self.svc.link.can
        return "camera" in can["bridge"] and "camera" in can["app"]

    def offered(self):
        """The menu has it: while it is on, or when the phone can start it."""
        return self.on or self.able()

    def names(self):
        return ["camera"] if self.offered() else []

    def state(self):
        if not self.offered():                      # while it is on the sign stands, also while a link is away
            return {"camera": None}
        # a picture that is up is no reason: the phase follows the picture a moment later, so `live` is checked too
        locked = self.svc.locked() is not False
        on = self.on and not locked
        live = self.live and not locked
        why = None if not on or live or self.phase in ("live", "off") else self.phase
        return {"camera": {"on": on, "live": live, "used": self.looked, "facing": self.facing,
                           "ask": self.asking, "why": why, "since": self.since, "denied": self.denied,
                           "told": self.told}}

    def alerting(self):
        return self.svc.part("alerting")

    def linked(self):
        """Both links: the bridge, and the alerts app (which says that it can show the notice)."""
        part = self.alerting()
        return (self.svc.link.bridge is not None and part is not None and part.connected()
                and "camera" in self.svc.link.can["app"])

    async def ask_app(self, do, limit, **kw):
        part = self.alerting()
        return None if part is None else await part.ask(do, limit=limit, **kw)

    def link_changed(self):
        if self.linked():
            self.linkev.set()
        else:
            self.linkev.clear()
        self.tick.set()

    def connected(self, side):
        if side == "bridge":
            self.link_since = None
        else:
            self.app_since = None
            if self.life is None and self.noticed and "camera" in self.svc.link.can["app"]:
                self.svc.spawn(self.notice_off(TIMES["stop"], idle=True))   # its notice may still say "in use"
        self.link_changed()

    def disconnected(self, side):
        if side == "bridge":
            self.open_now = False
            self.link_since = boottime()
            self.signal("break", "link")
        else:
            self.app_since = boottime()
        self.link_changed()

    def locked_changed(self):
        if self.svc.locked() is not False:          # locked, or not known: as good as locked
            self.away("lock")
        elif self.lock_off:
            self.lock_off = False
            self.svc.tell(TEXT["lock"])

    def woke(self):
        self.away("lock")                           # the sleep: the same as a lock
        if self.svc.locked() is False:
            self.locked_changed()                   # nothing will be unlocked: the sentence comes now

    def away(self, why):
        """The lock or the sleep ends it, and nothing starts it again by itself."""
        if self.wish:
            self.lock_off, self.wish = True, False
            self.signal("end", why)

    def message(self, side, m):
        kind = m.get("type")
        if side == "app":
            if kind == "camera" and m.get("stop") is True:      # Stop on the phone: it ends whatever is on, even late
                self.wish = False                               # also when the life has not looked for a signal yet
                self.signal("end", "stop")
        elif kind == "camera-ended":
            self.ended(m.get("why"))
        elif kind == "camera-up":
            self.up(m.get("turn"))

    def command(self, cmd, said):
        match cmd:
            case ["camera", "off"]:
                if self.wish:
                    self.wish = False
                    self.signal("end", "off")
                return True, ""
            case ["camera", "told"]:
                if not self.told:
                    self.told = True
                    self.keep()
                self.svc.spawn(self.denied_now())
                self.svc.publish()
                return True, ""
            case ["camera", "on"]:
                return self.on_command()
            case ["camera", ("front" | "back") as facing]:
                return self.face(facing)
            case ["camera", "turn"]:
                why = self.refusal(False)
                if why:
                    return False, REFUSED[why]
                if self.wish:
                    self.turn = (self.turn + 1) % 4
                    self.put(b"T", bytes([self.turn]))
                return True, ""
            case ["camera", "keep"]:
                why = self.refusal(False)
                if why:
                    return False, REFUSED[why]
                if self.wish:
                    self.asking, self.since_boot = False, boottime()
                    self.tick.set()
                    self.svc.publish()
                return True, ""
            case ["camera", ("again-firefox" | "again-chrome") as name]:
                why = self.refusal(False)
                if why:
                    return False, REFUSED[why]
                self.svc.spawn(self.forget(BROWSERS[name[6:]]))
                return True, ""
        return super().command(cmd, said)

    # ---------- commands

    def refusal(self, phone):
        """Why a command is refused now, as a key of REFUSED, or None. `phone`: the phone must be there for it."""
        if self.svc.locked() is not False:
            return "locked"
        if not phone:
            return None
        part = self.alerting()
        if self.svc.link.bridge is None or part is None or not part.connected():
            return "reach"
        if not self.able():
            return "old"
        if not self.svc.link.at_home():
            return "data"
        return None

    def on_command(self):
        if self.wish:
            return True, ""
        why = self.refusal(True)
        if why:
            note("refused", why)
            return False, REFUSED[why]
        self.wish = True
        if self.life is None:
            self.life = self.svc.spawn(self.run())
        return True, ""

    def face(self, facing):
        why = self.refusal(self.wish)
        if why:
            return False, REFUSED[why]
        if facing != self.facing:
            self.facing = facing
            self.keep()
            if self.on:                              # before that nothing is open yet: the start takes the new one
                self.signal("break", "dark")         # dark for a moment, then the other camera
            self.svc.publish()
        return True, ""

    def keep(self):
        with contextlib.suppress(OSError):
            common.private_dir(common.STATE)
            common.write_file(common.STATE / "camera.json", json.dumps({"facing": self.facing, "told": self.told}))

    async def forget(self, app):
        """Takes back one browser's answer to the camera question: that entry only."""
        if await self.store("DeletePermission", "sss", "devices", "camera", app) is None:
            self.svc.tell(TEXT["forget"])
        await self.denied_now()

    async def denied_now(self):
        """The browsers (their ids in the store) whose answer is no: the permission store on the session bus, 2 s. No answer: none."""
        got = await self.store("Lookup", "ss", "devices", "camera")
        names = []
        if isinstance(got, list) and got and isinstance(got[0], dict):
            for name, app in BROWSERS.items():
                answer = got[0].get(app)
                if isinstance(answer, list) and answer[:1] == ["no"]:
                    names.append(app)                    # the store's own name, as Safe.js wants it
        self.denied = names
        self.svc.publish()

    async def store(self, method, signature, *args):
        """One call to the permission store: its answer (a list), or None when the bus does not answer."""
        address = bus.session_address()
        if not address:
            return None
        b = bus.Bus(address)
        try:
            await asyncio.wait_for(b.connect(), 2)
            return await b.call(PORTAL, PORTAL_PATH, PORTAL, method, signature, *args, timeout=2)
        except (OSError, asyncio.TimeoutError, bus.DBusError, ValueError, TypeError, IndexError, AttributeError):
            return None
        finally:
            b.close()

    def up(self, turn):
        """The phone's picture is upright after `turn` quarter turns. A value that does not fit counts as a failed stream."""
        if not self.wish:
            return
        if type(turn) is not int or not 0 <= turn <= 3:
            return self.signal("break", "failed")
        self.turn = turn
        self.put(b"T", bytes([turn]))

    def ended(self, why):
        """The phone ended its camera by itself. A reason the table does not name counts as a failure."""
        if not self.wish:
            return
        self.ended_n += 1
        match why:
            case "taken":
                self.signal("break", "taken")
            case "off":
                self.signal("end", "policy", TEXT["policy"])
            case "stopped":
                self.signal("end", "stopped")
            case "hot" | "low" as word:
                self.signal("end", word, TEXT[word])
            case _:
                self.signal("break", "failed")

    # ---------- signals, the look, the wait

    def signal(self, kind, why, words=None, epoch=None):
        """From any task: the life reads it after its next wait. An end outranks a break; the first break stays."""
        if self.life is None or (epoch is not None and epoch != self.epoch):
            return
        if self.note is not None and (self.note[0] == "end" or kind == "break"):
            return
        self.note = (kind, why, words)
        self.wake.set()

    def look(self, app=True, link=True):
        """After every wait: a signal ends or breaks it; still wanted, unlocked, both links there. `app` False: the
        picture is on, and the app's link may be away for a moment (the keeper counts it). `link` False: a lost link is
        what is being waited out."""
        note, self.note = self.note, None
        self.wake.clear()
        if note is not None:
            raise Halt(*note)
        if not self.wish:
            raise Halt("end", "off")
        if self.svc.locked() is not False:
            self.lock_off, self.wish = True, False
            raise Halt("end", "lock")
        if link and (self.svc.link.bridge is None or (app and not self.linked())):
            raise Halt("break", "link")

    async def until(self, aw, limit):
        """`aw` (a coroutine or a future) for up to `limit` s: (True, its result) when it came, else (False, None). A
        signal ends the wait at once. The caller looks (`look`) after every wait."""
        task = asyncio.ensure_future(aw)
        waker = asyncio.ensure_future(self.wake.wait())
        try:
            if self.note is None:
                await asyncio.wait({task, waker}, timeout=limit, return_when=asyncio.FIRST_COMPLETED)
        finally:
            waker.cancel()
            if not task.done():
                task.cancel()
        if task.done() and not task.cancelled():
            if task.exception() is None:
                return True, task.result()
            note("break", type(task.exception()).__name__)
        return False, None

    async def pause(self, seconds):
        await self.until(asyncio.sleep(seconds), seconds)
        self.look()

    # ---------- the life

    async def run(self):
        """One life, from `on` to its end. A break starts the camera again inside the life."""
        end = None
        self.note = None
        self.wake.clear()
        self.taken, self.deaths, self.fails, self.links = 0, 0, [], []
        try:
            while end is None:
                self.epoch += 1
                try:
                    await self.bring_up(not self.on)
                    await self.hold()
                except Halt as h:
                    if h.kind == "end":
                        end = h
                    elif h.why == "link" and not self.on:      # nothing was shown yet: no wait for the link
                        end = Halt("end", "reach", TEXT["reach"])
                    else:
                        end = await self.broke(h)      # None: it starts again by itself
                except Exception as e:                 # a fault of ours: it ends, it does not try for ever
                    note("end", "broke")
                    end = Halt("end", "broke", TEXT["broke"])
            await self.finish(end)
        except Exception as e:
            note("end", "broke")
            self.on = self.live = self.open_now = self.wish = False
            self.since_boot = None
            self.dark()
            self.svc.spawn(self.undo(TIMES["stop"]))
            self.svc.tell(TEXT["broke"])
            self.svc.publish()
        finally:
            self.life = None
            self.note = None
            self.wake.clear()
            self.stop_keeper()
            self.stop_pump()
            if self.wish:                              # an `on` came while this one was ending
                self.life = self.svc.spawn(self.run())

    async def broke(self, h):
        """A break: dark first, then camera-stop and the notice off. Counts it; returns the end it causes, or None."""
        self.dark()
        self.live = False
        self.pic.clear()
        self.open_now = False
        self.stop_pump()
        if self.came is not None:
            self.came.cancel()
            self.came = None
        self.phase = {"link": "link", "taken": "taken"}.get(h.why, "dark")
        note("break", BREAK_CODES.get(h.why, "none"))
        self.svc.publish()
        undo = asyncio.ensure_future(self.undo(TIMES["stop"], kept=True))
        try:
            while not undo.done() and not (self.note is not None and self.note[0] == "end"):
                await asyncio.wait({undo}, timeout=0.1)     # an end does not wait for a phone that is silent
            answered = undo.done() and undo.result()
        finally:
            undo.cancel()
        self.wait = None
        why = await self.cause(h.why, answered)
        if self.note is not None:              # an end came meanwhile: the next look says it, with its own words
            return None
        self.phase = {"link": "link", "taken": "taken"}.get(why, "dark")
        self.svc.publish()
        if why == "taken":
            self.taken += 1
            if self.taken > len(TIMES["taken"]):
                return Halt("end", "taken", TEXT["taken"])
            self.wait = TIMES["taken"][self.taken - 1]
        elif why in ("failed", "pipe", "stall"):
            now = boottime()
            self.fails = [t for t in self.fails if now - t < TIMES["twice"]] + [now]
            if len(self.fails) > 1:
                return Halt("end", "broke", TEXT["broke"])
        elif why == "program":
            self.deaths += 1
            if self.deaths > 1:
                return Halt("end", "program", TEXT["program"])
        elif why == "link":
            now = boottime()
            self.fails = [t for t in self.fails if now - t > 5]     # the failure just before it was this link's
            self.links = [t for t in self.links if now - t < 120] + [now]
            if len(self.links) > 5:                # a phone that comes back and is lost at every start: not for ever
                return Halt("end", "gone", TEXT["gone"])
            self.wait = "link"
        return None

    async def cause(self, why, answered):
        """Why it broke. Of most breaks the end of the phone's stream is seen first, and what is behind it (the link, this
        computer's program, the phone's own word) a moment later: that is the cause then. A phone that does not answer
        camera-stop is a lost link, though the service may not know it yet. Only a break with nothing behind it is a
        failure. Whatever else came of the same break is spent with it, so that it counts once."""
        if why == "pipe":
            end = boottime() + TIMES["cause"]
            while (self.proc is not None and self.note is None and self.svc.link.bridge is self.over
                   and boottime() < end):
                await asyncio.sleep(0.05)
        said = self.spend()
        if why == "pipe" and self.proc is None and said is None:
            said = "program"                       # its end came in the same moment, and the first word stood
        if said == "taken" and why != "link":
            return said
        if why in ("failed", "pipe", "stall"):
            if not answered or self.svc.link.bridge is not self.over:
                return "link"
            if said in ("link", "program"):
                return said
        return why

    def spend(self):
        """The break that waits to be looked at, taken away: it belongs to the one at hand. An end stays."""
        if self.note is None or self.note[0] != "break":
            return None
        why, self.note = self.note[1], None
        self.wake.clear()
        return why

    async def answers(self):
        """After a lost link: until the phone answers again. The service may need a quarter of a minute to know that a link
        is dead, so it is asked, as often as it takes and without counting; for two minutes, as for a link that is gone."""
        end = boottime() + TIMES["link"]
        while True:
            await self.until(self.linkev.wait(), None)
            self.spend()
            self.look(link=False)
            if self.linked():
                ok, m = await self.until(self.svc.link.request("ping", limit=TIMES["ping"]), TIMES["ping"] + 1)
                self.spend()
                self.look(link=False)
                if ok and isinstance(m, dict) and m.get("ok") is True and self.linked():
                    return
            if boottime() >= end:
                raise Halt("end", "gone", TEXT["gone"])
            await self.until(asyncio.sleep(TIMES["again"]), TIMES["again"])

    async def bring_up(self, fresh):
        """The steps of a start, in the documented order. Every wait is followed by a look."""
        if self.wait is not None:
            wait, self.wait = self.wait, None
            if wait == "link":
                await self.answers()
            else:
                await self.pause(wait)
        self.over = self.svc.link.bridge
        self.phase = "starting"
        self.again = not fresh
        self.svc.publish()
        if fresh:
            await self.first()
        else:
            await self.ping(fresh=False)
            if not self.route():
                raise Halt("end", "data", TEXT["data"])
        # the sign is seen before the program is built, checked or started
        await self.sign()
        made = asyncio.ensure_future(self.program())
        try:
            await self.program_up(made)
        finally:
            made.cancel()
        await self.notice()
        await self.stream()

    def route(self):
        """The phone and this computer on the same local network."""
        return self.svc.link.at_home()

    async def first(self):
        """A ping; `on` in the state. Then the sign, which the start waits for."""
        self.clicked = time.monotonic()
        await self.ping(fresh=True)
        if not self.route():
            raise Halt("end", "data", TEXT["data"])
        self.on, self.since, self.since_boot = True, time.time(), boottime()
        self.unlooked = None if self.looked else self.since_boot
        self.link_since = self.app_since = None
        self.asking, self.pictures, self.behind = False, 0, []
        self.keeper_task = self.svc.spawn(self.keep_watch())
        self.svc.spawn(self.denied_now())
        note("on")
        self.svc.publish()

    async def ping(self, fresh):
        ok, m = await self.until(self.svc.link.request("ping", limit=TIMES["ping"]), TIMES["ping"] + 1)
        self.look()
        if not (ok and isinstance(m, dict) and m.get("ok") is True):
            if fresh:
                raise Halt("end", "reach", TEXT["reach"])
            raise Halt("break", "failed")
        if self.svc.link.heard(m):
            self.svc.publish()

    async def sign(self):
        """The sign on this screen, seen within 3 s; before it nothing of the phone's opens."""
        end = boottime() + TIMES["mark"]
        while True:
            ok, out = await self.until(self.svc.hypr("layers", "-j"), 1)
            self.look()
            if ok and mark_up(out):
                return
            if boottime() >= end:
                raise Halt("end", "sign", TEXT["sign"])
            await self.pause(TIMES["look"])

    async def program_up(self, made):
        ok, got = await self.until(made, TIMES["build"] + TIMES["chip"] + 5)
        self.look()
        if not ok:
            raise Halt("end", "program", TEXT["program"])
        if got == "chip":
            raise Halt("end", "chip", TEXT["chip"])
        if got is not True:
            raise Halt("end", "program", TEXT["program"])

    async def chip_check(self):
        """--check in the box: "ok", "no", or None when it could not run."""
        argv = box_command(["--check"])
        if argv is None:
            return None
        try:
            p = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.DEVNULL,
                                                     stdout=asyncio.subprocess.PIPE,
                                                     stderr=asyncio.subprocess.DEVNULL, limit=LINE)
        except OSError:
            return None
        try:
            out, _ = await asyncio.wait_for(p.communicate(), TIMES["chip"])
        except asyncio.TimeoutError:
            p.kill()
            await p.wait()
            return None
        if p.returncode != 0:
            return None
        return chip_verdict(out.decode("utf-8", "replace"))

    async def program(self):
        """The program, running in its box: built when missing or older, checked for VA-API, then started.
        Returns True, "chip" or "program"."""
        if self.linger_task is not None:
            self.linger_task.cancel()
            self.linger_task = None
        alive = (self.proc is not None and self.proc.returncode is None
                 and not self.proc.stdin.is_closing())

        async def checked():
            verdict = await self.chip_check()
            return True if verdict == "ok" else "chip" if verdict == "no" else "program"

        if alive:
            return await checked()
        for attempt in range(2):
            if attempt or stale():
                if not await self.build():
                    return "program"
            verdict = await self.chip_check()
            if verdict != "ok":
                return "chip" if verdict == "no" else "program"
            argv = box_command([])
            if argv is None:
                return "program"
            try:
                proc = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE,
                                                            stdout=asyncio.subprocess.PIPE,
                                                            stderr=asyncio.subprocess.DEVNULL, limit=LINE)
            except OSError:
                continue
            try:
                await asyncio.wait_for(proc.wait(), 0.5)
            except asyncio.TimeoutError:
                self.proc = proc
                self.svc.spawn(self.read_out(proc))
                if self.turn:
                    self.put(b"T", bytes([self.turn]))      # a phone that lies flat does not say it again
                return True
            except asyncio.CancelledError:         # the start was given up: this one goes too
                proc.stdin.close()
                raise
            if proc.returncode != 127:             # 127: a library changed; anything else: it cannot run
                return "program"
        return "program"

    async def build(self):
        """build.sh OUT, beside the source: True when the program is there afterwards."""
        try:
            common.private_dir(PROGRAM.parent)
            p = await asyncio.create_subprocess_exec("sh", str(BUILD), str(PROGRAM), stdin=asyncio.subprocess.DEVNULL,
                                                     stdout=asyncio.subprocess.DEVNULL,
                                                     stderr=asyncio.subprocess.DEVNULL)
        except OSError:
            return False
        try:
            await asyncio.wait_for(p.wait(), TIMES["build"])
        except asyncio.TimeoutError:
            p.kill()
            await p.wait()
            return False
        if p.returncode != 0 or not PROGRAM.exists():
            return False
        with contextlib.suppress(OSError):
            common.write_file(HASH, source_hash())
        return True

    async def notice(self):
        """The notice on the phone, asked of the app; the app answers ok when it stands."""
        self.noticed = True                        # it goes at the end, whatever the answer is
        ok, m = await self.until(self.ask_app("camera", limit=TIMES["notice"], on=True), TIMES["notice"] + 1)
        self.look()
        if not ok or not isinstance(m, dict):
            self.not_come("notice", TEXT["notice"])
        if m.get("ok") is not True:
            raise Halt("end", "notice", TEXT["notice"])

    def not_come(self, why="didnt", words=TEXT["didnt"]):
        """Something of the phone's did not come in time. At the first start that is the end; when the picture was there
        before (a poor network), it is tried again: the second time within 30 s ends it (`broke`)."""
        if self.again:
            raise Halt("break", "failed")
        raise Halt("end", why, words)

    async def stream(self):
        """The ticket, camera-start, the phone's stream, and the first picture within 8 s."""
        epoch = self.epoch
        t, came = self.svc.link.ticket("bridge", TIMES["ticket"])
        self.came = came
        ok, m = await self.until(self.svc.link.request("camera-start", limit=TIMES["start"], facing=self.facing,
                                                       ticket=t, version=VERSION), TIMES["start"] + 1)
        self.look()
        if not (ok and isinstance(m, dict)):
            self.not_come()
        if m.get("ok") is not True:
            if m.get("error") not in START_CODES:
                self.not_come()
            raise Halt("end", *START_CODES[m["error"]])
        self.open_now = True
        ok, res = await self.until(came, TIMES["ticket"])
        self.look()
        if not ok:
            self.not_come()
        self.came = None
        self.stop_pump()
        self.pump_task = self.svc.spawn(self.pump(res[0], res[1], epoch))
        ok, _ = await self.until(self.pic.wait(), TIMES["picture"])
        self.look()
        if not ok:
            self.not_come()
        self.phase = "live"
        self.svc.publish()

    async def hold(self):
        """The picture is on: wait for signals and look at each. A picture that stays on for `held` s means the tries
        worked, so a later taken starts the ladder again. A taken right after a start does not: the phone's camera
        shows a picture for a moment before it is taken, and a reset then would make the ladder endless."""
        self.phase = "live"
        self.svc.publish()
        while True:
            ok, _ = await self.until(self.wake.wait(), TIMES["held"])
            self.look(app=False)
            if not ok:
                self.taken = 0

    # ---------- the stream and the program

    async def pump(self, reader, writer, epoch):
        """The phone's stream: its codec, then the packets, each one handed to the program as it came. Anything that does
        not fit ends the stream as failed."""
        n = 0
        try:
            self.heard = boottime()
            self.quickest, self.behind = None, self.behind[-3600:]
            if await reader.readexactly(4) != b"h264":
                raise ValueError("codec")
            while True:
                head = await reader.readexactly(12)
                self.heard = boottime()
                if head[0] & 0x80:                 # the session: the picture's size; a new stream for the program
                    if struct.unpack(">II", head[4:]) != FRAME:
                        raise ValueError("session")
                    if not await self.send(epoch, b"N"):
                        raise BrokenPipeError
                    continue
                size = int.from_bytes(head[8:], "big")
                if size > MAX_PACKET:
                    raise ValueError("length")
                body = await reader.readexactly(size)
                self.pictures += 1
                if not head[0] & 0x40:             # not the settings: its time stamp is a picture's
                    n += 1
                    off = time.monotonic() * 1000 - (int.from_bytes(head[:8], "big") & (1 << 61) - 1) / 1000
                    self.quickest = off if self.quickest is None else min(off, self.quickest)
                    if n % 30 == 0:
                        self.behind.append(off - self.quickest)
                if not await self.send(epoch, b"V", body):
                    raise BrokenPipeError
        except BrokenPipeError:                    # our program: has it died (then `gone` says so in a moment), or does it hang?
            self.signal("break", "failed" if self.proc is None else "pipe", epoch=epoch)
        except (asyncio.IncompleteReadError, OSError, ValueError):
            self.signal("break", "failed", epoch=epoch)
        finally:
            if epoch == self.epoch:
                self.heard = None
            writer.close()

    async def send(self, epoch, kind, body=b""):
        return epoch == self.epoch and await self.frame(kind, body)

    def put(self, kind, body=b""):
        """A frame to the program, not waited for: dark and the turn are small, and must not wait for the picture."""
        p = self.proc
        if p is None or p.stdin is None or p.stdin.is_closing():
            return False
        p.stdin.write(kind + len(body).to_bytes(4, "big") + body)
        return True

    def dark(self):
        self.put(b"D")

    async def frame(self, kind, body=b""):
        """A frame, waited for at most 1 s; a program that stops reading is let go of, and the stream fails."""
        p = self.proc
        if not self.put(kind, body):
            return False
        try:
            await asyncio.wait_for(p.stdin.drain(), TIMES["pipe"])
        except asyncio.TimeoutError:
            p.stdin.transport.abort()
            if self.proc is p:
                self.proc = None
            return False
        except (OSError, RuntimeError):
            return False
        return True

    async def read_out(self, p):
        """The program's notes, a line at a time, each at most LINE bytes; a longer one, or its end, is the end of it."""
        try:
            while line := await p.stdout.readline():
                if p is not self.proc:
                    continue
                match line.split():
                    case [b"looked", b"1"]:
                        self.set_looked(True)
                    case [b"looked", b"0"]:
                        self.set_looked(False)
                    case [b"live"]:
                        self.set_live(True)
                    case [b"dark"]:
                        self.set_live(False)
        except (ValueError, OSError):
            pass
        finally:
            self.gone(p)

    def set_looked(self, on):
        if on == self.looked:
            return
        self.looked = on
        self.unlooked = None if on else boottime()
        self.look_ev.set()
        self.tick.set()
        self.svc.publish()

    def set_live(self, on):
        if on and not self.live:
            self.live = True
            self.pic.set()
            if self.clicked is not None:
                self.clicked = None
        elif not on:
            self.live = False
            self.pic.clear()
        self.svc.publish()

    def gone(self, p):
        """The program ended. While it is wanted the life starts it again, once; the second time it gives up."""
        if p is not self.proc:
            return
        self.proc, self.live, self.looked = None, False, False
        if self.unlooked is None:
            self.unlooked = boottime()              # the next one says only what changes: the two minutes count from here
        self.pic.clear()
        self.look_ev.set()
        if p.stdin is not None and not p.stdin.is_closing():
            p.stdin.close()                         # it still runs, but its notes can't be read: it goes
        self.svc.publish()
        self.signal("break", "program")

    # ---------- the picture, while it is on

    async def keep_watch(self):
        """While on: the beat while the phone's camera runs, the sign every 3 s, and the timers: nobody looks, the links,
        two hours. It only posts signals; the life ends it."""
        beat_at = sign_at = boottime()
        misses = 0
        while self.wish:
            now = boottime()
            if self.open_now and now >= beat_at:
                beat_at = now + TIMES["beat"]
                # the phone still answers, but no picture comes: its camera must not stay open for nothing
                if self.phase == "live" and self.heard is not None and now - self.heard > TIMES["stall"]:
                    self.heard = None
                    self.signal("break", "stall")
                else:
                    await self.beat()
            if self.gap is not None and now >= self.gap[0]:
                _, n, epoch = self.gap
                self.gap = None
                if self.ended_n == n and self.open_now and epoch == self.epoch:
                    self.signal("break", "failed", epoch=epoch)
            if now >= sign_at:
                sign_at = now + TIMES["watch"]
                misses = 0 if await self.sign_shown() else misses + 1
                if misses >= 3:                    # the bar loads again in a few seconds; 10 s without it is the most
                    return self.signal("end", "sign", TEXT["sign"])
            if not self.looked and self.unlooked is not None and now - self.unlooked >= TIMES["nobody"]:
                return self.signal("end", "nobody", TEXT["nobody"])
            if self.link_since is not None and now - self.link_since >= TIMES["link"]:
                return self.signal("end", "gone", TEXT["gone"])
            if (self.app_since is not None and self.svc.link.bridge is not None
                    and now - self.app_since >= TIMES["app"]):
                return self.signal("end", "gone", TEXT["gone"])
            if self.asking:
                if now - self.ask_at >= TIMES["ask"]:
                    return self.signal("end", "two", TEXT["two"])
            elif now - self.since_boot >= TIMES["two"]:
                self.asking, self.ask_at = True, now
                self.svc.publish()
            due = [sign_at, beat_at if self.open_now else None, self.gap[0] if self.gap is not None else None]
            due += [self.unlooked + TIMES["nobody"] if not self.looked and self.unlooked is not None else None,
                    self.link_since + TIMES["link"] if self.link_since is not None else None,
                    self.app_since + TIMES["app"]
                    if self.app_since is not None and self.svc.link.bridge is not None else None,
                    self.ask_at + TIMES["ask"] if self.asking else self.since_boot + TIMES["two"]]
            self.tick.clear()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.tick.wait(),
                                       max(0.05, min(d for d in due if d is not None) - boottime()))

    async def beat(self):
        """camera-beat: a phone that says it is not open is a break, unless it says camera-ended within a second."""
        epoch, n = self.epoch, self.ended_n
        m = await self.svc.link.request("camera-beat", limit=TIMES["beat_wait"])
        if epoch != self.epoch or not self.open_now:          # a start or a break came meanwhile: no word on it
            return
        if not (isinstance(m, dict) and m.get("ok") is True and type(m.get("open")) is bool):
            return self.signal("break", "failed", epoch=epoch)
        if m["open"] is False and self.gap is None:    # the first closed answer counts; a later one must not push it off
            self.gap = (boottime() + 1, n, epoch)

    async def sign_shown(self):
        try:
            return mark_up(await asyncio.wait_for(self.svc.hypr("layers", "-j"), 2))
        except asyncio.TimeoutError:
            return False

    # ---------- the end

    async def finish(self, h):
        """The end: dark first, then camera-stop and the notice off, then the words; the program stays dark while looked at."""
        if h.why not in ("off", "stop", "lock", "service"):     # those took it back when they came: an `on` after them counts
            self.wish = False
        self.on = self.live = self.open_now = self.asking = False
        self.since, self.phase = None, "off"
        self.pic.clear()
        self.dark()
        self.stop_keeper()
        self.stop_pump()
        if self.came is not None:
            self.came.cancel()
            self.came = None
        self.svc.publish()
        event = "off" if h.why in ("off", "stop", "service") else "end"
        note(event, "stop" if h.why == "stopped" else h.why)
        self.since_boot = None
        await self.undo(2 if h.why == "service" else TIMES["stop"])
        if h.words:
            self.svc.tell(h.words)
        self.keep_dark()
        self.svc.publish()

    async def undo(self, limit, kept=False):
        """What an end or a break takes back, after the dark: camera-stop, then the notice off. True: the phone answered.
        `kept` (a break): the notice stays while the phone has not said that its camera is closed."""
        m = None
        if self.svc.link.bridge is not None:
            m = await self.svc.link.request("camera-stop", limit=limit)
        answered = isinstance(m, dict)
        part = self.alerting()
        if self.noticed and part is not None and part.connected() and (answered or not kept):
            await self.notice_off(limit)
        return answered

    async def notice_off(self, limit, idle=False):
        """The notice goes. No answer: it is asked again when the app is back (`connected`; `idle`: asked from there,
        where an `on` that came meanwhile has a notice of its own)."""
        m = await self.ask_app("camera", limit=limit, on=False)
        if isinstance(m, dict) and m.get("ok") is True and not (idle and self.life is not None):
            self.noticed = False

    def keep_dark(self):
        """After an end the program stays dark while a program looks at it: 3 s after the last look, an hour at most."""
        if self.proc is not None:
            self.linger_task = self.svc.spawn(self.linger(self.proc))

    async def linger(self, p):
        end = boottime() + TIMES["linger"]
        while p is self.proc and p.returncode is None and not p.stdin.is_closing():
            self.look_ev.clear()
            if self.looked:
                left = end - boottime()
                if left <= 0:
                    break
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.look_ev.wait(), left)
                    continue
                break
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.look_ev.wait(), TIMES["after_look"])
                continue
            break
        if p is self.proc and not p.stdin.is_closing():
            p.stdin.close()                         # its input ends: it goes dark for good and ends by itself

    def stop_keeper(self):
        if self.keeper_task is not None:
            self.keeper_task.cancel()
            self.keeper_task = None

    def stop_pump(self):
        if self.pump_task is not None:
            self.pump_task.cancel()
            self.pump_task = None

    async def stop(self):
        """The service stops: dark, camera-stop, the notice off. The program's input is closed and never killed."""
        self.wish = False
        self.signal("end", "service")
        life = self.life
        if life is not None:
            await asyncio.wait({life}, timeout=3)
            life.cancel()
        self.stop_keeper()
        self.stop_pump()
        if self.linger_task is not None:
            self.linger_task.cancel()
        if self.proc is not None and self.proc.returncode is None:
            self.dark()
            if not self.proc.stdin.is_closing():
                self.proc.stdin.close()
