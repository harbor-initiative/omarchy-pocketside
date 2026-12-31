# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app, on this computer's side: its one control connection, what alerts.py decides, the pop-ups, and what
this computer is doing (locked, Do Not Disturb, full screen).

Nothing an alert says is logged, written to disk (the state file in memory apart) or put into a command built as a
string. The log gets counts and fixed words. A fault in here is logged and goes no further: the screen and the
internet go on without the alerts.
"""
import asyncio
import collections
import contextlib
import ctypes
import json
import os
import secrets
import shutil
import ssl
import struct
import time
from pathlib import Path

import alerts
import bus
import common
import icons
import parts
import version
from common import log

PING_OPEN, PING_REST, MISSES, PING_LIMIT = 30, 240, 3, 5
# How long the app may be away before the panel says so. After a long absence it waits up to 5 minutes to dial.
GRACE_LOST, GRACE_NEVER = 30, 330
WAITING_MAX = 100          # the shell shows no more at once; past this the rest are only counted
REDRAW_GAP = 1.0           # an alert that keeps changing redraws its card at most this often
CARD_AGAIN = 5              # seconds until a card that could not be drawn is tried once more
PUBLISH_GAP = 0.2          # a run of alerts is one write of the state file
SHOW_LIFE = 10             # how long "open the panel on this alert" stays in the state
REPORT_EVERY = 600
WINDOW_ASK = 1.5           # seconds the phone's program has to switch "draw over other apps" for one "open"
APP_RIGHTS = {"right_missing", "listener_off", "codes_off"}      # the app's troubles that the user is asked about
TROUBLE = {
    "right_missing": "Allow Pocketside to read notifications on your phone. Choose Set up again.",
    "listener_off": alerts.STOPPED,
    "codes_off": "Your phone hides login codes from Pocketside. Choose Set up again.",
    "test_build": "Only test alerts arrive: this phone has a test version of the app. Choose Set up again.",
}
COPY_FAILED = "Couldn't copy the code."
UNLOCK_CARD = "Pocketside lock"                  # the lock card's window title, when the phone asks for the PIN


def shell():
    """The Omarchy shell's program, found when it is used."""
    return shutil.which("omarchy-shell") or "/usr/share/omarchy/bin/omarchy-shell"


async def run(*cmd, limit=5):
    """A short command, with its input closed: True when it exits 0 within `limit` s."""
    env = dict(os.environ, OMARCHY_PATH=os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy")
    try:
        p = await asyncio.create_subprocess_exec(*cmd, env=env, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    except (OSError, ValueError):
        return False
    try:
        return await asyncio.wait_for(p.wait(), limit) == 0
    except asyncio.TimeoutError:
        p.kill()
        await p.wait()
        return False


class Popups:
    """One pop-up command at a time, in order.

    The shell keeps a card on screen when its sender closes it, but it can dismiss by headline. So each of
    our headlines ends in a mark of characters that draw nothing: all start alike, each ends differently.
    """
    OURS = "\u2064\u2063\u2064"

    def __init__(self, svc, icons=None, told=None, still=None):
        self.svc, self.icons = svc, icons
        self.told, self.still = told, still         # which alerts a drawn card stood for; what of a card is still to tell
        self.over = {}                              # what the "N more alerts" card will stand for
        self.queue = collections.OrderedDict()      # key -> what to draw, or None to take the card down
        self.marks, self.ids, self.drawn = {}, {}, {}
        self.number = self.overflow = self.generation = self.made = 0
        self.flying = self.task = None
        self.tells = {}                             # the alerts of the card on its way
        self.kick = asyncio.Event()
        self.counts = collections.Counter()
        self.why = collections.Counter()            # what the cards were for
        self.missed, self.later = {}, False         # alerts whose card could not be drawn, three times; a look at them is due
        self.attempts, self.attempt = 0, {}         # how many Notify calls went out, and the newest for each key

    def mark(self, key):
        if key not in self.marks:
            self.number += 1
            bits = "".join("\u2063" if b == "1" else "\u2062" for b in f"{self.number:b}")
            self.marks[key] = self.OURS + bits + "\u2064"
        return self.marks[key]

    def show(self, d):
        if "made" not in d:                         # which of two versions of one card is the newer
            self.made += 1
            d = {**d, "made": self.made}
        if d["key"] == "summary":                   # one card for it, a summary that still waits, and what it covers
            old = self.queue.pop("summary", None) or {"tell": {}, "made": 0}
            old, new = sorted((old, d), key=lambda c: c["made"])        # a second try can be the older of the two
            d = {**new, "tell": {**old["tell"], **new["tell"]}}
            for k in [k for k, q in self.queue.items() if q and q.get("tell") and q["tell"].items() <= d["tell"].items()]:
                del self.queue[k]
        if d["key"] not in self.queue and len(self.queue) >= WAITING_MAX:
            self.overflow += 1
            if len(self.over) < alerts.TRACKED_MAX:
                self.over.update(d.get("tell", {}))
        else:
            self.queue[d["key"]] = d                # a newer version takes the place of a waiting one
        self.wake()

    def close(self, key):
        self.queue.pop(key, None)                   # one not yet drawn is never drawn
        if key == self.flying or key in self.drawn:  # drawn, however long ago: the shell may still hold it under the pointer
            self.queue[key] = None
            self.wake()

    def close_all(self):
        """Every card of ours goes. The alerts whose card had not come up yet: nobody has seen those."""
        had = bool(self.drawn) or self.flying is not None
        unseen = {i for d in self.queue.values() if d for i in d.get("tell", {})} | set(self.over) | set(self.tells)
        self.queue.clear()
        self.marks.clear()
        self.ids.clear()
        self.drawn.clear()
        self.overflow, self.over = 0, {}
        self.generation += 1
        if had:
            self.queue["*"] = None
            self.wake()
        return unseen

    def wake(self):
        self.kick.set()
        if self.task is None or self.task.done():
            self.task = self.svc.spawn(self.work())

    async def work(self):
        while self.queue or self.overflow:
            if not self.queue:
                n, self.overflow = self.overflow, 0
                over, self.over = self.over, {}
                self.queue["more"] = {"key": "more", "tell": over, "headline": f"{n} more alerts", "body": "", "buttons": [],
                                      "timeout_ms": 8000, "replace": True}
            now = time.monotonic()
            key = next((k for k, d in self.queue.items()
                        if d is None or now >= self.drawn.get(k, -REDRAW_GAP) + REDRAW_GAP), None)
            if key is None:
                self.kick.clear()
                wait = min(self.drawn[k] for k in self.queue) + REDRAW_GAP - now
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.kick.wait(), max(0.01, wait))
                continue
            d = self.queue.pop(key)
            if d is None:
                await self.dismiss(key)
            else:
                # what a second try or a summary still has to say is known only now: some of it has gone, was told
                # by another card, or this computer is locked by now
                if self.still and d.get("tell") and (key in ("summary", "more") or d.get("tries")):
                    d = self.still(d)
                if d:
                    await self.draw(key, d)

    def showing(self):
        """A card of ours is on the screen: drawn, and not queued to come down."""
        return any(self.queue.get(k, 0) is not None for k in self.drawn) and "*" not in self.queue

    async def notify(self, key, summary, body, **more):
        """One card over the bus, waiting the same time as common.notify. A reply that comes later is still read:
        if a newer Notify for the same key went out meanwhile, the older card is closed by its id."""
        try:
            address = bus.session_address()
        except AttributeError:
            address = None
        if not address:
            common._popup_off("no_session_bus")
            return None
        self.attempts += 1
        attempt = self.attempts
        self.attempt[key] = attempt
        while len(self.attempt) > 400:
            self.attempt.pop(next(iter(self.attempt)))
        summary, body = common.escape_popup(summary), common.escape_popup(body)
        if "app" in more:
            more["app"] = common.escape_popup(more["app"])
        task = asyncio.ensure_future(bus.notify(address, summary, body, **more))
        try:
            return await asyncio.wait_for(asyncio.shield(task), common.NOTIFY_LIMIT)
        except asyncio.TimeoutError:
            common._popup_off("bus_slow")
            task.add_done_callback(lambda t: self.answered_late(key, attempt, address, t))
            return None

    def answered_late(self, key, attempt, address, task):
        """A Notify answered after its wait: close that older card if a newer one for the same key went out."""
        if task.cancelled() or task.exception() is not None:
            return
        note_id = task.result()
        close = getattr(bus, "close_notification", None)
        if note_id is None or self.attempt.get(key, 0) <= attempt or close is None:
            return
        try:
            self.svc.spawn(close(address, note_id))
        except RuntimeError:
            pass

    async def draw(self, key, d):
        # a button's command is our own words only: the command and the alert's id
        buttons = [(b["label"], [str(common.APP / "pocketside"), *b["cmd"]]) for b in d["buttons"]]
        # a click on the card itself is the first button's command, or none
        click = d.get("click", True)
        if isinstance(click, list):
            click = [str(common.APP / "pocketside"), *click]
        replaces = self.ids.get(key, 0) if d["replace"] else 0
        # the app's icon if we have it by now; a card never waits for one
        image = self.icons and self.icons.path(d.get("pkg"), d.get("icon"))
        self.flying, self.tells, generation = key, d.get("tell", {}), self.generation
        try:
            # a card names itself: the phone's name unless the decision names another (the shell groups and marks by it)
            app = common.escape_popup(d.get("app_name") or common.PHONE["name"])
            said = await self.notify(key, d["headline"] + self.mark(key), d["body"],
                                     app=app, expire=d["timeout_ms"],
                                     replaces=replaces, transient=d.get("transient", True), actions=buttons, click=click,
                                     **({"image": image} if image else {}))
        finally:
            self.flying, self.tells = None, {}
        if said is None:
            if not self.counts["failed"]:
                log("popup_failed")
            self.counts["failed"] += 1
            # a file, a call's own card: of that moment, wrong a minute later. An alert's: `still` looks if it is there
            if not self.still or not d.get("tell"):
                return
            if d.get("tries", 0) < 2:
                self.svc.spawn(self.retry(key, d))
            else:
                self.missed.update(d["tell"])
                if not self.later:
                    self.later = True
                    self.svc.spawn(self.once_more())
            return
        if generation != self.generation:           # everything was to go while this one was on its way: not seen
            self.queue["*"] = None
            return
        if self.told and d.get("tell") and self.queue.get(key, d) is not None:     # None: it goes in this same moment
            self.told(d["tell"])
        why = d.get("why") or (key if key in ("summary", "more") else None)
        if why:
            self.why[why] += 1
            if time.monotonic() - self.drawn.get(key, -60) < 5:
                self.why["within 5 s of its last"] += 1
        self.drawn[key] = time.monotonic()
        self.ids[key] = said
        while len(self.drawn) > 400:
            old = next(iter(self.drawn))
            for table in (self.drawn, self.ids, self.marks, self.attempt):
                table.pop(old, None)
        self.counts["popups"] += 1
        self.tell_missed()

    def tell_missed(self):
        if self.missed:
            missed, self.missed = self.missed, {}
            self.show({"key": "summary", "what": "waiting", "tell": missed, "headline": alerts.plural(len(missed), "waiting"),
                       "body": "", "buttons": [], "timeout_ms": 8000, "replace": True})

    async def once_more(self):
        """The shell may be back while no other card comes up: what was missed is tried again every five minutes."""
        await asyncio.sleep(CARD_AGAIN * 60)
        self.later = False
        self.tell_missed()

    async def retry(self, key, d):
        """Twice more, a little and a while later: the shell is away for some seconds whenever it restarts. After
        that it is told with the next card that comes up, or five minutes later."""
        tries = d.get("tries", 0)
        await asyncio.sleep(CARD_AGAIN * (1, 10)[tries])
        waits = self.queue.get(key)
        if key == "summary" or not waits or waits.get("made", 0) < d.get("made", 0):    # not in place of a newer one
            self.show({**d, "tries": tries + 1})

    async def dismiss(self, key):
        mark = self.OURS if key == "*" else self.marks.get(key)
        if key == "*":
            self.drawn.clear()
        self.drawn.pop(key, None)
        if mark and shutil.which("omarchy-shell"):
            await run(shell(), "-q", "notifications", "dismiss", mark)
            self.counts["closed"] += 1


class Quiet:
    """Do Not Disturb (the shell writes it to quiet.json) and a full-screen window (Hyprland tells on its
    event socket). Both are watched; nothing is asked on a timer."""
    EVENTS = (b"fullscreen>>", b"workspace>>", b"focusedmon>>", b"closewindow>>", b"movewindow>>", b"activespecial>>")
    CLOSE_WRITE, MOVED_TO, CREATE, DELETE = 0x8, 0x80, 0x100, 0x200
    FILE = common.HOME / ".local/state/omarchy/notifications/quiet.json"

    def __init__(self, svc, changed):
        self.svc, self.changed = svc, changed
        self.dnd = False
        self.outputs = {}                   # output name -> a real full screen is on its visible workspace
        self.focused = None                 # the focused output's name
        self.deck = None                    # the output the shell's deck was pinned to when it last began
        self.up = []                        # when each card of ours goes away, by its own timeout
        self.fd = self.task = self.soon = None

    def target(self):
        """The output the shell puts its cards on: the one its deck was pinned to, if it is still there, else the
        focused one. The shell keeps the pin until the next deck begins."""
        return self.deck if self.deck in self.outputs else self.focused

    def now(self):
        return self.dnd or self.outputs.get(self.target(), False)

    def card(self, timeout_ms):
        """A card of ours goes up: a new deck begins on the focused output when none of ours is still up."""
        now = time.monotonic()
        if not any(t > now for t in self.up):
            self.deck = self.focused
        self.up = [t for t in self.up if t > now] + [now + timeout_ms / 1000]

    def start(self):
        if self.fd is None:
            self.watch_file()
        if self.task is None or self.task.done():
            folder = self.find_hyprland()
            if folder:
                self.task = self.svc.spawn(self.watch_windows(Path(folder)))

    def stop(self):
        if self.fd is not None:
            asyncio.get_running_loop().remove_reader(self.fd)
            os.close(self.fd)
            self.fd = None
        if self.task:
            self.task.cancel()
            self.task = None

    def find_hyprland(self):
        root = common.RUN.parent / "hypr"
        named = root / os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "-")
        if (named / ".socket2.sock").exists():
            return named
        with contextlib.suppress(OSError):
            found = sorted((p for p in root.iterdir() if (p / ".socket2.sock").exists()), key=lambda p: p.stat().st_mtime)
            if found:
                return found[-1]
        return None

    def read_dnd(self):
        try:
            return json.loads(self.FILE.read_text()).get("dnd") is True
        except (OSError, ValueError, AttributeError):
            return False

    def watch_file(self):
        libc = ctypes.CDLL(None, use_errno=True)
        fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if fd < 0:
            return
        what = self.CLOSE_WRITE | self.MOVED_TO | self.CREATE | self.DELETE
        if libc.inotify_add_watch(fd, os.fsencode(self.FILE.parent), what) < 0:
            os.close(fd)                    # no folder yet: tried again at the app's next connection
            return
        self.fd = fd
        asyncio.get_running_loop().add_reader(fd, self.file_changed)
        self.dnd = self.read_dnd()

    def file_changed(self):
        name, seen = os.fsencode(self.FILE.name), False
        with contextlib.suppress(OSError):
            while data := os.read(self.fd, 4096):
                at = 0
                while at + 16 <= len(data):
                    length = struct.unpack_from("iIII", data, at)[3]
                    seen |= data[at + 16:at + 16 + length].rstrip(b"\0") == name
                    at += 16 + length
        if seen and self.read_dnd() != self.dnd:
            self.dnd = not self.dnd
            self.changed()

    async def watch_windows(self, folder):
        while True:
            writer = None
            try:
                reader, writer = await asyncio.open_unix_connection(str(folder / ".socket2.sock"))
                await self.look(folder)
                while line := await reader.readline():
                    if line.startswith(self.EVENTS) and self.soon is None:
                        self.soon = self.svc.spawn(self.look(folder, 0.15))
            except (OSError, ValueError):
                pass
            finally:
                if writer:
                    writer.close()
            self.set_outputs({}, None)
            await asyncio.sleep(10)

    async def ask(self, folder, question):
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(str(folder / ".socket.sock")), 2)
        try:
            writer.write(question)
            return json.loads(await asyncio.wait_for(reader.read(), 2))
        finally:
            writer.close()

    async def look(self, folder, after=0):
        """Is a window in real full screen where the pop-ups would land? One look for a run of events."""
        await asyncio.sleep(after)
        self.soon = None
        try:
            monitors = await self.ask(folder, b"j/monitors")
            clients = await self.ask(folder, b"j/clients")
            focused = next(m for m in monitors if m.get("focused"))
            outputs = {}
            for m in monitors:                                      # each output: what its visible workspace shows
                special = m.get("specialWorkspace") or {}           # an open one covers the workspace under it
                shown = (special if special.get("name") else m["activeWorkspace"])["id"]
                # bit 2 is real full screen. A maximized window (1) leaves the bar and the pop-ups in view.
                outputs[m["name"]] = any(w["workspace"]["id"] == shown and int(w["fullscreen"]) & 2 for w in clients)
            self.set_outputs(outputs, focused["name"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration, asyncio.TimeoutError):
            pass

    def set_outputs(self, outputs, focused):
        was = self.now()
        self.outputs, self.focused = outputs, focused
        if self.now() != was:
            self.changed()


class Part(parts.Part):
    """The alerts app's control connection, the pop-ups, and the alert rules' carrying out. The rules are in alerts.py."""

    def __init__(self, svc):
        super().__init__(svc)
        self.file = common.STATE / "alerts.json"       # pause and silenced apps: no alert's content
        try:
            settings = json.loads(self.file.read_text())
        except (OSError, ValueError, RecursionError):
            settings = None
        self.model = alerts.Alerts(settings, locked=svc.locked() is not False, codes_on=svc.option("codes"),
                                   replies=svc.option("replies"),
                                   open_command=lambda alert, seen: svc.parts.open_command(alert, seen))
        # what was told before this start: in the runtime folder, so it goes with the login
        self.told_file = common.RUN / "told.json"
        with contextlib.suppress(OSError, ValueError, RecursionError):
            self.model.recall(json.loads(self.told_file.read_text()))
        self.icons = icons.Icons(common.RUN / "icons")
        self.popups = Popups(svc, self.icons, self.told, self.still)
        self.quiet = Quiet(svc, self.quiet_changed)
        self.writer = None
        self.kick = asyncio.Event()
        self.pings, self.asks = {}, {}          # ping id -> future; what a part asked the app: id -> future of its answer
        self.battery = self.charging = None
        self.trouble = set()
        self.had = False
        self.gone_at = self.bridge_at = time.monotonic()
        self.show = None                        # the alert the panel is to open on
        self.opens = {}                         # "open"s on their way: id -> done when the app has answered
        self.tried = collections.Counter()      # replies taken, by alert: how the panel knows we have seen one
        self.replied = {}                       # replies confirmed, by alert: kept when the row goes at once
        self.started = secrets.token_hex(4)     # the panel tells a restart by it
        self.dnd_passed = None                  # the Do Not Disturb value last given to the parts
        self.timer = self.pub = self.late = self.clip = None
        self.counts, self.reported = collections.Counter(), time.monotonic()

    def names(self):
        return [] if self.out() else ["alerts"]

    # ---------- the rules, and what they decide

    def fault(self, e):
        line = e.__traceback__
        while line and line.tb_next:
            line = line.tb_next
        # the kind and the place only: a message could carry an alert's words
        log("internal", type(e).__name__, line.tb_lineno if line else "?")

    def apply(self, fn, *args):
        """Every call into alerts.py. Returns its sentence, "" when accepted."""
        try:
            got = fn(*args)
            decisions, sentence = got if isinstance(got, tuple) else (got, "")
        except Exception as e:
            self.fault(e)
            return "Alerts ran into a fault. Run pocketside check."
        for d in decisions:
            try:
                self.carry_out(d)
            except Exception as e:
                self.fault(e)
        try:
            self.note_told()
            self.arm()
        except Exception as e:
            self.fault(e)
        return sentence

    def told(self, marks):
        self.model.note(marks)
        self.note_told()

    def still(self, d):
        """What of this card is still to be told, now that it is about to be drawn: the card for it, or None."""
        try:
            return self.model.again(d)
        except Exception as e:
            self.fault(e)
            return None

    def note_told(self):
        """What has been told, for the next start of the service: the k of each alert, nothing that can be read."""
        if not self.model.told_new:
            return
        self.model.told_new = False
        try:
            common.private_dir(common.RUN)
            common.write_file(self.told_file, json.dumps(self.model.told_record()))
        except OSError:
            log("told_unwritten")

    def carry_out(self, d):
        what = d["do"]
        if (what == "popup" and d.get("bypass") and not d["key"].startswith("call:")
                and any(v is True for v in self.svc.parts.each("takes_call"))):
            # a part that draws calls shows its own card: this alert card would be a second one
            self.model.note(d.get("tell", {}))
            self.note_told()
            return
        if what == "window":
            self.svc.spawn(self.show_phone(d["locked"]))
        elif what == "send":
            self.send(d["message"])
        elif what == "popup":
            if d.get("bypass") and self.quiet.now():
                # a call shows also while the shell is quiet: it lets through only its own action's name
                d = {**d, "app_name": "omarchy-action"}
            self.quiet.card(d.get("timeout_ms", 8000))
            self.popups.show(d)
        elif what == "close":
            self.popups.close(d["key"])
        elif what == "publish":
            self.publish_soon()
        elif what == "save":
            try:
                common.private_dir(common.STATE)
                common.write_file(self.file, json.dumps(self.model.settings()))
            except OSError:
                log("alerts_unsaved")
        elif what == "say":
            self.say(d["text"])
        elif what == "power":
            self.battery_news(d["battery"], d["charging"])
        elif what == "trouble":
            if d["code"] in APP_RIGHTS and (d["code"] != "codes_off" or self.svc.option("codes")):
                self.trouble.add(d["code"])
            self.publish_soon()
        elif what == "copy":
            self.svc.spawn(self.copy(d["text"], d["clear_after"]))

    def say(self, text):
        """A sentence about the person's own press: while the shell is quiet it is named as an answer to a press is
        (its own action's name, which the shell lets through), as service.loud() does for the others."""
        if not self.model.locked:
            name = "omarchy-action" if self.quiet.now() else None
            self.quiet.card(8000)
            self.popups.show({"key": "say", "headline": common.escape_popup(common.PHONE["name"]),
                              "body": common.escape_popup(text), "buttons": [],
                              "timeout_ms": 8000, "replace": True, "app_name": name})

    def show_card(self, d):
        """A card of a part (files), with the alerts' pop-up queue: the same as an alert's own."""
        self.carry_out(d)

    def send(self, message):
        if message.get("do") == "open":         # first the phone must let the app start it, for this click alone
            self.opens[message["id"]] = asyncio.get_running_loop().create_future()
            self.svc.spawn(self.open_on_phone(message))
        else:
            self.write(message)

    async def open_on_phone(self, message):
        """Android lets the app start a chat from behind only while it may draw over other apps. The phone's
        program switches that on for this click and it goes off as soon as the app has answered. With a phone
        program that is old or silent the "open" goes as it always did."""
        try:
            if self.model.locked:               # this computer has locked meanwhile
                return
            screen = self.svc.part("screen")
            leave = getattr(screen, "leave_app", None)
            if leave is not None:
                await leave()
            if self.model.locked or self.svc.locked() is not False:
                return
            await self.svc.link.request("open-window", limit=WINDOW_ASK)
            self.write(message)
            await asyncio.wait({self.opens[message["id"]]}, timeout=alerts.OPEN_LIMIT)
        finally:
            del self.opens[message["id"]]
            if not self.opens:                  # never under another click's feet
                await self.svc.link.request("close-window", limit=WINDOW_ASK)

    def write(self, message):
        if self.writer and not self.writer.is_closing():
            self.writer.write(json.dumps(message).encode() + b"\n")

    def battery_news(self, level, charging):
        """The phone's battery, from the app: passed on to the parts only while the phone's own link is down."""
        level = level if isinstance(level, int) and not isinstance(level, bool) and 0 <= level <= 100 else None
        if not self.svc.link.connected():
            self.svc.parts.each("power", level, charging is True)
        if (level, charging is True) != (self.battery, self.charging):
            self.battery, self.charging = level, charging is True
            self.publish_soon()

    def phone(self):
        """The battery and charging state the app reports, when the phone's own link is down; else nothing."""
        if self.svc.link.connected():
            return {}
        return {"battery": self.battery, "charging": self.charging}

    def publish_soon(self):
        if self.pub is None:
            self.pub = asyncio.get_running_loop().call_later(PUBLISH_GAP, self.publish_now)

    def publish_now(self):
        self.pub = None
        self.svc.publish()

    def arm(self):
        """The one timer the rules ask for: a reply without an answer, a pause that runs out."""
        if self.timer:
            self.timer.cancel()
            self.timer = None
        at = self.model.next_tick()
        if at is not None:
            self.timer = asyncio.get_running_loop().call_later(max(0, at - time.time()) + 0.01, self.ticked)

    def ticked(self):
        self.timer = None
        self.apply(self.model.tick)

    # ---------- the app's connection

    def connected(self, side=None):
        """The app's connection is up (no argument), or the service's note of a side that has said what it can do."""
        if side is None:
            return self.writer is not None
        if side == "bridge":
            self.bridge_at = time.monotonic()
        return None

    async def serve(self, reader, writer, boot):
        """One connection at a time: a new one closes the old. The computer says first who it is and its protocol,
        as the app waits for it before it takes any verb."""
        old, self.writer = self.writer, writer
        if old:
            log("app_second")
            self.lost()
            old.transport.abort()
        self.had = True
        self.trouble.clear()
        writer.write(json.dumps({"v": 1, "proto": version.PROTO, "version": version.VERSION, "who": "computer",
                                 "stream": "control"}).encode() + b"\n")
        self.apply(self.model.connected, boot)
        try:
            self.quiet.start()
            self.quiet_changed()
        except Exception as e:
            self.fault(e)
        log("app_connected")
        self.svc.publish()
        beat = self.svc.spawn(self.heartbeat(writer))
        why, n = "closed_by_phone", 0
        try:
            while line := await reader.readline():
                if not line.endswith(b"\n") or self.writer is not writer:
                    break
                try:
                    m = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(m, dict):
                    continue
                try:
                    self.heard(m)
                except Exception as e:
                    self.fault(e)
                self.confirmed(m)
                self.apply(self.model.feed, m)
                try:
                    self.icon_news(m)
                except Exception as e:
                    self.fault(e)
                if isinstance(m.get("re"), str):
                    self.answered(m["re"])
                n += 1
                if n % 20 == 0:
                    await asyncio.sleep(0)          # a flood must not hold up the screen
        except ValueError:
            why = "line_too_long"
        except (OSError, ssl.SSLError) as e:
            why = type(e).__name__
        finally:
            beat.cancel()
            writer.close()
            if self.writer is writer:
                self.writer = None
                log("app_gone", why)
                self.lost()
                self.svc.publish()

    def hello(self):
        """The computer's hello to the app: the options it may load, and whether it keeps login codes."""
        if self.writer:
            self.send({"id": secrets.token_hex(16), "do": "hello", "options": self.svc.link.loaded("app"),
                       "codes": self.svc.option("codes")})

    def icon_news(self, m):
        """An alert may need its app's icon; an answer may bring one."""
        new, ask = self.icons.answer(m)
        if m.get("type") == "alert":
            a = self.model.items.get(f"{self.model.boot}:{m.get('n')}")
            if a:
                ask += self.icons.want(a["pkg"], a["icon"])
        for request in ask:
            self.write(request)
        if new:
            self.publish_soon()

    def answered(self, rid=None):
        """One "open" has its answer, or with no id none of them will get one."""
        for i, done in self.opens.items():
            if rid in (None, i) and not done.done():
                done.set_result(None)

    def lost(self):
        self.answered()
        for answer in self.asks.values():
            if not answer.done():
                answer.set_result(None)
        self.svc.link.can["app"] = frozenset()
        self.svc.parts.each("disconnected", "app")
        self.gone_at = time.monotonic()
        self.icons.lost()
        self.quiet.stop()
        self.apply(self.model.disconnected)
        self.report()
        self.expect()

    def expect(self):
        """The app should be here: look again when its time is up, so that the panel says it is not."""
        if self.late:
            self.late.cancel()
        grace = GRACE_LOST if self.had else GRACE_NEVER
        self.late = asyncio.get_running_loop().call_later(grace + 0.1, self.publish_now)

    def heard(self, m):
        """What is not an alert rule: answers to ping and to the parts' asks, and what the app says of itself."""
        rid = m.get("re")
        if isinstance(rid, str):
            if rid in self.asks:
                if not self.asks[rid].done():
                    self.asks[rid].set_result(m)
            elif rid in self.pings and not self.pings[rid].done():
                self.pings[rid].set_result(True)
                self.battery_news(m.get("battery"), m.get("charging"))
            return
        kind = m.get("type")
        if kind == "hello":
            can = m.get("can")
            self.model.can = frozenset(x for x in can if isinstance(x, str)) if isinstance(can, list) else frozenset()
            self.svc.link.can["app"] = self.model.can
            self.trouble.discard("test_build")              # the app's own build says whether only test alerts come
            if m.get("test") is True:
                self.trouble.add("test_build")
            self.battery_news(m.get("battery"), m.get("charging"))
            self.svc.parts.each("connected", "app")
            self.hello()
            self.publish_soon()
        elif kind == "alert":
            self.counts["received"] += 1
        elif kind == "gone":
            self.counts["gone"] += 1
        elif isinstance(kind, str):
            self.svc.parts.each("message", "app", m)

    async def ask(self, do, limit=5, **kw):
        """Something of a part, to the app: its answer, or None. Not for replies, clears and "open": those have rules."""
        if not self.writer:
            return None
        rid = secrets.token_hex(16)
        answer = self.asks[rid] = asyncio.get_running_loop().create_future()
        try:
            self.write({"id": rid, "do": do, **kw})
            return await asyncio.wait_for(answer, limit)
        except asyncio.TimeoutError:
            log("app_asked", do, int(limit))
            return None
        finally:
            self.asks.pop(rid, None)

    def confirmed(self, m):
        """Before the rules see the phone's answer to a reply: they drop a row whose alert has already left."""
        rid = m.get("re")
        waiting = self.model.pending.get(rid) if isinstance(rid, str) else None
        if waiting and waiting[2] == "reply" and m.get("ok") is True and (a := self.model.items.get(waiting[0])):
            self.replied.pop(waiting[0], None)
            self.replied[waiting[0]] = a["sent"] + 1
            while len(self.replied) > 20:
                del self.replied[next(iter(self.replied))]

    async def heartbeat(self, writer):
        misses = 0
        while self.writer is writer:
            if not misses:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.kick.wait(), PING_OPEN if self.svc.parts.busy() else PING_REST)
                self.kick.clear()
            if self.writer is not writer:
                return
            rid = secrets.token_hex(16)
            answer = self.pings[rid] = asyncio.get_running_loop().create_future()
            try:
                self.write({"id": rid, "do": "ping"})
                await asyncio.wait_for(answer, PING_LIMIT)
                misses = 0
            except asyncio.TimeoutError:
                if common.network_kind() is None and not self.svc.parts.busy():
                    misses = 0                  # no network here: keep the link, ask when one is back
                    continue
                misses += 1
                if misses >= MISSES:
                    log("app_pings", misses)
                    writer.transport.abort()
                    return
            finally:
                self.pings.pop(rid, None)

    def dropped(self):
        """The service closes the link on purpose: the app dials again by itself."""
        if self.writer:
            self.writer.transport.abort()
        self.apply(self.model.tick)

    def woke(self):
        """After sleep: the link is asked, not dropped, and what ran out meanwhile is looked at."""
        self.kick.set()
        self.apply(self.model.tick)

    def network_changed(self):
        self.kick.set()

    # ---------- this computer

    def locked_changed(self):
        locked = self.svc.locked()
        unseen = ()
        if locked is not False and not self.model.locked:
            unseen = self.popups.close_all()
            self.show = None
        self.apply(self.model.set_locked, locked)
        if unseen:
            self.apply(self.model.hold, unseen)

    def option_changed(self, name):
        if name == "codes":
            self.apply(self.model.set_codes, self.svc.option("codes"))
            self.hello()
        elif name == "replies":
            self.model.replies = self.svc.option("replies")
            self.svc.publish()

    def quiet_changed(self):
        self.apply(self.model.set_quiet, self.quiet.now())
        if self.quiet.dnd != self.dnd_passed:
            self.dnd_passed = self.quiet.dnd
            self.svc.parts.each("dnd_changed", self.quiet.dnd)

    def may_tell(self):
        """A notice may be shown now: the computer is unlocked, not quiet or full screen, and alerts are not paused."""
        return (self.svc.locked() is False and not self.quiet.now()
                and self.model.paused_until is None)

    async def copy(self, code, life):
        """The login code on the clipboard, marked as a password, for `life` s. A child holds our copy only: it ends by
        itself, when another copy replaces it, and with the service. The code is given on standard input."""
        wl = shutil.which("wl-copy")
        if not wl or shutil.which("timeout") is None:
            log("code_failed")
            return self.say(COPY_FAILED)
        self.end_clip()
        try:
            p = await asyncio.create_subprocess_exec(
                "timeout", str(int(life)), wl, "--foreground", "--sensitive", stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            p.stdin.write(code.encode())
            await p.stdin.drain()
            p.stdin.close()
        except (OSError, ConnectionError):
            log("code_failed")
            return self.say(COPY_FAILED)
        self.clip = p

    def end_clip(self):
        if self.clip is not None and self.clip.returncode is None:
            common.end_group(self.clip)
        self.clip = None

    # ---------- what the service asks

    def in_call(self):
        """A call was shown on this computer within CALL_SOUND: the phone's sound is silent here while it is."""
        return self.connected() and self.model.calling(time.time())

    async def show_phone(self, locked):
        """The phone has opened a chat: its window comes up, or forward. A locked phone gets it too, to be
        unlocked there."""
        if self.model.locked:                       # this computer has locked since the button was pressed
            return
        screen = self.svc.part("screen")
        if screen is None:
            return
        leave = getattr(screen, "leave_app", None)
        if leave is not None:
            await leave()
        if self.model.locked or self.svc.locked() is not False:     # locked or unknown: no window
            return
        card = "lock" in self.svc.link.can.get("bridge", ())     # the lock option asks for the PIN itself
        if not screen.want:
            ok, _ = self.svc.do(["screen", "toggle"])
        else:
            ok = True
            self.svc.spawn(self.bring_forward(locked))
        if ok and screen.phase != "open":
            screen.why = "alert"
            self.svc.publish()
        if ok and locked and not card:
            self.say(alerts.UNLOCK_PHONE)

    async def bring_forward(self, locked):
        screen = self.svc.part("screen")
        it = f'title:^{UNLOCK_CARD}$' if locked and screen and screen.phase == "locked" else "class:^pocketside$"
        for what in (f'hl.dsp.focus({{ window = "{it}" }})',
                     f'hl.dsp.window.alter_zorder({{ mode = "top", window = "{it}" }})'):
            await self.svc.hypr("dispatch", what)

    def summon(self):
        """The shell's summon call for this plugin, and nothing else: no show, no alert state, no publish."""
        if shutil.which("omarchy-shell"):
            self.svc.spawn(run(shell(), "-q", "shell", "summon", "harbor-initiative.pocketside", "{}"))

    def show_panel(self, alert):
        """The bar item opens its panel on this alert, for a few seconds."""
        self.show = {"id": alert, "seq": int(time.time() * 1000), "at": time.time()}
        self.svc.publish()
        self.summon()

    # ---------- for the service and the parts

    def state(self):
        """The alert keys of state.json. While locked, no alert is in it at all."""
        try:
            s = self.model.state()
        except Exception as e:
            self.fault(e)
            s = {"alerts": [], "unread": 0, "paused_until": None, "silenced": []}
        fresh = self.show and not self.model.locked and time.time() - self.show["at"] < SHOW_LIFE
        s["show"] = {"id": self.show["id"], "seq": self.show["seq"]} if fresh else None
        s["run"], s["replied"] = self.started, {} if self.model.locked else dict(self.replied)
        unlocked = self.svc.locked() is False and not self.model.locked
        for row in s["alerts"]:
            a = self.model.items.get(row["id"]) or {}
            row["tried"] = self.tried[row["id"]]
            row["icon"] = self.icons.path(row["pkg"], a.get("icon"))
            if unlocked and a and any(v is True for v in self.svc.parts.each("mark_alert", a)):
                row["mark"] = True
            # a reply that was not sent, said on its own row; "gone" when the alert has also left the phone
            if a.get("unsent") and row["status"] != "sending":
                row["refused"] = "gone" if a.get("held") else "unsent"
        self.tried = collections.Counter({i: n for i, n in self.tried.items() if i in self.model.items})
        if self.out():
            s["alerts_out"] = True
        return s

    def out(self):
        """The person left the phone's app out at setup, and no app has come since: nothing asks for it."""
        return self.svc.setting("alerts") is False and self.writer is None

    def need(self):
        """What the panel should say about the alerts, or None."""
        def need(code, text):
            return {"code": code, "text": text, "action": "setup", "label": "Set up"}
        if self.out():
            return None
        if not (common.LINK / "app.crt").exists():
            return need("app_missing", "Set up alerts from your phone.")
        for code in TROUBLE:
            if code in self.trouble and (code != "codes_off" or self.svc.option("codes")):
                return need(code, TROUBLE[code])
        if self.writer or not self.svc.link.connected():
            return None
        away = time.monotonic() - max(self.gone_at, self.bridge_at)
        if away > (GRACE_LOST if self.had else GRACE_NEVER):
            return need("app_silent", "Your phone isn't sharing alerts. Choose Set up again.")
        return None

    def report(self, every=0):
        """Counts for the log, now and then. Never what they were about."""
        if time.monotonic() - self.reported < every:
            return
        total = self.counts + self.popups.counts
        if total:
            log("alerts_counts", round(time.monotonic() - self.reported), total["received"], total["popups"],
                total["closed"], total["gone"], total["replies"], total["failed"])
        if self.popups.why:
            w = self.popups.why
            log("alerts_why", w["new"], w["back"], w["changed"], sum(w.values()) - w["new"] - w["back"] - w["changed"])
        self.counts.clear()
        self.popups.counts.clear()
        self.popups.why.clear()
        self.reported = time.monotonic()

    async def stop(self):
        self.quiet.stop()
        for t in (self.timer, self.pub, self.late):
            if t:
                t.cancel()
        self.end_clip()
        self.report()
