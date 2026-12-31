# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The pocketside service: one event loop, the phone's link (link.py) and the parts (parts.py). Anything slow runs
as a task or a child process. The service answers the command line on its socket, publishes state.json, and
restarts itself through systemd when an option changes.

What the parts may use (a part gets this object as `self.svc`):
  svc.part(name)            the part with that name (screen, alerts, alerting, files, share, page, or an option),
                            or None when it is off, broken or missing
  svc.option(name)          True when the switch or option is on
  svc.setting(key)          "size", "quality", "port", "folders" (a dict), "on" (a dict), from settings.json
  svc.locked()              True, False, or None (unknown: counts as locked)
  svc.spawn(coro)           run a coroutine as a task of the service; its exceptions are logged
  svc.publish()             write state.json now (cheap; call after every change of what the state shows)
  svc.tell(text)            a pop-up with the phone's name, from a plain sentence
  svc.hypr(*args)           hyprctl in the running session: its output, or None
  svc.link                  the phone's link (link.py): bridge (its connection or None), connected(),
                            request(verb, limit=, utf8=, **fields) (awaited: the answer or None), ticket(side)
                            -> (ticket, future of (reader, writer)), data (set: writers of open data streams),
                            ended (dict: request id -> future for a stream that ends), phone (dict: name, model,
                            sdk, width, height, corner, dialer, battery, charging, net, sound, locked, secure),
                            can (dict: "bridge" and "app" -> frozenset of what each has said it can do),
                            at_home(), try_now(seconds), drop(why)
A part's hooks are the methods of parts.Part; the core calls each on every part, and calls a hook a part does not
override never. A part's COMMANDS are the first words of the commands it takes; `command(cmd, said)` answers
(ok, sentence) at once, and `said` is the text the user typed for it (a reply, an address, a search word), which
never appears on the command line.

What each core module must offer (the names in `ready` are the ones it gives while it works; a module that is
missing or raises on import is logged once and its names are missing; nothing else breaks):
  screen.py   class Part. COMMANDS ("screen", "sound"). names: "screen", "sound". state(): "screen" {"state":
              closed|opening|open|locked, "error", "ratio" (height/width), "corner" (corner/width)} and "sound".
              Uses start() (its scrcpy stand-in on RUN/adb.sock, its tasks), busy() ("open" while a window is up),
              hold() (a sentence while a window is up), gate(why), connected/disconnected("bridge"), locked_changed,
              woke, dropped, network_changed, option_changed("size"|"quality"|"sound"). Opens its streams with
              link.request("screen-start", ...) and link.ticket("bridge"); ends them with "screen-stop".
              Hyprland: svc.hypr. Picture numbers: settings.picture(quality, svc.link.at_home()).
  alerting.py class Part. Takes the alerts app's control stream: `async serve(reader, writer, boot)` returns when it
              ends. told.json (in RUN: what was told, as salted hashes, a new salt at each login) stays over a
              restart, so nothing is told twice. connected() -> bool. ask(do, limit=, **fields) -> the app's answer or None. dropped() closes the
              app. woke(), network_changed(), locked_changed(). names: "alerts"; "pause" and "replies" when on.
              state(): "alerts" (list), "unread", "paused_until", "silenced", "replied", "run", "show".
              need(): the listener right missing, when it is. phone(): battery, charging when no helper is up.
  alerts.py   class Part. COMMANDS ("alert", "alerts", "silence"). Pop-ups and the alerts' own commands; asks the
              app through svc.part("alerting").ask(...). Words (a reply) come as `said`.
  files.py    class Part. COMMANDS ("send", "cancel", "photos", "photo", "ask"). names: "send", "photos",
              "clipboard" (while on). state(): "photos" {state, items, error}, "transfer", "ask" (the held files:
              {n, kind, name, size, until}). hold() while a transfer runs. message("bridge", m) takes the phone's
              clipboard messages. Held files (switch save off) wait in common.CACHE / "held", their list in
              held/index.json (600) with the time each came: they must survive a restart, so the service never
              cleans CACHE, and start() drops only those older than 10 minutes. Nothing about them is named while
              svc.locked() is not False. locked_changed(): once svc.locked() is False again, one pop-up
              (svc.tell) names what waits, once. stop() writes the index; nothing is shown after it.
  share.py    class Part. COMMANDS ("share",). Offers from the phone's Share menu (messages from the app: "share").
              Honours the switches "save" and "links" and holds no files past 10 minutes.
  page.py     class Part. COMMANDS ("page",). names: "page". Sends an address to the phone's browser through
              link.request("open-link", url=...). The address comes as `said`.
Options (options/<name>/__init__.py, class Option) follow the same rules; their names join `ready` only when their
`names()` returns them (a loaded option that does not work now is absent from `ready`).
An option whose `android` range leaves out the phone's API level is not loaded: its name is in `impossible` in the
state, not in `broken`. `needs` says `service_old` while the plugin's manifest.json (its folder is in placed.json)
names a newer version than this service's.

The command socket takes one line of at most 12,000 bytes; an argument is at most 200 characters, a path or a
set value at most 4,096. Its answer is one line {"ok", "text"}."""
import asyncio
import copy
import fcntl
import json
import os
import re
import signal
import socket
import sys
import time
from pathlib import Path

import common
import link
import parts
import settings
import version
from common import CTL, RUN, STATE_FILE, log

STATE_MAX = 120_000                 # characters of the state file: over it, the oldest alerts go first
HELD = "That couldn't be saved. It holds until Pocketside restarts."
LOCK = None                      # the one service's lock file, held while the process runs
LINE_MAX = 12_000                   # bytes of one command line
ARG_MAX, PATH_MAX = 200, 4096       # characters of an argument; of a path or a set value
UNIT = "pocketside"                 # the systemd user unit
PLUGIN_EVERY = 3600                # s between two looks at the plugin's version, besides those its files cause
SET_KEYS = ("size", "quality", "link", "photos-folder", "files-folder")
NEEDS_TEXT = {
    "setup": "Set up Pocketside.",
    "tailscale_off_here": "Tailscale is off on this computer.",
    "lan_off_here": "This computer has no local network address. Connect it to Wi-Fi or a cable.",
    "service_old": "Pocketside's service is older than its plugin. Finish the update.",
}
PLUGIN_GONE = "The plugin folder is gone; run pocketside uninstall to finish."


def settings_stamp():
    """The file state of settings.json, or None when it is missing."""
    try:
        st = settings.FILE.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def hyprland_folder():
    """The running Hyprland's folder, the newest if there are several."""
    base = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "hypr")
    try:
        found = [os.path.join(base, n) for n in os.listdir(base)]
        found = [f for f in found if os.path.exists(os.path.join(f, ".socket.sock"))]
        return max(found, key=os.path.getmtime) if found else None
    except OSError:
        return None


class Service:
    def __init__(self):
        self.settings = settings.load()
        self.settings_stamp = settings_stamp()
        self.tasks = set()
        self.locked_file = RUN / "locked"
        self.locked_file.unlink(missing_ok=True)     # noted before is not trusted: parts see unknown/locked
        self.unwritten = False
        self.over_logged = False        # the state's size is logged once for each time it is over
        self.restart_for = None         # an option that changed: the restart is asked after its answer is out
        self.codes_running = self.codes_again = False     # one setup rights run at a time, then one more if asked
        self.held = None                # settings that could not be written: held in memory until Pocketside restarts
        self.stop_now = None            # set by run(); quit() ends the run
        self.exit_code = 0
        self.plugin_newer = False       # the plugin's manifest names a newer version than this service's
        self.plugin_gone = False        # the plugin folder placed.json names has been deleted
        self.plugin_kick = asyncio.Event()
        self.settings_kick = asyncio.Event()
        self.link = link.Link(self)
        self.parts = parts.Parts(self)

    # ---------- what the parts use

    def part(self, name):
        return self.parts.all.get(name)

    def option(self, name):
        self.refresh_settings()
        return self.settings["on"].get(name) is True

    def setting(self, key):
        self.refresh_settings()
        return self.settings.get(key)

    def locked(self):
        try:
            return {"yes": True, "no": False}.get(self.locked_file.read_text())
        except OSError:
            return None

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self._done)
        return t

    def _done(self, t):
        self.tasks.discard(t)
        if not t.cancelled() and t.exception():
            e = t.exception()
            log("internal", type(e).__name__, link.where(e).rsplit(" ", 1)[-1])

    def loud(self):
        """The sender's name that the shell shows also while it is quiet (Do Not Disturb, a full screen), or None when
        it is not quiet. Only for an answer to the person's own hand a moment ago: a press here, a share there."""
        quiet = getattr(self.part("alerting"), "quiet", None)
        return "omarchy-action" if quiet and (quiet.now() or quiet.read_dnd()) else None

    def tell(self, text, pressed=False):
        if self.locked() is not False:
            return
        self.spawn(common.popup(text, app=self.loud() if pressed else None))

    async def hypr(self, *args):
        """hyprctl in the running session: what it prints, or None. Its arguments are the service's own."""
        folder = hyprland_folder()
        if not folder:
            return None
        text = await common.capture("hyprctl", "-i", Path(folder).name, *args, t=5)
        return text or None

    # ---------- the state file

    def phone_block(self):
        ph = self.link.phone
        up = self.link.connected()
        app = self.parts.all.get("alerting")
        app_up = bool(app and app.connected())
        return {"name": common.PHONE["name"], "model": ph["model"], "connected": up, "app": app_up, "bridge": up,
                "since": ph["since"], "reason": self.link.reason(),
                "battery": ph["battery"], "charging": ph["charging"], "locked": ph["locked"]}

    def needs_now(self):
        """What the user is asked to do now, or None. A setup that just stopped repeats its sentence for a while."""
        if not common.set_up():
            return {"code": "setup", "text": NEEDS_TEXT["setup"], "action": "setup", "label": "Set up"}
        if self.plugin_gone:
            return {"code": "plugin_gone", "text": PLUGIN_GONE, "action": None, "label": None}
        if self.link.transport == "lan":
            if self.link.lan_off:
                return {"code": "lan_off_here", "text": NEEDS_TEXT["lan_off_here"], "action": "setup",
                        "label": "Set up"}
        elif self.link.tailscale_off:
            return {"code": "tailscale_off_here", "text": NEEDS_TEXT["tailscale_off_here"], "action": "start",
                    "label": "Turn on"}
        if self.plugin_newer:
            return {"code": "service_old", "text": NEEDS_TEXT["service_old"], "action": "update",
                    "label": "Finish the update"}
        need = self.link.needs
        app = self.parts.all.get("alerting")
        if need and need["code"] == "wireless_debugging" and not (app and app.connected()):
            need = None                 # about wireless debugging only while the alerts app is here to show it
        return need or self.parts.need()

    def publish(self):
        self.refresh_settings()
        ready = self.parts.ready()
        state = {
            "v": 1, "time": int(time.time()), "version": version.VERSION, "proto": version.PROTO,
            "phone": {**self.phone_block(), **self.parts.phone()},
            "locked": self.locked() is not False,
            "needs": self.needs_now(),
            "on": dict(self.settings["on"]),
            "broken": sorted(set(self.parts.broken) | set(self.link.failed)),
            "impossible": sorted(self.parts.impossible),
            "ready": sorted(set(ready)),
            **self.parts.state(),
        }
        try:
            text = json.dumps(state)
        except (TypeError, ValueError) as e:      # a value the core built cannot be written: the last state stays
            log("state_bad", type(e).__name__)
            return
        if len(text) > STATE_MAX:
            text = self.shrink(state)
        try:
            common.write_file(STATE_FILE, text)
            self.unwritten = False
        except FileNotFoundError:                 # the folder went away: not ours to rebuild, so the service ends
            self.quit(1, "state_file")
        except OSError as e:                      # never stop the caller; the next publish tries again
            if not self.unwritten:
                log("state_unwritten", errno_name(e))
            self.unwritten = True

    def shrink(self, state):
        """The state over its size: the oldest alerts go first; when none are left and it is still too long, the
        largest keys go, one at a time, and the log says so. The text is never longer than STATE_MAX."""
        alerts = sorted(state.get("alerts") or [], key=lambda a: a.get("when") or 0)

        def fits(dropped):                        # dropping more of the oldest only makes it smaller
            return len(json.dumps({**state, "alerts": alerts[dropped:]})) <= STATE_MAX
        lo, hi = 0, len(alerts)
        while lo < hi:                            # the fewest that must go, found by halving: a few dumps, not one each
            mid = (lo + hi) // 2
            if fits(mid):
                hi = mid
            else:
                lo = mid + 1
        state = {**state, "alerts": alerts[lo:]}
        left = 0
        while len(json.dumps(state)) > STATE_MAX and state:
            del state[max(state, key=lambda k: len(json.dumps(state[k])))]
            left += 1
        if left and not self.over_logged:
            common.log("state_over", left)
        self.over_logged = bool(left)
        return json.dumps(state)

    # ---------- the command socket

    async def command(self, reader, writer):
        try:
            m = json.loads(await asyncio.wait_for(reader.readline(), 2))
            cmd = m["cmd"]
            if not (isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd)):
                raise ValueError
            limit = PATH_MAX if cmd[0] in ("send", "set") else ARG_MAX
            if not all(len(x) <= limit for x in cmd):
                raise ValueError
            said = m.get("input")                 # words the user typed: never an argument, never logged
            if not (said is None or isinstance(said, str) and len(said.encode()) <= LINE_MAX):
                raise ValueError
            if cmd[0] == "applog" and cmd[1:2] != ["open"]:
                if await self.parts.applog(cmd[1:], reader, writer):
                    writer.close()
                    return
                ok, text = False, "That command wasn't understood."
            else:
                ok, text = self.do(cmd, said)
        except (ValueError, KeyError, TypeError, OSError, asyncio.TimeoutError, RecursionError):
            ok, text = False, "That command wasn't understood."
        try:
            writer.write(json.dumps({"ok": ok, "text": text}).encode() + b"\n")
            await writer.drain()
        except OSError:
            pass
        writer.close()
        if self.restart_for:
            self.restart_for = None
            self.spawn(self.restart())

    def do(self, cmd, said=None):
        """The core's own commands, then the parts'. Every command answers at once."""
        match cmd:
            case ["status"]:
                return True, "Running."
            case ["reconnect"]:
                self.link.drop("asked_to_reconnect")
                self.link.needs = None
                self.link.try_now(3)
                self.publish()
                return True, "Reconnecting."
            case ["locked", ("yes" | "no") as v]:
                common.write_file(self.locked_file, v)
                self.parts.each("locked_changed")
                if v == "no" and not self.link.connected():
                    self.link.try_now(5)
                self.publish()
                return True, ""
            case ["option", name, ("on" | "off") as word]:
                return self.switch(name, word == "on")
            case ["say"]:
                if not said or "\n" in said or len(said) > 300:
                    return False, "Say one line of up to 300 characters."
                self.tell(said)
                return True, ""
            case ["set", key, value] if key in SET_KEYS:
                return self.set_value(key, value)
            case ["model", *_] | ["internet-arm"] | ["system", *_]:
                return False, "That command wasn't understood."
        return self.parts.command(cmd, said)

    def switch(self, name, on):
        """A switch of the core takes effect at once. An option is checked against its `needs`, written, and then
        the service restarts itself: that is what loads or leaves out its code."""
        self.refresh_settings()
        if name in settings.CORE:
            ok = self.save(lambda d: d["on"].__setitem__(name, on))
            self.parts.each("option_changed", name)
            self.publish()
            if name == "codes" and ok:
                self.codes_right()
            return True, "" if ok else HELD
        if name not in settings.OPTIONS or name not in parts.option_names():
            return False, "That isn't in this copy of Pocketside."
        if on and name in self.parts.impossible:
            return False, f"{name} isn't possible on this phone."
        if on:
            try:
                option = parts.read_option(name)
            except (OSError, ValueError):
                return False, f"{name} can't be read, so it can't be turned on."
            if option["app"] and self.settings.get("alerts", True) is False:
                title = option.get("title") if isinstance(option.get("title"), str) and option.get("title") else name
                return False, f"{title} needs Pocketside's app on your phone. Put it in with: pocketside setup app"
            if option["root"] and not self.parts.system_installed(name):
                title = option.get("title") if isinstance(option.get("title"), str) and option.get("title") else name
                return False, f"{title} needs its system files. Run: sudo pocketside system {name}"
            needs = option["needs"]
            missing = [n for n in needs if not self.option(n)]
            if missing:
                return False, f"{name} needs {missing[0]} first. Turn that on first."
            programs, packages = parts.missing_programs(name)
            if programs:                            # said with the package to install, before anything is loaded
                return False, f"{name} needs {programs[0]}. Install {packages}."
        else:
            # an option this phone cannot run is never loaded, so it does not hold up one that needs it
            users = [n for n in settings.OPTIONS if self.option(n) and name in self.needs_of(n)
                     and n not in self.parts.impossible]
            if users:
                return False, f"{users[0]} needs {name}. Turn that off first."
        hold = self.parts.hold()
        if hold:
            return False, hold
        if not self.save(lambda d: d["on"].__setitem__(name, on)):
            return True, HELD           # no restart: it would load the file as it is, without this change
        if name in ("dial", "folio"):
            self.parts.each("option_changed", name)
        log("option", name, "on" if on else "off")
        log("restarting", name)
        self.restart_for = name         # asked for once the answer below is written
        return True, f"{name} is {'on' if on else 'off'}. Pocketside is restarting."

    def codes_right(self):
        """The `codes` switch changes the phone app's sensitive-notifications right through setup's own adb server.
        One run at a time; a switch during a run leads to one more run after it."""
        if self.codes_running:
            self.codes_again = True
            return
        self.codes_running = True
        self.spawn(self.codes_rights())

    async def codes_rights(self):
        try:
            while True:
                self.codes_again = False
                code, sentence = await common.setup_child("rights", "--auto", common.SETUP_AUTO_LIMIT)
                if code and code not in ("busy", "usage"):
                    self.tell(sentence or "The phone's right for login codes couldn't be changed. "
                                          "Run: pocketside setup", True)
                if not self.codes_again:
                    break
        finally:
            self.codes_running = False

    def setup_busy(self):
        """Whether setup/update/uninstall holds RUN/setup.lock right now."""
        try:
            with open(RUN / "setup.lock", "rb") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return True
                fcntl.flock(lock, fcntl.LOCK_UN)
                return False
        except OSError:
            return False

    def refresh_settings(self):
        """Read settings.json again when setup or a person wrote it outside this service. Core switch hooks run, a
        changed option set asks systemd for the usual restart, and state is published again."""
        if not hasattr(self, "settings_stamp") or not hasattr(self, "parts"):
            return False
        stamp = settings_stamp()
        if stamp == self.settings_stamp:
            return False
        self.settings_stamp = stamp
        old, new = self.settings, settings.load()
        if new == old:
            return False
        self.settings = new
        if old.get("link", "tailscale") != new.get("link", "tailscale"):
            self.link.net_kick.set()
        old_on, new_on = old.get("on", {}), new.get("on", {})
        busy = self.setup_busy()
        for name in settings.CORE:
            if (old_on.get(name) is True) == (new_on.get(name) is True):
                continue
            if name in ("keys", "dock") and busy:
                continue                     # setup's own desktop step applies the switches it just wrote
            self.parts.each("option_changed", name)
            if name == "codes" and not busy:
                self.codes_right()
        changed = [n for n in settings.OPTIONS if (old_on.get(n) is True) != (new_on.get(n) is True)]
        if changed:
            loaded = {n for n in settings.OPTIONS if n in self.parts.all}
            wanted = {n for n in settings.OPTIONS if new_on.get(n) is True}
            if loaded != wanted:
                log("restarting", sorted(set(changed) & loaded)[0] if set(changed) & loaded else sorted(changed)[0])
                self.spawn(self.restart())
        self.publish()
        return True

    async def settings_task(self):
        """Watch settings.json so switches and settings written by setup take effect while it runs."""
        watch = common.Watch({"settings.json"}, self.settings_kick.set)
        while True:
            self.settings_kick.clear()
            watch.watch(common.CONFIG)
            self.refresh_settings()
            try:
                await asyncio.wait_for(self.settings_kick.wait(), 60)
            except asyncio.TimeoutError:
                pass

    def save(self, change):
        """Edit the settings and write them. When the write fails, the change is held in memory (it is written again
        with the next change that can be written) and False is returned."""
        def edit(d):
            if self.held:
                d.update(copy.deepcopy(self.held))
            change(d)
        try:
            self.settings = settings.update(edit)
            self.settings_stamp = settings_stamp()
            self.held = None
            return True
        except OSError:
            d = copy.deepcopy(self.settings)
            edit(d)
            self.settings = self.held = settings.clean(d)
            log("settings_held")
            return False

    def needs_of(self, name):
        try:
            return parts.read_option(name)["needs"]
        except (OSError, ValueError):
            return []

    def set_value(self, key, value):
        """`set size|quality|photos-folder|files-folder VALUE`: checked, written, and the parts hear of it."""
        self.refresh_settings()
        stored = settings.check_set(key, value)
        if stored is None:
            return False, "That value isn't allowed here."
        if key in ("size", "quality", "link"):
            ok = self.save(lambda d: d.__setitem__(key, stored))
        else:
            ok = self.save(lambda d: d["folders"].__setitem__(key[:-7], stored))
        self.parts.each("option_changed", key)
        self.publish()
        return True, "" if ok else HELD

    async def restart(self):
        """Restart through systemd. The unit is --user; run by hand, nothing restarts. An option's restart is not a
        crash: the failures counted for the unit are cleared first. A failed restart is said."""
        await common.capture("systemctl", "--user", "reset-failed", UNIT, t=10)
        if not await common.run_ok("systemctl", "--user", "restart", "--no-block", UNIT, t=10):
            log("restart_failed")
            self.tell("Pocketside couldn't restart. Restart it from a terminal.")

    # ---------- the service's run

    async def run(self):
        loop = asyncio.get_running_loop()
        stop = asyncio.Event()
        for s in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(s, stop.set)
        CTL.unlink(missing_ok=True)
        server = await asyncio.start_unix_server(self.command, path=str(CTL), limit=LINE_MAX)
        os.chmod(CTL, 0o600)
        log("started")
        self.parts.start()
        self.publish()
        nl = self.watch_network()
        core = {asyncio.create_task(job()): name for name, job in (
            ("listening", self.link.listen), ("clock", self.clock), ("reconnecting", self.link.recover),
            ("plugin", self.plugin_task), ("settings", self.settings_task))}
        self.link.recover_in(link.FIRST_TRY)
        asked = asyncio.create_task(stop.wait())
        self.stop_now = stop
        done, _ = await asyncio.wait({asked, *core}, return_when=asyncio.FIRST_COMPLETED)
        dead = [t for t in done if t in core]
        for t in dead:                            # half a service is worse than none: systemd starts it again
            e = None if t.cancelled() else t.exception()
            log("stopped_working", core[t], type(e).__name__ if e else "ended")
        await self.parts.stop()                   # parts may still ask the app (a quiet lease) before it is dropped
        self.link.drop("stopping")
        server.close()
        nl.close()
        for t in list(self.tasks) + list(core) + [asked]:
            t.cancel()
        STATE_FILE.unlink(missing_ok=True)
        CTL.unlink(missing_ok=True)
        log("stopped")
        return 1 if dead or self.exit_code else 0

    def quit(self, code, why):
        """End the run with `code` (systemd starts the service again when it is not 0)."""
        log("run_gone", why)
        self.exit_code = code
        if self.stop_now:
            self.stop_now.set()

    async def clock(self):
        """Sleep shows as a jump of the boot clock over the monotonic one: that is when the links are asked."""
        def slept():
            return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
        before = slept()
        while True:
            await asyncio.sleep(20)
            if not CTL.exists():                  # the command socket was removed by hand: not ours any more
                self.quit(1, "command_socket")
            now = slept()
            if now - before > link.SLEEP_GAP:
                self.link.woke()
            before = now
            self.publish()

    async def plugin_task(self):
        """The plugin's version: looked at now, once an hour, and when its placed.json or manifest.json is written.
        Newer than this service's, needs says service_old. A deleted plugin folder cuts the link and says how to
        finish, and nothing is deleted. Nothing is looked at more often than that."""
        watch = common.Watch({"placed.json", "manifest.json"}, self.plugin_kick.set)
        faulted = None
        while True:
            self.plugin_kick.clear()
            try:
                watch.watch(common.STATE)
                folder = common.plugin_place()
                watch.watch(folder)
                if folder is not None:
                    watch.names.add(folder.name)
                    watch.watch(folder.parent)
                if folder is not None and not folder.exists():
                    if not self.plugin_gone:
                        self.plugin_gone = True
                        self.link.drop("plugin_gone", quiet=True)
                        self.tell(PLUGIN_GONE)
                        log("plugin_gone")
                        self.publish()
                    faulted = None
                    await asyncio.wait_for(self.plugin_kick.wait(), PLUGIN_EVERY)
                    continue
                theirs = common.plugin_version(folder)
                newer = theirs is not None and theirs > common.version_tuple(version.VERSION)
                if newer != self.plugin_newer:
                    self.plugin_newer = newer
                    self.publish()
                faulted = None
            except Exception as e:                # a look that fails never ends the service: logged once, looked at again
                if faulted != type(e).__name__:
                    faulted = type(e).__name__
                    log("plugin_check", faulted)
            try:
                await asyncio.wait_for(self.plugin_kick.wait(), PLUGIN_EVERY)
            except asyncio.TimeoutError:
                pass

    def watch_network(self):
        """The kernel tells us about addresses and routes; no polling and no helper process."""
        nl = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE)
        nl.bind((0, 0x10 | 0x40))                       # IPv4 addresses and routes; IPv6 ones churn all day
        nl.setblocking(False)
        pending = []

        def changed():
            pending.clear()
            self.link.network_changed()

        def read():
            try:
                while nl.recv(65536):
                    pass
            except OSError:
                pass
            if not pending:
                pending.append(asyncio.get_running_loop().call_later(1.0, changed))

        asyncio.get_running_loop().add_reader(nl.fileno(), read)
        return nl


def errno_name(e):
    import errno
    return errno.errorcode.get(getattr(e, "errno", None) or 0, type(e).__name__)


def take_lock():
    """The one service's lock. It is taken before the service is built or anything is logged: None when another
    service has it. The file stays open, so the lock stays, until the process ends."""
    os.umask(0o077)
    common.private_dir(RUN)
    common.private_dir(common.STATE)
    only = os.open(RUN / "lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(only)
        return None
    return only


def main():
    global LOCK
    LOCK = take_lock()
    if LOCK is None:
        print("Pocketside is already running.", file=sys.stderr)
        return 1
    return asyncio.run(Service().run())


if __name__ == "__main__":
    sys.exit(main())
