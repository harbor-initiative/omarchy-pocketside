# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Battery notices and "you left your phone" on this computer.

The level comes by the core's power hook, so the two battery notices also work with an older phone part. The
phone's Wi-Fi name is never sent as text: the computer sends a random key and compares the HMAC-SHA256 mark.
The network name is kept in memory only, and appears only in the unlock-only notice, cleaned and at most 64
characters. nmcli is read on a network change and at the end of a 10 or 3 minute wait; without it, "left behind"
stays silent. At rest this is no timer while the battery is in the middle and the network does not change.
"""
import asyncio
import contextlib
import hashlib
import hmac
import json
import secrets
import shutil
import time

import common
from common import log
from page import _unseen
from parts import Part

LOW, LOW_AGAIN = 15, 25
LIMITS = (80, 85, 90, 95)        # where a phone's battery protection stops
JOINED, AWAY, HELD = 600, 180, 1200
NMCLI = shutil.which("nmcli")

TEXT = {
    "low": "Your phone is at {}%.",
    "full": "Your phone is charged.",
    "left": "Your phone is still at {}.",
}


async def run(program, *args, limit=5, most=65536):
    """A short program: what it printed, at most `most` bytes, or None when it failed or took too long."""
    if not program:
        return None
    try:
        p = await asyncio.create_subprocess_exec(program, *args, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except OSError:
        return None
    out = b""
    try:
        async with asyncio.timeout(limit):
            while len(out) <= most and (piece := await p.stdout.read(4096)):
                out += piece
            if len(out) > most:
                return None
            return out.decode("utf-8", "replace") if await p.wait() == 0 else None
    except TimeoutError:
        return None
    finally:
        if p.returncode is None:
            with contextlib.suppress(OSError):
                p.kill()
            with contextlib.suppress(Exception):
                await asyncio.shield(p.wait())


def fields(line):
    """One line of `nmcli -t`: split at the colons that are not escaped."""
    out, chars = [""], iter(line)
    for c in chars:
        if c == ":":
            out.append("")
        else:
            out[-1] += next(chars, "") if c == "\\" else c
    return out


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)        # goes on while asleep, as the phone's lease does


class Timer:
    """One call later, taken back by the next."""

    def __init__(self, svc):
        self.svc, self.handle = svc, None

    def set(self, seconds, coro):
        self.cancel()
        self.handle = asyncio.get_running_loop().call_later(seconds, lambda: self.svc.spawn(coro()))

    def cancel(self):
        if self.handle:
            self.handle.cancel()
            self.handle = None


class Option(Part):
    def __init__(self, svc):
        super().__init__(svc)
        self.file = common.STATE / "battery.json"
        self.told = {"low": False}
        with contextlib.suppress(OSError, ValueError, AttributeError, RecursionError):
            for name, value in json.loads(self.file.read_text()).items():
                if name in self.told:
                    self.told[name] = value is True
        self.level, self.plugged, self.rose, self.charged = None, False, False, False
        self.pending = set()           # notices that wait: "low", "full", "left"
        self.flushing = False
        self.full_timer = Timer(svc)
        self.held = None
        self.mark_key = secrets.token_hex(32)
        self.wifi = None               # (name, device) of the Wi-Fi this computer is on; None: none, cable
        self.home = None               # the Wi-Fi where the phone was with us
        self.gone = False              # told for this trip
        self.ask_home = self.ask_left = False       # due, and the phone did not answer
        self.join_timer, self.left_timer = Timer(svc), Timer(svc)
        self.looking = self.look_again = False
        self.locked = None             # as last heard: acted on when it changes

    def start(self):
        self.look()

    def _here(self):
        app = self.svc.part("alerting")
        return bool(self.svc.link.connected() or (app and app.connected()))

    # ---------- what the service asks

    def names(self):
        return ["battery"] if self._here() else []

    def phone(self):
        return {"charged": self.charged and self._here()}

    def connected(self, side):
        if side == "bridge" and "wifi-mark" in self.svc.link.can["bridge"]:
            if self.ask_home:
                self.svc.spawn(self.confirm_home())
            if self.ask_left:
                self.svc.spawn(self.check_left())
        self.flush()

    def disconnected(self, side):
        if not self._here():
            self.full_timer.cancel()   # a level nobody reports any more says nothing
            self.held = None

    def locked_changed(self):
        locked = self.svc.locked()
        if locked == self.locked:       # the bar says it again and again
            return
        self.locked = locked
        if locked is False:
            self.arm_left()
            self.flush()
        else:
            self.left_timer.cancel()

    def dnd_changed(self, on):
        self.flush()

    def network_changed(self):
        self.look()
        self.flush()

    def woke(self):
        self.arm_left()              # three minutes awake, from now

    async def stop(self):
        for timer in (self.full_timer, self.join_timer, self.left_timer):
            timer.cancel()

    # ---------- battery

    def save(self):
        try:
            common.private_dir(common.STATE)
            common.write_file(self.file, json.dumps(self.told))
        except OSError:
            pass

    def power(self, level, charging):
        if level is None:
            return
        rose = self.plugged and self.level is not None and level > self.level
        self.level, self.plugged = level, charging is True
        if not self.plugged:
            self.rose = self.charged = False
            self.pending.discard("full")
            self.full_timer.cancel()
            self.held = None
        else:
            self.rose = self.rose or rose           # it was charging while we watched
            if level >= 100:
                if self.rose and not self.charged:
                    self.now_charged()
            elif level in LIMITS and self.rose and not self.charged:
                # The phone does not say that it has stopped at its limit: a level that stands there does
                if self.held != level:
                    self.held = level
                    self.full_timer.set(HELD, self.still_at_limit)
            else:
                self.held = None
                self.full_timer.cancel()
        was = self.told["low"]
        if level <= LOW and not self.plugged and not was:
            self.told["low"] = True
            self.pending.add("low")
        elif level > LOW_AGAIN:
            self.told["low"] = False
            self.pending.discard("low")
        if was != self.told["low"]:
            self.save()
        self.flush()

    async def still_at_limit(self):
        if self.plugged and self.level == self.held and not self.charged:
            self.now_charged()
            self.svc.publish()
            self.flush()

    def now_charged(self):
        self.charged = True
        self.pending.add("full")

    # ---------- notices: they wait out lock, quiet and pause

    def may_tell(self):
        part = self.svc.part("alerting")
        return bool(part and part.may_tell())

    def card(self, kind, body):
        """Show one notice, only on an unlocked computer, through the alerts part's pop-up queue."""
        if self.svc.locked() is not False:
            return False
        alerts = self.svc.part("alerts")
        if alerts is None:
            return False
        alerts.popup(f"battery:{kind}", body, [])
        return True

    def flush(self):
        """Show what waits, if it may be shown and is still true."""
        if not self.pending or self.flushing or not self.may_tell():
            return
        if not self._here():
            return                  # whether it is still true cannot be told
        self.flushing = True
        self.svc.spawn(self.show_pending())

    async def show_pending(self):
        try:
            if "low" in self.pending:
                if not self.may_tell() or not self._here():
                    return
                if self.level <= LOW_AGAIN and not self.plugged:
                    if not self.card("low", TEXT["low"].format(self.level)):
                        return
                    self.pending.discard("low")
                    log("option_note", "battery", "told", "low")
                else:
                    self.pending.discard("low")
            if "full" in self.pending:
                if not self.may_tell() or not self._here():
                    return
                if self.charged:
                    if not self.card("full", TEXT["full"]):
                        return
                    self.pending.discard("full")
                    log("option_note", "battery", "told", "full")
                else:
                    self.pending.discard("full")
            if "left" in self.pending:
                if not self.may_tell():
                    return
                self.pending.discard("left")
                await self.check_left()             # asked again: the phone may be with us by now
        finally:
            self.flushing = False

    # ---------- left behind

    async def wifi_now(self):
        """(name, device) of the Wi-Fi we are on; None on a cable or no Wi-Fi; False when NetworkManager did not say."""
        out = await run(NMCLI, "-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active")
        if out is None:
            return False
        rows = [f for f in map(fields, out.splitlines()) if len(f) == 3]
        if any(t == "802-3-ethernet" for _, t, _ in rows):
            return None
        device = next((d for n, t, d in rows if t == "802-11-wireless"), None)
        if not device:
            return None
        out = await run(NMCLI, "-t", "-f", "IN-USE,SSID", "dev", "wifi", "list", "ifname", device, "--rescan", "no")
        if out is None:
            return False
        name = next((f[1] for f in map(fields, out.splitlines()) if len(f) == 2 and f[0] == "*"), None)
        return (name, device) if name else None

    def look(self):
        """Which Wi-Fi now? Asked when the network changed, never on a timer."""
        if self.looking:
            self.look_again = True
            return
        self.looking = True
        self.svc.spawn(self.looked())

    async def looked(self):
        try:
            while True:
                self.look_again = False
                wifi = await self.wifi_now()
                if wifi is not False:
                    self.moved_to(wifi)
                if not self.look_again:
                    break
        finally:
            self.looking = False

    def moved_to(self, wifi):
        was, self.wifi = self.wifi, wifi
        if (wifi and wifi[0]) == (was and was[0]):
            return
        self.join_timer.cancel()
        self.left_timer.cancel()
        self.ask_home = self.ask_left = False
        self.pending.discard("left")
        if not wifi:
            return
        if wifi[0] == self.home:
            self.gone = False               # back: the next time is another trip
        self.join_timer.set(JOINED, self.confirm_home)
        self.arm_left()

    def away(self):
        """On another Wi-Fi than the one where the phone was with us, and not yet told."""
        return bool(self.home and self.wifi and self.wifi[0] != self.home and not self.gone)

    def arm_left(self):
        self.left_timer.cancel()
        if self.away() and self.svc.locked() is False:
            self.left_timer.set(AWAY, self.check_left)

    async def mark(self):
        """The phone's Wi-Fi as a hash made with our key; (False, None) when it gave no new answer."""
        if "wifi-mark" not in self.svc.link.can["bridge"]:
            return False, None
        m = await self.svc.link.request("wifi-mark", key=self.mark_key)
        if not m or m.get("ok") is not True:
            return False, None
        return True, m.get("mark")

    def is_mark(self, mark, name):
        ours = hmac.new(bytes.fromhex(self.mark_key), name.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:32]
        return mark == ours

    async def confirm_home(self):
        """Ten minutes on this Wi-Fi: is the phone on it too?"""
        self.ask_home = False
        wifi = await self.wifi_now()            # a sleep may have carried us elsewhere unnoticed
        if not wifi or not self.wifi or wifi[0] != self.wifi[0]:
            if wifi is not False:
                self.moved_to(wifi)
            return
        answered, mark = await self.mark()
        if not answered:
            # asked when the phone is back, unless we moved meanwhile: the next network has its own ten minutes
            self.ask_home = bool(self.wifi) and self.wifi[0] == wifi[0]
        elif self.is_mark(mark, wifi[0]):
            self.home, self.gone = wifi[0], False
            self.arm_left()                     # if we moved while the phone answered, the three minutes start here
        elif self.home == wifi[0]:
            self.home = None                    # the phone went on without us

    async def check_left(self):
        """Three minutes on another Wi-Fi: every condition, asked anew, or nothing is said."""
        self.ask_left = False
        if self.svc.locked() is not False:
            return                              # unlocking starts the three minutes again
        wifi = await self.wifi_now()
        if not wifi or not self.wifi or wifi[0] != self.wifi[0] or not self.away():
            if wifi is not False:
                self.moved_to(wifi)
            return
        home = self.home
        seen = await run(NMCLI, "-t", "-f", "SSID", "dev", "wifi", "list", "ifname", wifi[1], "--rescan", "yes",
                         limit=20, most=1 << 20)
        names = {fields(x)[0] for x in seen.splitlines()} if seen is not None else set()
        if wifi[0] not in names or home in names:       # a scan without our own network proves nothing
            return
        answered, mark = await self.mark()
        if not answered:
            self.ask_left = True                # never from a lost link: asked when the phone answers again
            return
        if not self.is_mark(mark, home) or self.wifi != wifi or self.home != home or self.gone:
            return
        if not self._here():
            self.ask_left = True                # the phone went while we asked: ask again when it is back
            return
        if not self.may_tell():
            self.pending.add("left")
            return
        name = "".join(c for c in home if c == " " or not _unseen(c))[:64]      # a stranger may have chosen it
        if self.card("left", TEXT["left"].format(name)):
            self.gone = True
            log("option_note", "battery", "told", "left")
        else:
            self.pending.add("left")
