# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's music, as an MPRIS player on the session bus. Omarchy's bar and media keys see it and steer it.

The name is held only while the phone plays, or did in the last 10 minutes, on an unlocked computer with the alerts
app connected and the option on. Keys go to the phone's own player, never as media key events. Timers: one for a
retry, one for the 10 minutes, one for the 1 s between two signals. Nothing polls.
"""
import asyncio
import time

import bus
import common
from bus import Variant
from common import log
from files import plain
from parts import Part

NAME = "org.mpris.MediaPlayer2.pocketside"
PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
PROPS, INTRO, PEER = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.Introspectable", "org.freedesktop.DBus.Peer"
BUS_IFACE, BUS_PATH = "org.freedesktop.DBus", "/org/freedesktop/DBus"
KEYS = ("play", "pause", "next", "previous")
STATES = ("playing", "paused", "none")
KEEP = 600                                  # seconds a paused phone keeps the name
STEPS = (1, 2, 5, 15, 30, 60)               # between tries at the bus or the name; the last one stays
PLAYER_KEY = {"Play": "play", "Pause": "pause", "Stop": "pause", "Next": "next", "Previous": "previous"}
TEXT = {
    "locked": "Unlock this computer first.",
    "none": "There's no music on your phone to control.",
    "left_out": "Phone music here needs Pocketside's app on your phone. Put it in with: pocketside setup app",
    "old": common.LINK_TEXT["phone_old"],
}
# (interface, member) -> the signature a call must have. Anything else is an error answer.
CALLS = {(PEER, "Ping"): "", (INTRO, "Introspect"): "", (PROPS, "Get"): "ss", (PROPS, "GetAll"): "s",
         (PROPS, "Set"): "ssv", (ROOT, "Raise"): "", (ROOT, "Quit"): "",
         **{(PLAYER, m): "" for m in (*PLAYER_KEY, "PlayPause")}}
INTROSPECT = f"""<node>
<interface name="{INTRO}"><method name="Introspect"><arg type="s" direction="out"/></method></interface>
<interface name="{PEER}"><method name="Ping"/></interface>
<interface name="{PROPS}"><method name="Get"/><method name="GetAll"/><method name="Set"/></interface>
<interface name="{ROOT}"><method name="Raise"/><method name="Quit"/></interface>
<interface name="{PLAYER}"><method name="Play"/><method name="Pause"/><method name="PlayPause"/>
<method name="Stop"/><method name="Next"/><method name="Previous"/></interface></node>"""
UNKNOWN_METHOD = "org.freedesktop.DBus.Error.UnknownMethod"
UNKNOWN_OBJECT = "org.freedesktop.DBus.Error.UnknownObject"
UNKNOWN_IFACE = "org.freedesktop.DBus.Error.UnknownInterface"
UNKNOWN_PROP = "org.freedesktop.DBus.Error.UnknownProperty"
INVALID = "org.freedesktop.DBus.Error.InvalidArgs"
DENIED = "org.freedesktop.DBus.Error.AccessDenied"


def _wrap(sig, value):
    """A stored value (plain, a{sv} as a dict of pairs) as the Variant the bus wants."""
    if sig == "a{sv}":
        return Variant(sig, {k: _wrap(*v) for k, v in value.items()})
    return Variant(sig, value)


class Option(Part):
    COMMANDS = ("media",)

    def __init__(self, svc):
        super().__init__(svc)
        self.now = None             # the phone's last word: title, artist, app, state, can; None when not known
        self.track = (None, 0)      # (title, artist, app) of the current track, and its number
        self.last_playing = None    # monotonic time of the last "playing"
        self.bus = None             # our connection, or None
        self.opening = self.requesting = self.held = self.stopping = False
        self.shown = None           # what the bus was last told: name -> (signature, value)
        self.sent_at = 0.0
        self.step = 0               # how many tries have failed in a row
        self.timers = {}            # "retry", "expire", "quiet" -> the one timer of that kind

    # ---------- the parts' hooks

    def names(self):
        if self.svc.setting("alerts") is False:
            return []
        app = self.svc.part("alerting")
        if app is None or not app.connected() or "media" not in self.svc.link.can["app"]:
            return []
        return ["music"]

    def command(self, cmd, said):
        key = cmd[1] if len(cmd) == 2 else None
        if key not in KEYS:
            return False, "That command wasn't understood."
        if self.svc.setting("alerts") is False:
            return False, TEXT["left_out"]
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        app = self.svc.part("alerting")
        if app is not None and app.connected() and "media" not in self.svc.link.can["app"]:
            return False, TEXT["old"]
        if not self.now or key not in self.now["can"]:
            return False, TEXT["none"]
        self.svc.spawn(self._steer(key))
        return True, ""

    def message(self, side, m):
        # the app's word about its player, after each greeting and at each change; a hostile app gets no more than this
        if side != "app" or m.get("type") != "media" or "media" not in self.svc.link.can["app"]:
            return
        state = m.get("state")
        if state not in STATES:
            log("option_note", "music", "key", "none")
            return
        can = m.get("can")
        can = frozenset(k for k in can if k in KEYS) if isinstance(can, list) else frozenset()
        now = {"title": plain(m.get("title")), "artist": plain(m.get("artist")), "app": plain(m.get("app")),
               "state": state, "can": can}
        key = (now["title"], now["artist"], now["app"])
        if key != self.track[0]:
            self.track = (key, self.track[1] + 1)               # a new track, a new track id
        if state == "playing":
            self.last_playing = time.monotonic()
        self.now = now
        self._sync()

    def connected(self, side):
        pass                        # the app's greeting is followed by its media word

    def disconnected(self, side):
        if side == "app":
            self.now = None         # what it said before is not news after the link is back
            self._sync()

    def locked_changed(self):
        self._sync()

    def option_changed(self, name):
        if name == "music":
            self._sync()

    async def stop(self):
        self.stopping = True
        for name in list(self.timers):
            self._cancel(name)
        job = self._detach(close=True)
        if job:
            await self._let_go(*job)

    # ---------- deciding

    def _why(self):
        """None while the name is wanted; "gone" for a time (locked, link down, not known); "over" for good."""
        if self.svc.setting("alerts") is False or not self.svc.option("music"):
            return "over"
        if "media" not in self.svc.link.can["app"] or self.svc.locked() is not False or self.now is None:
            return "gone"
        if self.now["state"] == "playing":
            return None
        if self.now["state"] == "paused" and self.last_playing is not None \
                and time.monotonic() - self.last_playing < KEEP:
            return None
        return "over"

    def _sync(self):
        if self.stopping:
            return
        why = self._why()
        if why is not None:
            self._cancel("retry")
            self._cancel("expire")
            job = self._detach(close=why == "over")
            if job and (job[1] or job[2]):
                self.svc.spawn(self._let_go(*job))
            return
        if self.now["state"] == "paused":
            self._timer("expire", KEEP - (time.monotonic() - self.last_playing) + 1, self._sync)
        else:
            self._cancel("expire")
        # the flags are set here, not in the task: two calls in a row must not start two connections
        if self.bus is None:
            if not self.opening and "retry" not in self.timers:
                self.opening = True
                self.svc.spawn(self._open())
        elif not self.held:
            if not self.requesting and "retry" not in self.timers:
                self.requesting = True
                self.svc.spawn(self._own())
        self._announce()

    def _detach(self, close):
        """Forget the name (and the bus, when for good) at once; the caller lets go of it on the bus."""
        b, held = self.bus, self.held
        self.held, self.shown = False, None
        if b is None:
            return None
        if close:
            self.bus = None
            b.on_lost = None
        return b, held, close

    async def _let_go(self, b, held, close):
        if held and b.sock:
            try:
                await b.call(BUS_IFACE, BUS_PATH, BUS_IFACE, "ReleaseName", "s", NAME)
            except (bus.DBusError, OSError, asyncio.TimeoutError):
                pass
        if close:
            b.close()

    def _later(self):
        """One more try, at the next distance: only ever called while something is to be shown."""
        self._cancel("retry")
        self._timer("retry", STEPS[min(self.step, len(STEPS) - 1)], self._sync)
        self.step += 1

    # ---------- the bus

    def _address(self):
        return bus.session_address()

    async def _open(self):
        b = None
        try:
            address = self._address()
            if not address:
                raise OSError("no session bus")
            b = bus.Bus(address)
            b.serve = self._call
            b.on_lost = lambda: self._lost(b)
            await b.connect()
            if self.stopping or self.bus is not None:       # not wanted any more, or one is already here
                b.close()
                return
            self.bus = b
        except Exception:                  # the bus may be down: a try later, never a loop
            if b is not None:
                b.close()
            log("option_note", "music", "key", "none")
            self._later()
        finally:
            self.opening = False
            self._sync()

    def _lost(self, b):
        if b is not self.bus:
            return
        self.bus, self.held, self.shown = None, False, None
        log("option_note", "music", "key", "none")
        if self._why() is None:
            self._later()

    async def _own(self):
        b = self.bus
        try:
            got = (await b.call(BUS_IFACE, BUS_PATH, BUS_IFACE, "RequestName", "su", NAME, 4))[0]
            if b is not self.bus:
                return
            if got in (1, 4):
                self.held, self.step = True, 0
            else:
                log("option_note", "music", "key", "none")
                self._later()
        except (bus.DBusError, OSError, asyncio.TimeoutError):
            if b is self.bus:
                log("option_note", "music", "key", "none")
                self._later()
        finally:
            self.requesting = False
            self._sync()

    # ---------- what the bus is told

    def _root(self):
        return {"CanQuit": ("b", False), "CanRaise": ("b", False), "HasTrackList": ("b", False),
                "Identity": ("s", "Phone"), "SupportedUriSchemes": ("as", []),
                "SupportedMimeTypes": ("as", [])}

    def _player(self):
        now = self.now or {"title": "", "artist": "", "app": "", "state": "none", "can": frozenset()}
        can = now["can"]
        meta = {"mpris:trackid": ("o", f"{PATH}/phone/track/{self.track[1]}"),
                "xesam:title": ("s", now["title"]),
                "xesam:artist": ("as", [now["artist"]] if now["artist"] else []),
                "xesam:album": ("s", now["app"])}
        return {"PlaybackStatus": ("s", "Playing" if now["state"] == "playing" else "Paused"),
                "Metadata": ("a{sv}", meta), "Rate": ("d", 1.0), "MinimumRate": ("d", 1.0),
                "MaximumRate": ("d", 1.0), "CanGoNext": ("b", "next" in can),
                "CanGoPrevious": ("b", "previous" in can), "CanPlay": ("b", "play" in can),
                "CanPause": ("b", "pause" in can), "CanSeek": ("b", False), "CanControl": ("b", True)}

    def _announce(self):
        """PropertiesChanged for what changed only, at most one a second; the rest waits for the timer."""
        if not self.held or self.bus is None:
            self.shown = None
            return
        props = self._player()
        if self.shown is not None and props != self.shown:
            wait = self.sent_at + 1 - time.monotonic()
            if wait > 0:
                self._timer("quiet", wait, self._announce)
                return
            changed = {k: _wrap(*v) for k, v in props.items() if self.shown.get(k) != v}
            self.sent_at = time.monotonic()
            self.bus.signal(PATH, PROPS, "PropertiesChanged", "sa{sv}as", PLAYER, changed, [])
        self.shown = props

    # ---------- what comes in from the session bus

    def _call(self, b, c):
        if c.path != PATH:
            return b.error(c, UNKNOWN_OBJECT, "Nothing lives at that path.")
        want = CALLS.get((c.iface, c.member))
        if want is None:
            return b.error(c, UNKNOWN_METHOD, "There is no such method.")
        if c.args is None or c.sig != want:
            return b.error(c, INVALID, "The arguments don't fit.")
        if c.iface == PEER or c.iface == ROOT:
            return b.reply(c)
        if c.iface == INTRO:
            return b.reply(c, "s", INTROSPECT)
        if c.iface == PROPS:
            return self._props_call(b, c)
        if c.member == "PlayPause":
            key = "pause" if self.now and self.now["state"] == "playing" else "play"
        else:
            key = PLAYER_KEY[c.member]
        if self.now and key in self.now["can"]:
            self.svc.spawn(self._steer(key))     # at once; the bus shows what the phone says, not this
        b.reply(c)

    def _props_call(self, b, c):
        if c.member == "Set":
            return b.error(c, DENIED, "Read only.")
        if c.args[0] not in (ROOT, PLAYER):
            return b.error(c, UNKNOWN_IFACE, "There is no such interface.")
        props = self._root() if c.args[0] == ROOT else self._player()
        if c.member == "GetAll":
            return b.reply(c, "a{sv}", {k: _wrap(*v) for k, v in props.items()})
        if c.args[1] not in props:
            return b.error(c, UNKNOWN_PROP, "There is no such property.")
        b.reply(c, "v", _wrap(*props[c.args[1]]))

    async def _steer(self, key):
        """The key to the phone's own player. No answer, or a refusal: one line, no title."""
        alerting = self.svc.part("alerting")
        answer = await alerting.ask("media", key=key) if alerting is not None else None
        if not (isinstance(answer, dict) and answer.get("ok") is True):
            log("option_note", "music", "key", "refused")

    # ---------- timers: one of each kind

    def _timer(self, name, delay, fn):
        if name not in self.timers:
            self.timers[name] = asyncio.get_running_loop().call_later(max(0.0, delay), self._fired, name, fn)

    def _fired(self, name, fn):
        self.timers.pop(name, None)
        fn()

    def _cancel(self, name):
        t = self.timers.pop(name, None)
        if t:
            t.cancel()
