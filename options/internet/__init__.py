# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's hotspot on this computer when there is no network.

The option runs a child program for one switch (connect or home), watches the network while it is on, and keeps the
month's hotspot byte count in STATE/internet.json (600). It uses only its own NetworkManager profiles; the helper on
the phone is armed by setup's own adb server through the short `pocketside internet-arm` child. No network name,
address or key is ever in the state, a log line or a notification."""
import asyncio
import contextlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import common
from common import log
from parts import Part

PROGRAMS = ("nmcli", "bluetoothctl", "iw", "curl", "ip", "tailscale")
ROOT = Path("/")
ROOT_FILES = (
    "/etc/NetworkManager/system-connections/pocketside-pan.nmconnection",
    "/etc/NetworkManager/system-connections/pocketside-hotspot.nmconnection",
    "/etc/NetworkManager/system-connections/pocketside-beacon.nmconnection",
    "/etc/NetworkManager/dispatcher.d/90-pocketside-internet",
    "/usr/local/lib/pocketside/internet-fw.sh",
)
CHILD = Path(__file__).resolve().parent / "internet"
ARM_ARGV = [sys.executable, "-I", str(common.APP / "pocketside"), "internet-arm"]
RUN_DIR = common.RUN / "internet"
MEMORY = common.STATE / "internet.json"
SESSION = RUN_DIR / "session.json"
NET_COUNTERS = Path("/sys/class/net")
CHECK = "http://connectivitycheck.gstatic.com/generate_204"
CHECK2 = "https://1.1.1.1/cdn-cgi/trace"

OFFLINE_FOR = 20                 # s with no network before the automatic switch
DEAD_FOR = 40                    # s of Wi-Fi connected with no internet
RADIO_ASK = 3                    # s after Wi-Fi was switched off before asking once
BACKOFF = (60, 180, 600, 1800)   # waits after failed automatic attempts
RETURN_AFTER = (120, 300, 900, 1800)
BUSY_RATE = 40_000               # bytes per second that look like a call or a download
ARM_EVERY = 600                  # s between helper arms while on a working Wi-Fi
TICK_IDLE = 60                   # s between looks at rest
TICK_WORK = 4                    # s while a switch runs
TICK_DEAD = 10                   # s while Wi-Fi is connected without internet
TICK_HOTSPOT = 20                # s while on the phone's hotspot
ARM_LIMIT = 40                   # s one arming child may take
CHILD_LIMIT = 180                # s one connect or home child may take
KEY = re.compile(r"[0-9a-f]{64}")
BT = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
MAX_BYTES = 10**15

TEXT = {
    "missing": "Internet isn't set up on this computer: its network files are missing.",
    "tailscale": common.LINK_TEXT["tailscale_off_here"],
    "phone_away": "Your phone didn't answer. Check that it's on and near, with Bluetooth or Wi-Fi on.",
    "hotspot_failed": "Your phone didn't switch its hotspot on. Switch it on there, then try again.",
    "hotspot_unseen": "Your phone's hotspot didn't appear. Switch it on there, then try again.",
    "hotspot_off": "Your phone's hotspot didn't accept the connection.",
    "no_signal": "Your phone has no signal. Move, or go back to Wi-Fi.",
    "computer_wifi": "This computer's Wi-Fi couldn't reach your phone. Try again.",
    "phone_failed": "Couldn't get online through your phone. Try again.",
    "wifi_failed": "Couldn't get back on Wi-Fi.",
    "internet_busy": "The internet is already being switched. Try again in a moment.",
    "locked": "Unlock this computer first.",
}
# The fixed codes the child prints on its RESULT line, and the older phrases, mapped to the WHY code.
WHY = {
    "phone_away": "phone_away", "hotspot_failed": "hotspot_failed", "hotspot_unseen": "hotspot_unseen",
    "hotspot_off": "hotspot_off", "no_signal": "no_signal", "computer_wifi": "computer_wifi",
    "phone_failed": "phone_failed", "wifi_failed": "wifi_failed",
    "phone did not accept": "phone_away", "helper did not start": "hotspot_failed",
    "hotspot is not visible": "hotspot_unseen", "joined, but no internet": "no_signal",
    "own network": "computer_wifi", "normal Wi-Fi": "wifi_failed",
}


async def notify(title, body="", **more):
    return await common.notify(title, body, **more)


async def nmcli(*args, t=8):
    return (await common.capture("nmcli", *args, t=t)).strip()


async def curl_code(url, limit=3):
    out = await common.capture("curl", "-s", "-m", str(limit), "-o", "/dev/null", "-w", "%{http_code}", url,
                               t=limit + 2)
    return out.strip()


async def online():
    return await curl_code(CHECK, 3) == "204"


async def no_internet():
    for url in (CHECK, CHECK2):
        if await curl_code(url, 4) != "000":
            return False
    return True


def fields(line):
    out, chars = [""], iter(line)
    for c in chars:
        if c == ":":
            out.append("")
        else:
            out[-1] += next(chars, "") if c == "\\" else c
    return out


def result_code(text):
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith("RESULT "):
            continue
        rest = line[7:].strip()
        if rest in ("online", "slow", "home"):
            return rest
        if rest.startswith("failed "):
            token = rest.split(None, 1)[1].strip()
            return WHY.get(token, "phone_failed")
        return WHY.get(rest, "phone_failed")
    return "phone_failed"


def counter(dev):
    if not dev:
        return None
    d = NET_COUNTERS / dev / "statistics"
    try:
        return int((d / "rx_bytes").read_text()) + int((d / "tx_bytes").read_text())
    except (OSError, ValueError):
        return None


def classify(rows):
    """("now", hotspot device) from active connection rows: only our own profile names and generic types."""
    hot = next((d for n, _, d in rows if n == "pocketside-hotspot"), None)
    if hot is not None or any(n == "pocketside-hotspot" for n, _, _ in rows):
        return "phone", hot or ""
    if any(n == "pocketside-pan" for n, _, _ in rows):
        return "bluetooth", ""
    if any(t in ("802-11-wireless", "802-3-ethernet") for _, t, _ in rows):
        return "wifi", ""
    return "none", ""


async def active_rows():
    out = await nmcli("-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active")
    return [f for f in map(fields, out.splitlines()) if len(f) == 3]


async def net_state():
    general = await nmcli("-t", "-f", "STATE,CONNECTIVITY,WIFI", "general")
    devices = await nmcli("-t", "-f", "DEVICE,TYPE,STATE", "dev")
    f = (general.split(":") + ["", "", ""])[:3]
    links = [x.rsplit(":", 2)[-2:] for x in devices.splitlines() if x.count(":") >= 2]
    states = [st for typ, st in links if typ in ("wifi", "ethernet", "bt", "gsm", "wwan")]
    if "connected" in states:
        state = "connected"
    elif any(x.startswith("connecting") for x in states):
        state = "connecting"
    else:
        state = "offline"
    wifi_dev = next((line.split(":", 1)[0] for line in devices.splitlines() if ":wifi:" in line), "")
    return {"state": state, "manager": f[0], "check": f[1], "radio": f[2], "wifi_dev": wifi_dev}


async def visible(rescan="no"):
    out = await nmcli("-t", "-f", "SIGNAL,SSID", "dev", "wifi", "list", "--rescan", rescan, t=15)
    seen = {}
    for line in out.splitlines():
        sig, _, ssid = line.partition(":")
        ssid = ssid.replace("\\:", ":")
        if ssid and sig.isdigit():
            seen[ssid] = max(int(sig), seen.get(ssid, 0))
    return seen


async def known_wifi():
    out = await nmcli("-t", "-f", "UUID,TYPE,AUTOCONNECT", "con", "show")
    found = {}
    for line in out.splitlines():
        u, typ, auto = (fields(line) + ["", ""])[:3]
        if typ == "802-11-wireless" and auto == "yes":
            ssid = await nmcli("-g", "802-11-wireless.ssid", "con", "show", u)
            if ssid:
                found[ssid] = u
    return found


def read_session():
    try:
        d = json.loads(SESSION.read_text())
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    auto = d.get("auto") is True
    nxt = d.get("next") if isinstance(d.get("next"), (int, float)) and not isinstance(d.get("next"), bool) else 0.0
    tries = d.get("tries") if type(d.get("tries")) is int and 0 <= d["tries"] <= 20 else 0
    return {"auto": auto, "next": float(nxt), "tries": tries}


class Meter:
    """Bytes through the hotspot interface this month, saved in STATE/internet.json without losing key or bt."""

    def __init__(self, option):
        self.option = option
        self.month, self.bytes, self.saved = "", 0, 0
        self.dev, self.last = None, 0
        self.month_reset = False
        self.failed = False
        try:
            d = json.loads(MEMORY.read_text())
            if isinstance(d, dict):
                self.month = d.get("month") if isinstance(d.get("month"), str) else ""
                b = d.get("bytes")
                self.bytes = b if type(b) is int and 0 <= b <= MAX_BYTES else 0
        except (OSError, ValueError):
            pass
        self.saved = self.bytes

    def sample(self, dev):
        month = time.strftime("%Y-%m")
        if month != self.month:
            self.month = month
            self.bytes = 0
            self.saved = -1
            self.month_reset = True
        read = counter(dev or self.dev) if (dev or self.dev) else None
        if self.dev and read is not None and read >= self.last and dev in (None, self.dev):
            self.bytes = min(MAX_BYTES, self.bytes + read - self.last)
        self.dev, self.last = (dev, read) if dev and read is not None else (None, 0)

    def save(self):
        if self.bytes == self.saved:
            return True
        ok = self.option.save_memory(self.month or time.strftime("%Y-%m"), self.bytes)
        if ok:
            self.saved = self.bytes
            if self.failed or self.month_reset:
                log("option_note", "internet", "month", "ok")
            self.failed = False
            self.month_reset = False
        elif not self.failed:
            self.failed = True
            log("option_note", "internet", "month", "failed")
        return ok


class Option(Part):
    COMMANDS = ("internet",)

    def __init__(self, svc):
        super().__init__(svc)
        self.now = "none"
        self.error = None
        self.busy = None
        self.auto = False
        self.current = None
        self.wish = None
        self.wish_auto = False
        self.cancelled = False
        self.stopped = False
        self.started = False
        self.kick = asyncio.Event()
        self.watch_task = None
        self.work_task = None
        self.arm_task = None
        self.child = None
        self.arm_proc = None
        self.arm_beacon_done = False
        self.rows = []
        self.meter = Meter(self)
        self.session = read_session()
        self.offline_since = None
        self.dead_since = None
        self.tries = 0
        self.not_before = 0.0
        self.armed_at = time.monotonic()
        self.asked = False
        self.strong = 0
        self.ignore = set()
        self.missing = {}
        self.moved = 0
        self.moved_at = time.monotonic()
        self.last_save = time.monotonic()

    # ---------- what the service asks

    def installed(self):
        try:
            return all((ROOT / dest.lstrip("/")).is_file() for dest in ROOT_FILES)
        except OSError:
            return False

    def names(self):
        if not self.installed():
            return []
        if getattr(self.svc.link, "tailscale_off", False):
            return []
        if any(shutil.which(p) is None for p in PROGRAMS):
            return []
        return ["internet"]

    def need(self):
        if not self.installed():
            return {"code": "internet_system_missing", "text": TEXT["missing"], "action": None, "label": None}
        if getattr(self.svc.link, "tailscale_off", False):
            return {"code": "tailscale_off_here", "text": TEXT["tailscale"], "action": None, "label": None}
        return None

    def state(self):
        return {"internet": {
            "now": self.now,
            "busy": self.busy,
            "auto": bool(self.auto and self.busy is not None),
            "month_bytes": min(max(int(self.meter.bytes), 0), MAX_BYTES),
            "error": self.error,
        }}

    def start(self):
        if self.stopped or not self.installed():
            return
        self.started = True
        self.armed_at = time.monotonic()
        self.watch_task = self.svc.spawn(self.watch())
        self.svc.spawn(self.refresh(force=True))

    async def stop(self):
        started = time.monotonic()
        self.stopped = True
        task, self.watch_task = self.watch_task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.gather(task, return_exceptions=True)
        arm_proc = self.arm_proc
        arm, self.arm_task = self.arm_task, None
        if arm is not None and not arm.done():
            arm.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.gather(arm, return_exceptions=True)
        procs = [p for p in (arm_proc, self.child) if p is not None and p.returncode is None]
        for proc in procs:
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
        if procs:
            waiters = [asyncio.ensure_future(x.wait()) for x in procs]
            budget = max(0.05, 4.2 - (time.monotonic() - started))
            try:
                await asyncio.wait(waiters, timeout=budget)
            finally:
                for proc in procs:
                    if proc.returncode is None:
                        with contextlib.suppress(ProcessLookupError):
                            proc.kill()
                if any(not w.done() for w in waiters):
                    await asyncio.wait(waiters, timeout=0.3)
                for w in waiters:
                    if not w.done():
                        w.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await asyncio.gather(*waiters, return_exceptions=True)
        work, self.work_task = self.work_task, None
        if work is not None and not work.done():
            remaining = max(0.0, 4.9 - (time.monotonic() - started))
            try:
                if remaining > 0.05:
                    await asyncio.wait_for(asyncio.shield(work), remaining)
                else:
                    raise asyncio.TimeoutError
            except (asyncio.TimeoutError, asyncio.CancelledError):
                work.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await asyncio.gather(work, return_exceptions=True)
        self.child = None
        self.arm_proc = None
        with contextlib.suppress(Exception):
            self.meter.save()

    def network_changed(self):
        self.kick.set()

    def locked_changed(self):
        self.kick.set()

    def woke(self):
        self.kick.set()

    def option_changed(self, name):
        if name == "internet":
            self.kick.set()

    # ---------- commands and switches

    def command(self, cmd, said):
        match cmd:
            case ["internet", ("phone" | "wifi" | "cancel") as verb]:
                if self.svc.locked() is not False:
                    return False, TEXT["locked"]
                if not self.installed():
                    return False, TEXT["missing"]
                if getattr(self.svc.link, "tailscale_off", False):
                    return False, TEXT["tailscale"]
                return self.request(verb)
        return False, "That command wasn't understood."

    def request(self, what):
        if what == "cancel":
            if self.busy is None or self.work_task is None:
                return True, ""
            if self.auto:
                log("option_note", "internet", "switch", "internet_busy")
                return False, TEXT["internet_busy"]
            self.wish = None
            self.wish_auto = False
            self.cancelled = True
            self.error = None
            self.terminate_work()
            log("option_note", "internet", "switch", "cancel")
            self.svc.publish()
            return True, ""
        if self.busy is not None:
            if self.auto:
                log("option_note", "internet", "switch", "internet_busy")
                return False, TEXT["internet_busy"]
            if self.current == what and self.wish is None and not self.cancelled:
                return True, ""
            self.wish = what
            self.wish_auto = False
            self.error = None
            self.terminate_work()
            self.svc.publish()
            return True, ""
        self.start_switch(what, auto=False)
        return True, ""

    def start_switch(self, what, auto):
        if self.stopped:
            return
        self.wish = what
        self.wish_auto = auto
        self.error = None
        self.cancelled = False
        if self.work_task is None or self.work_task.done():
            self.work_task = self.svc.spawn(self.run_loop())
        self.svc.publish()

    async def run_loop(self):
        try:
            while self.wish and not self.stopped:
                what, auto = self.wish, self.wish_auto
                self.wish = None
                self.wish_auto = False
                await self.run_switch(what, auto)
        finally:
            if not self.stopped:
                self.current = None
                self.busy = None
                self.auto = False
                self.cancelled = False
                self.svc.publish()

    def terminate_work(self):
        for proc in (self.arm_proc, self.child):
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.terminate()

    async def run_switch(self, what, auto):
        self.current = what
        self.busy = "connecting" if what == "phone" else "returning"
        self.auto = auto
        self.cancelled = False
        self.arm_beacon_done = False
        self.svc.publish()
        if auto:
            log("option_note", "internet", "switch", "auto")
        if what == "phone":
            await self.arm()
            if self.stopped or self.cancelled or self.wish:
                return
            started = time.monotonic()
            code, result = await self.run_child("connect")
            if self.stopped or self.cancelled or self.wish:
                return
            await self.refresh(force=True)
            self.finish_phone(auto, result, time.monotonic() - started)
        else:
            code, result = await self.run_child("home")
            if self.stopped or self.cancelled or self.wish:
                return
            await self.refresh(force=True)
            self.finish_wifi(auto, result)

    def finish_phone(self, auto, result, elapsed):
        if result in ("online", "slow"):
            self.error = None
            self.tries = 0
            self.not_before = 0.0
            self.offline_since = None
            self.dead_since = None
            self.session = {"auto": auto, "next": time.time() + RETURN_AFTER[0], "tries": 0}
            self.save_session()
            self.meter.save()
            log("option_note", "internet", "switch", "ok")
            self.svc.spawn(self.say("Online through your phone", f"Took {elapsed:.0f} seconds."))
        else:
            code = result if result in TEXT else "phone_failed"
            self.fail(code, auto)

    def finish_wifi(self, auto, result):
        if self.now == "wifi":
            self.error = None
            self.tries = 0
            self.not_before = 0.0
            self.session["next"] = 0.0
            self.session["tries"] = 0
            self.save_session()
            log("option_note", "internet", "switch", "ok")
            self.svc.spawn(self.say("Back on your normal Wi-Fi"))
            return
        self.fail("wifi_failed", True)

    def fail(self, code, auto):
        self.error = {"code": code, "text": TEXT.get(code, TEXT["phone_failed"])}
        log("option_note", "internet", "switch", code)
        pause = BACKOFF[min(self.tries, len(BACKOFF) - 1)]
        self.not_before = time.monotonic() + pause
        self.tries += 1
        if auto:
            self.session["tries"] = self.tries
            self.session["next"] = time.time() + RETURN_AFTER[min(self.tries, len(RETURN_AFTER) - 1)]
            self.save_session()

    async def say(self, title, body="", **more):
        """Notify only while the computer is unlocked; locked or unknown shows nothing and no button."""
        if self.svc.locked() is not False:
            return None
        return await notify(title, body, **more)

    def save_session(self):
        try:
            common.private_dir(RUN_DIR)
            common.write_file(SESSION, json.dumps(self.session))
        except OSError:
            pass

    def save_memory(self, month, count):
        """Write the month count, keeping the key and Bluetooth address that setup or internet-arm put there."""
        try:
            d = json.loads(MEMORY.read_text())
        except (OSError, ValueError):
            d = {}
        if not isinstance(d, dict):
            d = {}
        key = d.get("key") if isinstance(d.get("key"), str) and KEY.fullmatch(d["key"]) else None
        bt = d.get("bt") if isinstance(d.get("bt"), str) and BT.fullmatch(d["bt"].strip()) else None
        data = {"month": month, "bytes": min(max(int(count), 0), MAX_BYTES), "key": key,
                "bt": bt.upper() if bt else None}
        try:
            common.private_dir(common.STATE)
            common.write_file(MEMORY, json.dumps(data))
            return True
        except OSError:
            return False

    # ---------- the child programs

    async def arm(self):
        if self.stopped or self.arm_proc is not None:
            return
        try:
            proc = await asyncio.create_subprocess_exec(*ARM_ARGV, stdin=asyncio.subprocess.DEVNULL,
                                                        stdout=asyncio.subprocess.DEVNULL,
                                                        stderr=asyncio.subprocess.DEVNULL,
                                                        start_new_session=True)
        except OSError:
            log("option_note", "internet", "arm", "failed")
            return
        self.arm_proc = proc
        try:
            code = await asyncio.wait_for(proc.wait(), ARM_LIMIT)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
            code = -1
        except asyncio.CancelledError:
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
            raise
        finally:
            if self.arm_proc is proc:
                self.arm_proc = None
        if not self.stopped:
            log("option_note", "internet", "arm", "ok" if code == 0 else "failed")

    async def run_child(self, verb):
        common.private_dir(RUN_DIR)
        out_path = RUN_DIR / f"out.{os.getpid()}"
        text = ""
        try:
            with open(out_path, "wb") as f:
                try:
                    proc = await asyncio.create_subprocess_exec(
                        sys.executable, "-I", str(CHILD), verb, stdin=asyncio.subprocess.DEVNULL,
                        stdout=f, stderr=f, start_new_session=True)
                except OSError:
                    return -1, "phone_failed"
                self.child = proc
                try:
                    await asyncio.wait_for(proc.wait(), CHILD_LIMIT)
                except asyncio.TimeoutError:
                    with contextlib.suppress(ProcessLookupError):
                        proc.kill()
                    with contextlib.suppress(Exception):
                        await proc.wait()
                finally:
                    if self.child is proc:
                        self.child = None
            with contextlib.suppress(OSError):
                text = out_path.read_bytes()[-4096:].decode("utf-8", "replace")
        finally:
            with contextlib.suppress(OSError):
                out_path.unlink()
        return (proc.returncode if proc.returncode is not None else -1), result_code(text)

    # ---------- the watcher

    def tick_interval(self):
        if self.busy is not None:
            return TICK_WORK
        if self.dead_since is not None:
            return TICK_DEAD
        if self.now == "phone":
            return TICK_HOTSPOT
        return TICK_IDLE

    async def refresh(self, force=False):
        rows = await active_rows()
        self.rows = rows
        now, dev = classify(rows)
        was = self.now
        self.now = now
        old_dev = self.meter.dev
        self.meter.sample(dev)
        if old_dev != dev or was != now or (dev and time.monotonic() - self.last_save >= 30):
            self.meter.save()
            self.last_save = time.monotonic()
        if was != now or force:
            self.svc.publish()

    async def watch(self):
        while not self.stopped:
            self.kick.clear()
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            if self.stopped:
                break
            try:
                await asyncio.wait_for(self.kick.wait(), self.tick_interval())
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                raise

    async def tick(self):
        await self.refresh()
        if self.stopped:
            return
        if self.busy is not None:
            if self.current == "phone" and not self.arm_beacon_done:
                if any(n == "pocketside-beacon" for n, _, _ in self.rows):
                    self.arm_beacon_done = True
                    if self.arm_task is None or self.arm_task.done():
                        self.arm_task = self.svc.spawn(self.arm())
            return
        now = time.monotonic()
        if self.now == "phone":
            await self.on_hotspot(now)
            return
        st = await net_state()
        up = st["state"] == "connected"
        if up:
            self.offline_since = None
            self.asked = False
            if self.now == "bluetooth" and any(t in ("802-11-wireless", "802-3-ethernet")
                                               for _, t, _ in self.rows):
                await nmcli("con", "down", "pocketside-pan", t=5)
            if await no_internet():
                self.dead_since = self.dead_since or now
                if now - self.dead_since >= DEAD_FOR and now >= self.not_before:
                    if self.tries == 0:
                        await self.say("Your Wi-Fi has no internet", "Getting online through your phone…")
                    self.start_switch("phone", auto=True)
            else:
                self.dead_since = None
                self.tries = 0
                self.not_before = 0.0
                if now - self.armed_at >= ARM_EVERY:
                    self.armed_at = now
                    if self.arm_task is None or self.arm_task.done():
                        self.arm_task = self.svc.spawn(self.arm())
            return
        self.offline_since = self.offline_since or now
        self.dead_since = None
        if st["radio"] == "disabled":
            if not self.asked and now - self.offline_since >= RADIO_ASK:
                if self.svc.locked() is not False:
                    return
                self.asked = True
                await self.say("Wi-Fi is off", "Get online through your phone?",
                               actions=(("Use my phone", ("pocketside", "internet", "phone")),), expire=30000)
        elif st["state"] != "connecting" and now - self.offline_since >= OFFLINE_FOR and now >= self.not_before:
            if self.tries == 0:
                await self.say("No network", "Getting online through your phone…")
            self.start_switch("phone", auto=True)

    async def on_hotspot(self, now):
        self.offline_since = None
        self.dead_since = None
        self.asked = False
        st = await net_state()
        dev = st.get("wifi_dev") or ""
        total = counter(dev)
        if total is None:
            total = self.moved
        rate = (total - self.moved) / max(1.0, now - self.moved_at)
        self.moved, self.moved_at = total, now
        seen = await visible("auto")
        known = await known_wifi()
        for name in list(self.ignore):
            self.missing[name] = 0 if name in seen else self.missing.get(name, 0) + 1
            if self.missing[name] >= 3:
                self.ignore.discard(name)
                self.missing.pop(name, None)
        near = [name for name in known if seen.get(name, 0) >= 45]
        self.strong = self.strong + 1 if any(name not in self.ignore for name in near) else 0
        late = time.time() - self.session["next"]
        if self.strong >= 2 and (rate < BUSY_RATE or late > 900):
            self.strong = 0
            for name in near:
                self.ignore.add(name)
                self.missing[name] = 0
            self.start_switch("wifi", auto=True)
            return
        if near and late >= 0 and (rate < BUSY_RATE or late > 900):
            self.start_switch("wifi", auto=True)
