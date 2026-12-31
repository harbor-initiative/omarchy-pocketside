# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's window. scrcpy shows the phone's screen in a window of this computer, and its picture, sound and
touches travel over the link. The bridge starts and stops the screen server on request. scrcpy asks "adb"
(adb-standin, which talks to the socket below) for the server; this part pairs scrcpy's local connections with
the phone's data streams. The window is placed from the phone's own shape: when it opens on the focused monitor,
and after that it stays where it was put, and is placed again only when the setup of the monitor
it is on changes."""
import asyncio
import contextlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import ssl
import time

import common
import parts
import owner
import placing
import settings
import touch
from common import log
from scrcpy_args import SERIAL, SOUND_ERRORS, TESTED, scrcpy_flags

ADB_SOCK = common.RUN / "adb.sock"       # scrcpy's stand-in for adb talks here
ADB = str(common.APP / "adb-standin")
SDL_ID = "pocketside"                    # the window's class, which the desktop's window rules match
APP_SDL_ID = "pocketside-app"            # an app window's class
LINE = 4096                              # longest line scrcpy's stand-in for adb may send
OPEN_LIMIT = 15                          # s for the first picture; after that the window stays as long as it runs
WATCH = 5                                # s between looks at the monitor while the window is up
KEEP_AWAKE, AWAKE_PORT = 0.05, 9         # the phone's Wi-Fi naps between packets: one byte this often, to the phone's port 9
SOUND_GRACE = 3                          # s after the sound stopped before it is said
TEXT = {
    "scrcpy_missing": "Install scrcpy to see your phone's screen.",
    "screen_failed": "The phone's screen didn't open. Try again.",
    "screen_lost": "Lost the connection to your phone's screen.",
}
NO_SOUND = "Your phone's sound didn't come along. The window works as usual."
CALL_SILENT = "No phone sound during a call. Reopen the window afterwards."
SLOW_OPEN, SLOW = 3, "Still opening your phone…"   # a click with no picture after this many s gets this sentence
SIZE_WAIT = 5                            # s a click waits for the phone's size when its greeting has not given it yet
FIRST_TRY, FIRST_FOR = 0.2, 3            # until Hyprland lists the window, its look is repeated every FIRST_TRY s, FIRST_FOR s


def error(code):
    return {"code": code, "text": TEXT[code]}


def app_flags(quality, home, title, width, height):
    """The arguments of scrcpy for an app window: its own display, no sound, the phone's shape and the quality."""
    longest, fps, rate = settings.picture(quality, home)
    wide = 2 * round(672 * width / height)
    return ["-s", SERIAL, "--force-adb-forward", f"--window-title={title}", "--no-audio",
            f"--new-display={wide}x1344/270", "--no-vd-system-decorations", "--display-ime-policy=local",
            f"--video-bit-rate={rate}", f"--max-fps={fps}", "--no-cleanup", "--no-clipboard-autosync",
            "--no-mouse-hover", "--mouse-bind=b---:----", "--shortcut-mod=lalt", "--keyboard=sdk"]


def stop_group(proc):
    """Asks scrcpy to stop, with everything it started (its adb child holds the pipe the picture is read from);
    the group is killed after 2 s if it has not gone."""
    with contextlib.suppress(OSError):
        os.killpg(proc.pid, signal.SIGTERM)
    asyncio.get_running_loop().call_later(2, common.end_group, proc)


async def pump(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (OSError, ssl.SSLError):
        pass
    finally:
        writer.close()


class Part(parts.Part):
    COMMANDS = ("screen", "sound")

    def __init__(self, svc):
        super().__init__(svc)
        self.want = False                # a window is wanted: by the user, or again after a break of one that was open
        self.app = None                  # an app window's wish dict, or None for the phone's own window
        self.had_window = False          # this wish has had a window before: its return says it is back
        self.back = False                # the opening now under way brings back this wish
        self.phase = "closed"            # closed, opening, open, locked (the lock option holds the picture back)
        self.error = None                # {"code", "text"} of the last failure, until the next opening
        self.why = "click"               # what the user did; the lock option's gate is asked with it
        self.again = False               # the next opening follows a break of an open window: the title says so
        self.ending = None               # why the running window is being ended
        self.proc = None
        self.session = None              # the streams of the running window
        self.adb = None
        self.kick = asyncio.Event()
        self.placed_on = None            # the name of the monitor the window was on at the last look
        self.setup = None                # placing.setup_key of that monitor at the last look
        self.logged = set()              # what is logged once per window: a fault in placing, a monitor too small
        self.hypr_refused = set()        # the Hyprland calls this window has had refused, logged once each
        self.lock = None                 # this computer's lock as the bar last said it (True, False or None)
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.setblocking(False)
        self.other = False               # scrcpy is not the tested version
        self.touch_fault = None
        self.touch_told = False
        self.silent_next = False         # the window's sound failed: the next opening goes without
        self.told_silent = False
        self.call_silent = False         # the window's sound is off for a call on the phone
        self.sound_file = common.STATE / "screen.json"
        self.sound = self.read_sound()

    # ---------- the parts' hooks

    def start(self):
        self.svc.spawn(self.listen_adb())
        self.svc.spawn(self.run())
        self.svc.spawn(self.check_version())

    async def stop(self):
        self.want, self.app = False, None
        self.end_window("stopping")
        if self.adb:
            self.adb.close()
        ADB_SOCK.unlink(missing_ok=True)

    def names(self):
        return ["screen", "sound"]

    def state(self):
        phone = self.svc.link.phone
        w, h = phone.get("width"), phone.get("height")
        shown = "closed" if self.app is not None else self.phase
        return {"screen": {"state": shown, "error": self.error,
                           "ratio": round(h / w, 2) if w and h else None,
                           "corner": round((phone.get("corner") or 0) / w, 3) if w else None},
                "sound": self.sound}

    def need(self):
        if not self.other:
            return None
        return {"code": "scrcpy_other",
                "text": "This scrcpy version is untested with Pocketside. The window may not work.",
                "action": None, "label": None}

    def busy(self):
        return "open" if self.want else False

    def hold(self):
        """Only the phone's own window refuses a switch/restart; an app window closes with its option's stop()."""
        if self.session and self.app is None and self.session.get("app") is None:
            return "The phone's window is open: close it first."
        return None

    def command(self, cmd, said):
        if cmd[0] == "sound" and len(cmd) == 2 and cmd[1] in ("on", "off"):
            return self.set_sound(cmd[1] == "on")
        if cmd[0] == "screen" and len(cmd) == 2 and cmd[1] in ("open", "close", "toggle"):
            want = {"open": True, "close": False}.get(cmd[1], not self.want or self.app is not None)
            if want and self.svc.locked() is True:      # unknown does not refuse: no sentence would be right then
                return False, "Unlock this computer first."
            if want and self.app is not None:
                self.to_phone()
            else:
                self.set_want(want, "click")
            return True, ""
        return False, "That command wasn't understood."

    def option_changed(self, name):
        if name == "size" and self.session:
            self.svc.spawn(placing.look(self, SDL_ID))

    def network_changed(self):
        self.end_window("again")

    def woke(self):
        self.end_window("again")

    def dropped(self):
        self.lost()

    def disconnected(self, side):
        if side == "bridge":
            self.lost()

    def locked_changed(self):
        self.lock = self.svc.locked()
        if self.session:
            self.svc.spawn(self.regate())
        else:
            self.kick.set()

    # ---------- what the user asks for

    def read_sound(self):
        try:
            return json.loads(self.sound_file.read_text()).get("sound") is not False
        except (OSError, ValueError, AttributeError):
            return True

    def set_sound(self, on):
        """Off at once: the phone gets its sound back. On from the next opening."""
        self.sound = on
        s = self.session
        if not on and s and s["phone_sound"]:
            s["phone_sound"].transport.abort()
        try:
            common.private_dir(common.STATE)
            common.write_file(self.sound_file, json.dumps({"sound": on}) + "\n")
        except OSError:
            return False, "That couldn't be saved. It holds until Pocketside restarts."
        self.svc.publish()
        return True, ""

    def set_want(self, want, why):
        if want == self.want:
            return
        self.want, self.why = want, why
        if want:
            self.error, self.phase = None, "opening"
            self.app, self.had_window, self.again = None, False, False
        else:
            self.again, self.phase = False, "closed"
            self.app, self.had_window, self.again = None, False, False
            self.end_window("asked")
        self.svc.publish()
        self.kick.set()

    def show_app(self, wish):
        """An app window for `wish`: opens one, or hands a running one the newer wish."""
        if self.app is not None and self.want:
            self.app = wish
            self.svc.publish()
            self.kick.set()
            return
        if self.want and self.app is None:
            return
        self.app, self.why, self.error = wish, "alert", None
        self.had_window, self.again, self.phase, self.want = False, False, "opening", True
        self.svc.publish()
        self.kick.set()

    def to_phone(self):
        """An app window gives way to the phone's own window: stay-awake first, then unwanted."""
        self.svc.parts.each("stay_awake")
        self.svc.parts.each("unwanted")
        self.app, self.error, self.why = None, None, "click"
        self.had_window, self.again, self.phase = False, False, "opening"
        if self.session or self.proc:
            self.end_window("asked")
        self.svc.publish()
        self.kick.set()

    async def leave_app(self):
        """An app window that is up or wanted goes, and the call returns when it has gone (at most 5 s)."""
        if self.app is None:
            return
        self.svc.parts.each("stay_awake")
        if self.want:
            self.set_want(False, "click")
        else:
            self.app = None
        end = time.monotonic() + 5
        while (self.app is not None or self.session is not None or self.proc is not None) and time.monotonic() < end:
            await asyncio.sleep(0.02)

    def app_rid(self):
        """The request id of the running app-start, or None when there is none or it is ending."""
        s = self.session
        if not s or s.get("app") is None or self.ending is not None or not self.want or s["over"].is_set():
            return None
        return s["rid"]

    def reask(self):
        """Ask every gate again: a running window is ended with reason gate first."""
        if not self.want:
            return
        if self.session or self.proc:
            self.end_window("gate")
        else:
            self.kick.set()

    def end_window(self, why):
        """Ends the running window: scrcpy is terminated, and the server on the phone ends with its streams."""
        if self.ending is None:
            self.ending = why
        if self.session:
            self.session["over"].set()
        if self.proc:
            stop_group(self.proc)

    def lost(self):
        if not self.want:
            return
        self.want, self.phase, self.again = False, "closed", False
        self.app, self.had_window = None, False
        self.error = error("screen_lost")
        self.end_window("lost")
        self.svc.tell(self.error["text"])
        self.svc.publish()

    async def regate(self):
        if self.session and not await self.svc.parts.gate(self.why):
            self.end_window("gate")

    def window_fault(self, e):
        self.end_window("fault")
        self.error, self.want, self.phase = error("screen_failed"), False, "closed"
        self.app, self.had_window = None, False
        log("part_fault", "screen", "window", type(e).__name__)
        if self.why == "click":
            self.svc.tell(self.error["text"])
        self.svc.publish()

    def fail(self, code, cause):
        self.error, self.want, self.phase = error(code), False, "closed"
        self.app, self.had_window = None, False
        log("window_ended", cause)
        if self.why == "click":
            self.svc.tell(self.error["text"])
        self.svc.publish()

    # ---------- the window's life

    async def run(self):
        while True:
            await self.kick.wait()
            self.kick.clear()
            while self.want:
                if not await self.svc.parts.gate(self.why):
                    if self.phase != "locked":
                        self.phase = "locked"
                        self.svc.publish()
                    await self.kick.wait()
                    self.kick.clear()
                    continue
                self.back = self.again or self.had_window or self.svc.parts.covering()
                try:
                    await self.once()
                except Exception as e:                 # a fault ends this window only; the next click opens again
                    self.window_fault(e)

    def lock_stops(self):
        """This computer is known to be locked: no window, no error, nothing said, one log line."""
        if self.svc.locked() is not True:
            return False
        self.want, self.again, self.phase = False, False, "closed"
        self.app, self.had_window = None, False
        log("window_ended", "locked")
        self.svc.publish()
        return True

    async def once(self):
        svc, t0, app = self.svc, time.monotonic(), self.app
        if self.lock_stops():
            return
        back, self.back = self.back, False
        again, self.again, self.ending = self.again, False, None
        self.placed_on, self.setup, self.hypr_refused = None, None, set()
        self.touch_fault, self.touch_told = None, False
        self.logged = set()
        self.lock = svc.locked()
        self.phase = "opening"
        svc.publish()
        prog = shutil.which("scrcpy")
        phone = svc.link.phone
        if not prog:
            return self.fail("scrcpy_missing", "no_scrcpy")
        if not phone.get("width") or not phone.get("height"):
            if not await self.size_wait():
                if self.want:
                    return self.fail("screen_failed", "no_size")
                log("window_ended", "asked")     # closed while the phone's size was awaited: nothing is said
                return
        if self.lock_stops():
            return
        self.had_window = True
        home = svc.link.at_home()
        sound = self.sound and bool(phone.get("sound")) and not self.silent_next and app is None
        self.silent_next = False
        # a call on the phone: its sound is not sent here while it lasts, and the window says so once it shows
        self.call_silent = bool(sound) and self.in_call()
        sound = sound and not self.call_silent
        base = (phone.get("name") or "Pocketside") if svc.locked() is False else "Pocketside"
        title = f"{base} app" if app is not None else base
        if back:
            title += " is back"
        kinds = ("video", "sound", "control") if sound else ("video", "control")
        s = self.session = {"rid": secrets.token_hex(16), "kinds": kinds, "count": 0, "writers": [], "forward": None,
                            "tickets": [svc.link.ticket("bridge") for _ in kinds], "over": asyncio.Event(),
                            "phone_sound": None, "sound_failed": False, "shown": False, "watch": None,
                            "awake": None, "app": app}
        if app is None:
            svc.spawn(svc.link.request("wake"))
            if self.why == "click" and not back:
                svc.spawn(self.slow_open(s))
        env = dict(os.environ, ADB=ADB, LINK_SOCK=str(ADB_SOCK),
                   SDL_APP_ID=SDL_ID if app is None else APP_SDL_ID, SDL_VIDEO_DRIVER="wayland")
        if app is None:
            args = scrcpy_flags(svc.setting("quality"), home, sound, title)
        else:
            args = app_flags(svc.setting("quality"), home, title, phone["width"], phone["height"])
        code = -1
        try:
            self.proc = await asyncio.create_subprocess_exec(
                "stdbuf", "-oL", prog, *args, env=env,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                start_new_session=True)
            if not self.want or self.ending:
                stop_group(self.proc)
            reading = svc.spawn(self.read(self.proc, s, t0))
            done, _ = await asyncio.wait({reading}, timeout=OPEN_LIMIT)
            if not done and not s["shown"]:
                log("window_ended", "no_picture")
                stop_group(self.proc)
            await reading
            try:
                code = await asyncio.wait_for(self.proc.wait(), 3)
            except asyncio.TimeoutError:
                common.end_group(self.proc)
                code = await self.proc.wait()
        except OSError:
            log("window_ended", "not_started")
        finally:
            if self.proc:
                common.end_group(self.proc)
            self.close_session(s)
        await self.outcome(s, sound, code)

    async def size_wait(self):
        """A click before the phone's greeting has given its size waits for it, SIZE_WAIT s at most. A close ends it."""
        end = time.monotonic() + SIZE_WAIT
        while self.want:
            phone = self.svc.link.phone
            if phone.get("width") and phone.get("height"):
                return True
            if time.monotonic() >= end:
                return False
            await asyncio.sleep(0.1)
        return False

    async def outcome(self, s, sound, code):
        """What the window's end means: retry without sound, reopen once after a break, or stop."""
        svc, ending, shown, app = self.svc, self.ending, s["shown"], s.get("app")
        self.proc = None
        if ending is None and app is not None and code == 0:
            newer = svc.parts.app_newer(app)
            if newer:
                self.app, self.why, self.had_window, self.ending = newer, "alert", True, None
                self.phase = "opening"
                svc.publish()
                await svc.link.request("screen-stop")
                return
        if ending is None and sound and s["sound_failed"] and code != 0:
            log("sound_ended", "failed")
            self.silent_next, self.phase = True, "opening"
            svc.publish()
            await svc.link.request("screen-stop")
            return
        if ending is None and not shown:
            if app is None:
                svc.spawn(svc.link.request("sleep"))
            self.fail("screen_failed", "not_shown")
        elif ending is None and code != 0:
            self.error, self.want = error("screen_lost"), False
            self.app, self.had_window = None, False
            log("window_ended", "died")
            if self.why == "click":
                svc.tell(self.error["text"])
        elif ending is None:                       # the user closed the window by hand
            self.want, self.app, self.had_window = False, None, False
            log("window_ended", "closed")
        elif ending == "again":
            self.again = self.want = shown
            log("window_ended", "again" if shown else "not_shown")
        else:                                      # asked, lost, gate, stopping
            if not self.want:
                self.app, self.had_window = None, False
            log("window_ended", ending)
        self.phase = "opening" if self.want else "closed"
        svc.publish()
        await svc.link.request("screen-stop")

    async def read(self, proc, s, t0):
        while True:
            try:
                line = await proc.stdout.readline()
            except ValueError:                      # a line over the reader's limit: the reader goes on after it
                continue
            if not line:
                return
            if line.startswith(b"INFO: Texture") and not s["shown"]:
                s["shown"] = True
                if self.want and not self.ending:
                    self.phase = "open"
                    self.error = None
                    log("window_open", int(time.monotonic() - t0))
                    s["watch"] = self.svc.spawn(self.watch())
                    s["awake"] = self.svc.spawn(self.keep_awake(s))
                    self.svc.parts.each("pictured")
                    if self.call_silent:
                        self.svc.tell(CALL_SILENT)
                    self.svc.publish()
            elif line.startswith(SOUND_ERRORS):
                s["sound_failed"] = True

    async def watch(self):
        """The monitors and the window are looked at while the window is up (see placing.look). Until Hyprland lists
        the window, the look is repeated every FIRST_TRY s, for FIRST_FOR s from the first one, then every WATCH s."""
        started = time.monotonic()
        while True:
            await placing.look(self, SDL_ID)
            if self.placed_on is None and time.monotonic() - started < FIRST_FOR:
                await asyncio.sleep(FIRST_TRY)
            else:
                await asyncio.sleep(WATCH)

    async def hyprl(self, verb, call):
        """One Lua call to Hyprland. Anything but "ok" is logged, once for each window."""
        if (await self.svc.hypr("dispatch", call) or "").strip() == "ok" or verb in self.hypr_refused:
            return
        self.hypr_refused.add(verb)
        log("window_refused", verb)

    async def keep_awake(self, s):
        """One byte to the phone's address every 0.05 s while the picture shows and this computer is not locked: the
        phone's Wi-Fi does not nap. The address is looked up once, when the window's picture comes."""
        conn = self.svc.link.bridge
        peer = conn.writer.get_extra_info("peername") if conn else None
        while self.session is s and not s["over"].is_set():
            if peer and self.phase == "open" and self.lock is not True:
                with contextlib.suppress(OSError, ValueError):
                    self.udp.sendto(b"\0", (peer[0], AWAKE_PORT))
            await asyncio.sleep(KEEP_AWAKE)

    def close_session(self, s):
        s["over"].set()
        if s["watch"]:
            s["watch"].cancel()
        if s["awake"]:
            s["awake"].cancel()
        self.svc.parts.each("unwanted")
        if s["forward"]:
            s["forward"].close()
        for w in s["writers"]:
            w.close()
            self.svc.link.data.discard(w)
        for _, fut in s["tickets"]:
            if fut.done() and not fut.cancelled():
                fut.result()[1].close()
            else:
                fut.cancel()
        self.svc.link.ended.pop(s["rid"], None)
        self.session = None

    async def listen_adb(self):
        common.private_dir(common.RUN)
        ADB_SOCK.unlink(missing_ok=True)
        self.adb = await asyncio.start_unix_server(self.standin, path=str(ADB_SOCK), limit=LINE)
        os.chmod(ADB_SOCK, 0o600)

    async def check_version(self):
        m = re.match(r"scrcpy (\S+)", await common.capture("scrcpy", "--version", t=5))
        self.other = bool(m) and m.group(1) != TESTED
        if self.other:
            log("scrcpy_other")
        self.svc.publish()

    # ---------- what scrcpy asks of "adb"

    async def standin(self, reader, writer):
        def reply(code=0, text=""):
            if text:
                writer.write(json.dumps({"out": text}).encode() + b"\n")
            writer.write(json.dumps({"code": code}).encode() + b"\n")
        try:
            a = json.loads(await asyncio.wait_for(reader.readline(), 2))
            if not (isinstance(a, list) and all(isinstance(x, str) for x in a)):
                reply(1)
                return
            if a[:1] == ["-s"]:
                a = a[2:]
            s = self.session
            if not s:
                reply(1)
                return
            match a:
                case ["start-server"]:
                    reply()
                case ["devices", "-l"]:
                    reply(0, f"List of devices attached\n{SERIAL} device product:{SERIAL} model:Pocketside "
                             f"device:{SERIAL} transport_id:1\n")
                case ["push", src, "/data/local/tmp/scrcpy-server.jar"] if src.endswith("scrcpy-server"):
                    reply()                        # setup put the server on the phone; nothing is copied here
                case ["forward", "--remove", _]:
                    if s["forward"]:
                        s["forward"].close()
                    reply()
                case ["forward", tcp, remote]:
                    m = re.fullmatch(r"tcp:(\d{4,5})", tcp)
                    if not m or not re.fullmatch(r"localabstract:scrcpy_[0-9a-f]{8}", remote) or s["forward"]:
                        reply(1)
                    else:
                        try:
                            server = await asyncio.start_server(
                                lambda r, w: self.svc.spawn(self.forwarded(s, r, w)), "127.0.0.1", int(m.group(1)))
                        except OSError:
                            reply(1)               # scrcpy tries the next port
                        else:
                            if self.session is s:
                                s["forward"] = server
                            else:                  # the window closed while the port was opening: none is left open
                                server.close()
                            reply(0 if self.session is s else 1)
                case ["shell", _, "app_process", "/", "com.genymobile.scrcpy.Server", *args]:
                    reply(await self.serve(s, args))
                case ["push", src, dest] if dest.startswith("/sdcard/"):
                    # a file dropped on the window goes the way every file goes; a pop-up says when it did not
                    ok, text = self.svc.parts.command(["send", src], None)
                    if not ok: self.svc.tell(text)
                    reply(0 if ok else 1)
                case ["install", *_, src] if src.startswith("/"):          # an .apk goes the way a file is sent
                    ok, text = self.svc.parts.command(["send", src], None)
                    if not ok: self.svc.tell(text)
                    reply(0 if ok else 1)
                case _:
                    reply(1, "Not built yet.\n")
        except (ValueError, TypeError, OSError, RecursionError, asyncio.TimeoutError):
            reply(1)
        finally:
            try:
                await writer.drain()
            except OSError:
                pass
            writer.close()

    async def serve(self, s, args):
        """Asks the phone to run the screen server. Returns when it has ended, or when the window is ending."""
        svc = self.svc
        ended = svc.link.ended[s["rid"]] = asyncio.get_running_loop().create_future()
        verb = "app-start" if s.get("app") is not None else "screen-start"
        if s.get("app") is not None:
            may = await svc.parts.may_app()
            if self.session is not s or self.ending is not None or not self.want:
                return 1
            if not may:
                self.set_want(False, "click")
                return 1
        m = await svc.link.request(verb, rid=s["rid"], args=args, tickets=[t for t, _ in s["tickets"]])
        if not m or not m.get("ok"):
            log("phone_refused", verb, (m or {}).get("error", "no_answer"))
            if s.get("app") is not None and self.session is s and self.ending is None:
                svc.parts.app_refused((m or {}).get("error"))
            return 1
        over = asyncio.ensure_future(s["over"].wait())
        await asyncio.wait({ended, over}, return_when=asyncio.FIRST_COMPLETED)
        over.cancel()
        return 0

    async def forwarded(self, s, reader, writer):
        """scrcpy's local connections become the data streams, in order. Nobody else on this computer may."""
        if s["count"] >= len(s["tickets"]) or not self.ours(writer):
            log("refused", "screen_port")
            writer.close()
            return
        ticket, kind = s["tickets"][s["count"]][1], s["kinds"][s["count"]]
        s["count"] += 1
        s["writers"].append(writer)
        try:
            phone_reader, phone_writer = await asyncio.wait_for(asyncio.shield(ticket), 8)
        except asyncio.TimeoutError:
            if kind != "sound":
                log("window_ended", "no_stream")
                writer.close()
            return
        except asyncio.CancelledError:
            if kind != "sound":
                writer.close()
            return
        s["writers"].append(phone_writer)
        self.svc.link.data.add(phone_writer)
        try:
            if kind == "video":
                await asyncio.gather(pump(phone_reader, writer), pump(reader, phone_writer))
            elif kind == "sound":
                await self.hear(s, phone_reader, writer, phone_writer)
            elif s.get("app") is None:
                await asyncio.gather(pump(phone_reader, writer), self.control(reader, phone_writer))
            else:
                guard = self.svc.parts.app_guard(phone_writer)
                if guard is None:
                    writer.close()
                    phone_writer.close()
                    return
                await self.app_control(phone_reader, reader, writer, phone_writer, guard)
        finally:
            self.svc.link.data.discard(phone_writer)

    async def app_control(self, phone_reader, reader, writer, phone_writer, guard):
        """An app window's control stream through its guard: a fault closes it, never the raw pump."""
        if self.touch_fault is not None:
            writer.close()
            phone_writer.close()
            return
        tap = touch.Tap(reader, guard)
        in_task = asyncio.ensure_future(touch.pump_control(tap, tap, self.svc.setting("on")["keys"]))
        out_task = asyncio.ensure_future(pump(phone_reader, writer))
        try:
            done, pending = await asyncio.wait({in_task, out_task}, return_when=asyncio.FIRST_COMPLETED)
            if in_task in done and not in_task.cancelled() and in_task.exception() is not None:
                self.touch_fault = type(in_task.exception()).__name__
                if not self.touch_told:
                    self.touch_told = True
                    log("touch_fault", self.touch_fault)
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        finally:
            with contextlib.suppress(Exception):
                guard.close()
            with contextlib.suppress(Exception):
                phone_writer.close()
            with contextlib.suppress(Exception):
                writer.close()

    async def hear(self, s, reader, writer, phone):
        """The phone's sound to scrcpy. The local side is never closed here: scrcpy would end its whole window."""
        s["phone_sound"] = phone
        if not self.sound:                      # an abort does not empty what the reader already holds: return first
            phone.transport.abort()
            return
        try:
            codec = await reader.readexactly(4)
            if codec != b"opus":                    # the phone could not capture
                writer.write(bytes(4))              # scrcpy's "no sound": it goes on with the picture
            else:
                self.told_silent = False
                writer.write(codec)
                while self.sound:
                    if self.in_call():                          # a call began: the sound stops for this window
                        self.call_silent = True
                        break
                    head = await reader.readexactly(12)         # time and flags, then the length (scrcpy 5.0.1)
                    size = int.from_bytes(head[8:], "big")
                    if size > 65536:
                        break
                    data = await reader.readexactly(size)
                    if not self.sound:                          # switched off while this packet was being read
                        break
                    writer.write(head + data)
                    await writer.drain()
        except (asyncio.IncompleteReadError, OSError):
            pass
        phone.transport.abort()
        if self.sound:
            asyncio.get_running_loop().call_later(SOUND_GRACE, self.no_sound, s)

    async def slow_open(self, s):
        """No picture SLOW_OPEN s after a click: one sentence for it, unless another part shows a card."""
        await asyncio.sleep(SLOW_OPEN)
        card = any(getattr(p, "covering", lambda: False)() for p in self.svc.parts.all.values() if p is not self)
        if self.session is s and not s["shown"] and not card:
            self.svc.tell(SLOW)

    def no_sound(self, s):
        if self.session is s and not self.told_silent:
            self.told_silent = True
            self.svc.tell(CALL_SILENT if self.call_silent else NO_SOUND)

    def in_call(self):
        """Whether the alerts app says a call is ringing or up on the phone."""
        app = self.svc.part("alerting")
        return app is not None and app.in_call()

    async def control(self, reader, writer):
        """What scrcpy sends to the phone: two fingers turned into one, and the window's keys. Unchanged if that fails."""
        if self.touch_fault is None:
            tap = touch.Tap(reader, writer)
            try:
                await touch.pump_control(tap, tap, self.svc.setting("on")["keys"])
                writer.close()
                return
            except Exception as e:
                self.touch_fault = type(e).__name__
                await asyncio.sleep(0)              # let the translator's last read be cancelled
                if tap.unsent:
                    writer.write(tap.unsent)
        if not self.touch_told:
            self.touch_told = True
            log("touch_fault", self.touch_fault)
        await pump(reader, writer)

    def ours(self, writer):
        """Is the other end of this loopback connection held by our scrcpy?"""
        return bool(self.proc) and owner.held_by(self.proc.pid, writer)
