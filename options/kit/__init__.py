# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The testing kit, computer side. An .apk dropped on the phone's window is asked about here and installed on the
phone; "Testing..." turns the phone's dark mode and big text on for half an hour; `pocketside applog` shows an app's
log in a terminal; pages of this computer are opened for the phone's browser. The phone does the work. Nothing here
runs, listens or polls until it is used."""
import asyncio
import collections
import contextlib
import json
import os
import re
import secrets
import subprocess
import time
import unicodedata

import common
import files
import page
from common import log
from parts import Part

try:
    import alerts
except Exception:
    alerts = None

QUESTION, LOOK_MOST, WAIT_LINK, LOG_WAIT = 35, 1800, 600, 10
LIMIT_INFO, LIMIT_INSTALL, LIMIT_END, LIMIT_LOOK, LIMIT_OPEN, LIMIT_LOG = 12, 240, 12, 15, 10, 15   # the installer has 180
TICKET = 15                       # s: how long the phone has to dial the log's stream after it said yes
MOST_APPS, MOST_WAITING = 30, 20
LINE_MOST, LINE_BYTES, LOG_CHARS = 4000, 16000, 256 << 10
RETRY_PAUSE = 0.2                   # s: between two tries of one question, when the link is there and gives no answer
LABEL_MOST = 300                    # the phone cuts a label at 200; a longer one from it is still read, and cut here
LOCKED_NOW = {("apk", "yes"), ("apk", "open"), ("look", "dark"), ("look", "text"), ("applog", "open")}

PACKAGE = re.compile(r"(?=.{3,200}\Z)[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+")
HEX32, HEX64 = re.compile(r"[0-9a-f]{32}"), re.compile(r"[0-9a-f]{64}")
CODE = re.compile(r"[A-Z][A-Z_]{0,59}")                    # the installer's own code, as the phone checks it
PHONE = str(common.APP / "pocketside")                     # for the buttons, as add.py does
TERMINAL_PHONE = common.HOME / ".local/bin/pocketside"      # what a terminal runs: the installed program

TEXT = {
    "old_phone": common.LINK_TEXT["phone_old"],
    "away": "Your phone isn't connected.",
    "locked": "Unlock this computer first.",
    "not_understood": "That command wasn't understood.",
    "run_out": "That has run out. Send it again.",
    "failed": "That didn't work. Send it again.",
    "open_failed": "That didn't work. Try again.",
    "no_answer": "No answer. Look on your phone before you send it again.",
    "busy": "Your phone is still installing. Send it again in a moment.",
    "cant_read": "Your phone can't read FILE. It may be damaged, or made for a newer Android.",
    "kept": "FILE is in your phone's Downloads. It wasn't installed.",
    "locked_phone": "Unlock your phone, then try again. FILE is in its Downloads.",
    "blocked": "Your phone blocked the install. Check Auto Blocker and Play Protect there.",
    "same_sdk": "NAME is made for too old an Android.",
    "installer": {
        "INSTALL_FAILED_UPDATE_INCOMPATIBLE": "NAME is signed by someone else. Remove the old one on your phone first.",
        "INSTALL_FAILED_VERSION_DOWNGRADE": "Your phone has a newer NAME. Nothing changed.",
        "INSTALL_FAILED_OLDER_SDK": "NAME needs a newer Android than your phone has.",
        "INSTALL_FAILED_DEPRECATED_SDK_VERSION": "NAME is made for too old an Android.",
        "INSTALL_FAILED_PERMISSION_MODEL_DOWNGRADE": "NAME is made for too old an Android.",
        "INSTALL_FAILED_NO_MATCHING_ABIS": "NAME isn't built for your phone's processor.",
        "INSTALL_FAILED_CPU_ABI_INCOMPATIBLE": "NAME isn't built for your phone's processor.",
        "INSTALL_FAILED_INSUFFICIENT_STORAGE": "Your phone is out of space.",
        "INSTALL_FAILED_USER_RESTRICTED": "Your phone blocked the install. Check Auto Blocker and Play Protect there.",
        "INSTALL_FAILED_ABORTED": "Your phone blocked the install. Check Auto Blocker and Play Protect there.",
        "INSTALL_FAILED_INVALID_APK": "Your phone can't read FILE. It may be damaged, or made for a newer Android.",
    },
    "log_head": 'Log of NAME (PACKAGE). Ctrl + C ends it. "Isn\'t responding" notes are not in it.',
    "not_test": "Only for apps you built yourself.",
    "app_gone": "That app isn't on your phone.",
    "no_app": "No app is open on your phone.",
    "log_failed": "The log couldn't be read. Try again.",
    "phone_gone": "The phone has gone.",
    "other_log": "Another log was opened.",
    "locked_log": "This computer was locked.",
    "look_failed": "Your phone didn't change it. Try again.",
    "look_unknown": "Your phone hasn't answered. Its own look comes back by itself.",
    "partly": "Your phone may still have the dark mode or text size you set from here: Settings, Display.",
    "doors": {
        "open": "localhost:{port} is on your phone.",
        "nothing": "Nothing answers on localhost:{port} here.",
        "slow": "localhost:{port} didn't answer. Open it here first, then try again.",
        "http": "That port isn't a web page.",
        "remote": "That port controls a browser or a program, so it stays here.",
        "owner": "localhost:{port} belongs to the system here. Open it in your browser and press Super + Ctrl + J.",
        "taken": "Your phone already uses port {port}.",
        "many": "Three pages are on your phone already. Stop one in Testing...",
        "browser": "Make Chrome the standard browser on your phone, then try again.",
        "failed": "Your phone didn't open it. Try again.",
        "stopped": "localhost:{port} was stopped before it opened.",
        "lost": "Your phone closed localhost:{port}. Send it again.",
        "idle": "localhost:{port} was closed: nothing used it for half an hour.",
        "long": "localhost:{port} was closed after 8 hours.",
        "away": "localhost:{port} was closed: this computer is locked.",
        "old": common.LINK_TEXT["phone_old"],
        "range": "Give a port from 1024 to 65535.",
        "locked": "Unlock this computer first.",
        "no_route": "Can't reach your phone. Check that it's on and nearby.",
    },
}

from . import doors as doors_mod
DROP = ("Cc", "Cf", "Cn", "Co", "Cs")       # controls, format, unassigned, private use, surrogates


def fill(words, **values):
    """The words with NAME, FILE or PACKAGE put in. One pass: a name that holds a placeholder stays as it is."""
    return re.sub(r"NAME|FILE|PACKAGE", lambda m: values[m[0].lower()], words)


def clean(text, most):
    """A name from outside: plain letters on one line, cut to `most` characters with "…"; "" when nothing is left."""
    if not isinstance(text, str):
        return ""
    out = "".join(" " if c.isspace() else "" if unicodedata.category(c) in DROP else c for c in text)
    out = " ".join(out.split())
    return out if len(out) <= most else out[:most - 1].rstrip() + "…"


LOG_DROP = re.compile("[\x00-\x08\x0a-\x1f\x7f-\x9f\u061c\u2028\u2029\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def log_clean(line):
    """A line of an app's log: no control characters but the tab, no direction characters, no line or paragraph
    separators. Kept as it is otherwise, so that the words of the log stay the words of the log. One pass in C."""
    return LOG_DROP.sub("", line)


def parsed(m):
    """The phone's answer about a file, every field checked for type, length and form; None when one does not fit."""
    if not (isinstance(m, dict) and m.get("ok") is True):
        return None
    pkg, label, version = m.get("package"), m.get("label"), m.get("version")
    code, signer, sha, have = m.get("code"), m.get("signer"), m.get("sha"), m.get("have")
    good = (isinstance(pkg, str) and PACKAGE.fullmatch(pkg) and isinstance(label, str) and len(label) <= LABEL_MOST
            and isinstance(version, str) and len(version) <= 60 and type(code) is int and 0 <= code < 2 ** 63
            and isinstance(signer, str) and HEX64.fullmatch(signer) and isinstance(sha, str) and HEX64.fullmatch(sha)
            and type(m.get("test")) is bool and type(m.get("debug")) is bool
            and (have is None or isinstance(have, dict) and type(have.get("code")) is int
                 and isinstance(have.get("signer"), str) and HEX64.fullmatch(have["signer"])))
    if not good:
        return None
    return {"package": pkg, "name": clean(label, 40) or pkg, "version": clean(version, 20), "signer": signer,
            "sha": sha, "test": m["test"], "have": have}


def load(path):
    """The apps the user said yes to, newest first. A file that is too big, broken or not ours counts as none."""
    try:
        if path.stat().st_size > 65536:
            return {}
        d = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    apps = d.get("apps") if isinstance(d, dict) else None
    if not isinstance(apps, dict):
        return {}
    out = {}
    for pkg, v in apps.items():
        if (isinstance(pkg, str) and PACKAGE.fullmatch(pkg) and isinstance(v, dict)
                and isinstance(v.get("signer"), str) and HEX64.fullmatch(v["signer"])
                and isinstance(v.get("name"), str) and type(v.get("at")) is int):
            out[pkg] = {"signer": v["signer"], "name": clean(v["name"], 40) or pkg, "at": v["at"]}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["at"])[:MOST_APPS])


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)       # goes on while asleep, as the phone's look does


def installer_words(code, name, file):
    if code == "locked":
        return fill(TEXT["locked_phone"], file=file)
    if code in ("changed", "failed", "gone"):
        return TEXT["failed"]
    if code == "busy":
        return TEXT["busy"]
    if code == "timeout":
        return TEXT["no_answer"]
    if code == "broken" or code.startswith("INSTALL_PARSE_FAILED_"):
        return fill(TEXT["cant_read"], file=file)
    if code.startswith("INSTALL_FAILED_VERIFICATION_"):
        return TEXT["blocked"]
    if code in TEXT["installer"]:
        return fill(TEXT["installer"][code], name=name, file=file)
    return f"Your phone didn't take it ({code})."


class Tail:
    """What a terminal is still to show: the newest lines up to LOG_CHARS. Older lines go, and are counted, so that a
    slow terminal costs a fixed amount of memory."""

    def __init__(self):
        self.lines, self.size, self.left = collections.deque(), 0, 0
        self.more, self.over = asyncio.Event(), False

    def push(self, line):
        self.lines.append(line)
        self.size += len(line)
        self.more.set()
        while self.size > LOG_CHARS:
            self.size -= len(self.lines.popleft())
            self.left += 1

    def end(self, line=None):
        if line:
            self.push(line)
        self.over = True
        self.more.set()


class Option(Part):
    COMMANDS = ("apk", "look", "door", "applog")

    def __init__(self, svc):
        super().__init__(svc)
        self.file = common.STATE / "kit.json"
        self.apps = load(self.file)             # package -> {"signer", "name", "at"}
        self.turn = asyncio.Lock()              # one file at a time: its question and its install
        self.linked = asyncio.Event()           # set while a bridge has said what it can do
        self.waiting = 0                        # .apk files taken and not yet ended
        self.answered = collections.deque(maxlen=20)     # keys the user has answered: a second press is no fault
        self.asking = {}                        # one-time key -> (future of yes or no, its job, when it runs out)
        self.installing = False
        self.look = None                        # the phone's last answer about its look
        self.until = None                       # CLOCK_BOOTTIME when a look of ours goes back
        self.timer = None
        self.owed_back = False                  # a look-back the phone did not answer: sent again at its next link
        self.run = None                         # the log on a terminal now: a future, set when it must end
        self.logging = False                    # a log is asked for or running
        self.held_say = None                    # a sentence that waited for the unlock
        self.children = []
        self.doors = doors_mod.Doors(svc)       # the local web pages of the kit

    # ---------- what the service asks

    def able(self):
        return self.svc.link.bridge is not None and "kit" in self.svc.link.can["bridge"]

    def away(self):
        # a phone that has just come says what it can do a moment later
        return TEXT["old_phone"] if self.svc.link.bridge and self.svc.link.can["bridge"] else TEXT["away"]

    def names(self):
        return ["kit"] if self.able() else []

    def busy(self):
        return bool(self.installing or self.logging or (self.run is not None and not self.run.done())
                    or (self.look is not None and self.look["held"]) or self.doors.busy())

    def state(self):
        look = None
        if self.look is not None:
            until = None if self.until is None else round(time.time() + max(0.0, self.until - boottime()))
            look = {**self.look, "until": until}
        locked = self.svc.locked() is not False
        newest = [] if locked else sorted(self.apps.items(), key=lambda kv: -kv[1]["at"])[:3]
        up = self.svc.link.bridge is not None
        return {"kit": {"apps": [{"package": p, "name": v["name"]} for p, v in newest],
                        "busy": "installing" if self.installing else None,
                        "look": look,
                        "doors": self.doors.ports() if up else [],
                        "said": None if locked else self.doors.said}}

    def connected(self, side):
        if side == "bridge":
            self.linked.set()
            if "kit" in self.svc.link.can["bridge"]:
                self.svc.spawn(self.resume())
            self.doors.connected(side)

    def disconnected(self, side):
        if side == "bridge":
            self.linked.clear()
            self.doors.disconnected(side)

    def locked_changed(self):
        if self.svc.locked() is not False:      # a question that is not answered is kept, as "Just send" would
            for fut, _, _ in self.asking.values():
                if not fut.done():
                    fut.set_result(False)
            if self.run is not None and not self.run.done():
                self.run.set_result("locked")
                self.svc.spawn(self.svc.link.request("applog-stop", limit=5))
        elif self.held_say:
            text, self.held_say = self.held_say, None
            self.svc.spawn(self.card("@PHONE@", text))
        self.doors.locked_changed()

    def message(self, side, m):
        self.doors.message(side, m)

    def woke(self):
        self.due()                              # the clock went on while asleep: is the look due?
        self.doors.woke()

    async def stop(self):
        """Within 5 s: the look goes back, the questions are kept, the log ends, every door closes."""
        waits = []
        for fut, _, _ in list(self.asking.values()):
            if not fut.done():
                fut.set_result(False)
        if self.run is not None and not self.run.done():
            self.run.set_result("stop")
        if self.logging:
            waits.append(asyncio.ensure_future(self.svc.link.request("applog-stop", limit=5)))
            self.logging = False
        if self.until is not None or (self.look is not None and self.look["held"]):
            waits.append(asyncio.ensure_future(self.look_back("stop")))
        self.disarm()
        waits.append(asyncio.ensure_future(self.doors.stop()))
        if waits:
            await asyncio.wait(waits, timeout=4.5)

    def changed(self):
        """Something the phone must keep hearing about: its heartbeat goes to 25 s while it is busy."""
        if self.busy() and self.svc.link.bridge is not None:
            self.svc.link.bridge.kick.set()
        self.svc.publish()

    # ---------- the .apk files

    def apk(self, path):
        """Called by files.send for each .apk: True when this part takes it (it asks, then installs or sends it on);
        False when the file is sent like any other."""
        if not self.able() or self.svc.locked() is not False or self.waiting >= MOST_WAITING:
            return False
        try:
            fd, size = files.regular(path)      # never waits on a pipe put in the file's place
            with open(fd, "rb") as f:
                magic = f.read(4)
        except OSError:
            return False
        if magic != b"PK\x03\x04":
            return False
        self.waiting += 1
        self.svc.spawn(self.job(path, size))
        return True

    async def job(self, path, size):
        try:
            async with self.turn:
                await self.handle(path, size)
        except Exception as e:                  # a file never goes quiet: the log says what broke
            log("option_note", "kit", "apk", "none")
        finally:
            self.waiting -= 1

    async def handle(self, path, size):
        base = clean(os.path.basename(path), 200) or "app.apk"
        file = clean(base, 40)
        files_part = self.svc.part("files")
        if files_part is None:
            log("option_note", "kit", "apk", "refused")
            return
        try:
            name = await files_part.give(path, "kit")
        except files.Fail as e:
            if e.code != "stopped":             # the user cancelled the transfers: nobody is told
                log("option_note", "kit", "apk", "refused")
                await self.card("@PHONE@", files.TEXT[e.code])
            return
        if self.svc.locked() is not False:      # the lock came during the upload: nothing is installed
            return await self.end("apk-keep", name, base, fill(TEXT["kept"], file=file))
        m = await self.ask("apk-info", LIMIT_INFO, file=name)
        info = parsed(m)
        if info is None:
            log("option_note", "kit", "apk", "refused")
            words = TEXT["cant_read"] if m is not None and (m.get("error") == "broken" or m.get("ok") is True) else TEXT["failed"]
            return await self.end("apk-drop", name, base, fill(words, file=file))
        version = f" {info['version']}" if info["version"] else ""
        if not await self.question(info["name"] + version, info["package"], info["signer"], info["have"],
                                   info["test"]):
            return await self.end("apk-keep", name, base, fill(TEXT["kept"], file=file))
        await self.install(name, base, file, info, size)

    async def question(self, title, pkg, signer, have, test):
        """The user's answer from the card's buttons: True to install. False when it is not given in time, when no
        card can be shown, or when the computer locks."""
        if self.svc.locked() is not False:
            return False
        key = secrets.token_hex(16)
        fut, deadline = asyncio.get_running_loop().create_future(), time.monotonic() + QUESTION
        self.asking[key] = (fut, asyncio.current_task(), deadline)
        try:
            if have is None:
                who = "new on your phone"
            elif have["signer"] == signer:
                who = "same signer as the one installed"
            else:
                who = "NOT the signer of the one installed"
            groups = " ".join(signer[:16][i:i + 4] for i in range(0, 16, 4))
            body = f"{pkg} · signed by {groups} · {who}"
            head = f"Install {'the test build ' if test else ''}{title} on your phone?"
            buttons = [("Install", [PHONE, "apk", "yes", key]), ("Just send", [PHONE, "apk", "no", key])]
            if await self.card(head, body, app="omarchy-action", click=False, expire=30000, actions=buttons) is None:
                return False
            log("option_note", "kit", "apk", "asked")
            return await asyncio.wait_for(fut, max(0.0, deadline - time.monotonic()))
        except asyncio.TimeoutError:
            return False
        finally:
            self.asking.pop(key, None)

    async def install(self, name, base, file, info, size):
        self.installing = True
        self.changed()
        try:
            m = await self.ask("apk-install", LIMIT_INSTALL, file=name, sha=info["sha"], test=info["test"])
        finally:
            self.installing = False
            self.changed()
        NAME, pkg = info["name"], info["package"]
        if m is not None and m.get("ok") is True:
            log("option_note", "kit", "apk", "installed")
            self.remember(pkg, info["signer"], NAME)
            self.changed()                      # the list of apps is in the state from now on
            version = f" {info['version']}" if info["version"] else ""
            return await self.card(f"{NAME}{version} is on your phone", "", actions=[
                ("Open", [PHONE, "apk", "open", pkg])], click=False)
        code = "timeout" if m is None else m.get("error")
        if code == "repeat":                # the bridge restarted during the install: nobody knows whether it went in
            code = "timeout"
        if not (isinstance(code, str) and (code in ("locked", "changed", "failed", "gone", "busy", "timeout", "broken")
                                           or CODE.fullmatch(code))):
            code = "failed"
        log("option_note", "kit", "apk", "refused")
        if code == "locked":
            return await self.end("apk-keep", name, base, installer_words(code, NAME, file))
        await self.end("apk-drop", name, base, installer_words(code, NAME, file))

    async def end(self, verb, name, base, words):
        """The file leaves the phone's folder for good: apk-drop deletes it, apk-keep moves it to Downloads. Then
        `words` is said; a keep that failed says that instead."""
        fields = {"file": name, "name": base} if verb == "apk-keep" else {"file": name}
        m = await self.ask(verb, LIMIT_END, **fields)
        kept = verb == "apk-keep" and m is not None and m.get("ok") is True
        if verb == "apk-keep" and not kept:     # no answer, or its bridge began anew meanwhile: it may be there
            words = TEXT["no_answer"] if m is None or m.get("error") == "repeat" else TEXT["failed"]
        if kept:
            log("option_note", "kit", "apk", "kept")
        if words:
            if self.svc.locked() is not False:
                self.held_say = words
            else:
                await self.card("@PHONE@", words)

    async def ask(self, verb, limit, **fields):
        """The phone's answer, or None. When the link went, the same question with the same id is asked again at the
        next link, for WAIT_LINK seconds: the phone gives the answer it kept, or waits for the install that runs. A
        silence on a link that is still there is no answer."""
        rid = secrets.token_hex(16)
        deadline = time.monotonic() + WAIT_LINK
        while True:
            conn = self.svc.link.bridge
            m = await self.svc.link.request(verb, limit=limit, rid=rid, **fields)
            if m is not None or (conn is not None and self.svc.link.bridge is conn):
                return m
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                await asyncio.wait_for(self.linked.wait(), left)
            except asyncio.TimeoutError:
                return None
            await asyncio.sleep(min(RETRY_PAUSE, max(0.0, deadline - time.monotonic())))

    def remember(self, pkg, signer, name):
        self.apps[pkg] = {"signer": signer, "name": name, "at": int(time.time())}
        self.apps = dict(sorted(self.apps.items(), key=lambda kv: -kv[1]["at"])[:MOST_APPS])
        self.save()

    def save(self):
        """Whole file or nothing, for this user only; a failure is said in the log and the list holds for this run."""
        try:
            common.private_dir(common.STATE)
            common.write_file(self.file, json.dumps({"apps": self.apps}))
        except OSError:
            log("option_note", "kit", "apk", "none")

    async def card(self, head, body="", **more):
        """One pop-up, out of the shell's history, with our buttons only. None while the computer is locked."""
        if self.svc.locked() is not False:
            return None
        if head == "@PHONE@":
            head = common.PHONE["name"]
        more.setdefault("app", common.PHONE["name"])
        return await common.notify(head, body, transient=True, **more)

    # ---------- the phone's look

    def absorb(self, m):
        """The look, from an answer that has it; False when the answer does not."""
        if not isinstance(m, dict):
            return False
        dark, held, base, mine = m.get("dark"), m.get("held"), m.get("base"), m.get("mine")
        if not (type(dark) is bool and type(held) is bool and base in ("dark", "light") and isinstance(mine, dict)
                and type(mine.get("text")) is bool and (mine.get("dark") is None or type(mine.get("dark")) is bool)):
            log("option_note", "kit", "look", "failed")
            return False
        self.look = {"dark": dark, "text": mine["text"], "held": held, "base": base}
        if not held:
            self.until = None
            self.disarm()
        self.changed()
        return True

    def arm(self):
        self.disarm()
        if self.until is not None:
            self.timer = asyncio.get_running_loop().call_later(max(0.0, self.until - boottime()), self.due)

    def disarm(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def due(self):
        self.timer = None
        if self.until is None:
            return
        if boottime() >= self.until:
            self.until = None
            self.changed()                      # the state says no time is left, from now on
            self.svc.spawn(self.look_back("old"))
        else:
            self.arm()

    async def resume(self):
        """A new link: an answer owed for the look is given, and a look that is held when nothing of this run wants
        it goes back. The questions and installs ask again by themselves."""
        m = await self.svc.link.request("look", limit=LIMIT_LOOK)
        self.absorb(m)
        if self.owed_back or (self.look is not None and self.look["held"] and self.until is None):
            await self.look_back("connected")

    async def look_set(self, dark, text):
        m = await self.svc.link.request("look-set", limit=LIMIT_LOOK, dark=dark, text=text)
        if m is not None and m.get("ok") is True and self.absorb(m):
            log("option_note", "kit", "look", "set")
            return
        now = await self.svc.link.request("look", limit=LIMIT_LOOK)      # the answer was lost, or it was a no: what is so?
        if not (now is not None and now.get("ok") is True and self.absorb(now)):
            log("option_note", "kit", "look", "failed")
            await self.card("@PHONE@", TEXT["look_unknown"])
        elif not ((dark is None or now["dark"] is dark) and (text is None or now["mine"]["text"] is text)):
            log("option_note", "kit", "look", "failed")
            await self.card("@PHONE@", TEXT["look_failed"])

    async def look_back(self, why):
        if self.svc.link.bridge is None:        # nobody to ask: no card; it goes back at the next link
            self.owed_back = True
            return
        m = await self.svc.link.request("look-back", limit=LIMIT_LOOK)
        partly = m is not None and (m.get("error") == "partly" or m.get("partly") is True)
        if m is None:
            self.owed_back = True
        else:
            self.owed_back = False
            self.absorb(m)
        fail = m is None or (m.get("ok") is not True and not partly)
        log("option_note", "kit", "look", "failed" if partly or fail else "back")
        if partly:
            await self.card("@PHONE@", TEXT["partly"])
        elif fail and why in ("asked", "old"):
            await self.card("@PHONE@", TEXT["look_unknown"] if m is None else TEXT["look_failed"])

    # ---------- the user's commands

    def command(self, cmd, said):
        if cmd[0] == "door":
            return self.doors.command(cmd, said)
        if self.svc.locked() is not False and tuple(cmd[:2]) in LOCKED_NOW:
            return False, TEXT["locked"]
        match cmd:
            case ["apk", ("yes" | "no") as word, key] if HEX32.fullmatch(key):
                return self.answer(word, key)
            case ["apk", "open", pkg] if PACKAGE.fullmatch(pkg):
                if not self.able():
                    return False, self.away()
                self.svc.spawn(self.open_app(pkg))
                return True, ""
            case ["apk", "forget", pkg] if PACKAGE.fullmatch(pkg):
                rec = self.apps.pop(pkg, None)
                if rec is None:
                    return True, ""
                self.save()
                self.changed()
                return True, f"{rec['name']} is off the list."
            case ["look"]:
                if not self.able():
                    return False, self.away()
                self.svc.spawn(self.look_ask())
                return True, ""
            case ["look", "back"]:
                if not self.able():
                    return False, self.away()
                self.svc.spawn(self.look_back("asked"))
                return True, ""
            case ["look", ("dark" | "text") as what, ("on" | "off") as word]:
                if not self.able():
                    return False, self.away()
                on = word == "on"
                self.until = boottime() + LOOK_MOST      # half an hour from the last press that sets something
                self.arm()
                self.svc.spawn(self.look_set(on if what == "dark" else None, on if what == "text" else None))
                return True, ""
            case ["applog", "open", *args]:
                return self.open_log(args)
        return False, TEXT["not_understood"]

    def answer(self, word, key):
        if key in self.answered:                # a second press on the same card
            return True, ""
        hit = self.asking.get(key)
        if hit is None or hit[0].done() or time.monotonic() > hit[2]:
            self.svc.spawn(self.card("@PHONE@", TEXT["run_out"]))
            return False, TEXT["run_out"]
        hit[0].set_result(word == "yes")
        self.answered.append(key)
        return True, ""

    async def open_app(self, pkg):
        m = await self.svc.link.request("kit-open", limit=LIMIT_OPEN, package=pkg)
        if m is not None and m.get("ok") is True:
            self.svc.do(["screen", "open"])
        else:
            await self.card("@PHONE@", TEXT["app_gone"] if m and m.get("error") == "gone" else TEXT["open_failed"])

    async def look_ask(self):
        self.absorb(await self.svc.link.request("look", limit=LIMIT_LOOK))

    # ---------- the local web pages

    def send_local(self, text, front):
        """A page of this computer sent to the phone: the door opens on a press for that port, then the page goes to
        the phone's browser. Immediate refusals give their sentence; the rest runs as a task and shows its card."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        url, port, host, https, bad = doors_mod.check_local(text)
        if bad:
            return False, local_sentence(bad)
        if not self.able():
            return False, TEXT["doors"][self.doors.away()]
        if port in doors_mod.REFUSED or port == self.svc.setting("port"):
            return False, TEXT["doors"]["remote"]
        self.svc.spawn(self.send_local_job(url, port, host, https, front))
        return True, ""

    async def send_local_job(self, url, port, host, https, front):
        before = self.doors.door(port)
        code = await self.doors.open(port, host, https, front)
        if code:
            await self.card("@PHONE@", self.doors.sentence(code, port))
            return
        mine = self.doors.door(port)
        why = await self.bring_link(url)
        if why in ("locked", "no_route", "failed"):
            if before is None and mine is not None and self.doors.door(port) is mine:
                self.doors.close(port, "failed")
            await self.card("@PHONE@", page.TEXT.get(why, TEXT["doors"]["locked"]))
            return
        if mine is None or self.doors.door(port) is not mine:
            await self.card("@PHONE@", (mine.over if mine is not None and mine.over
                                        else self.doors.sentence("stopped", port)))
            return
        head = f"localhost:{port} is on your phone"
        body = ("Unlock your phone to see it." if why == "locked_phone"
                else "To stop it or add a port: right-click the phone button, Testing...")
        await self.card(head, body)

    async def bring_link(self, url):
        """Opens the page on the phone: None when it opened, "locked_phone" when the phone is locked, else a code."""
        if self.svc.locked() is not False:
            return "locked"
        screen = self.svc.part("screen")
        leave = getattr(screen, "leave_app", None)
        if leave is not None:
            await leave()
        if self.svc.locked() is not False:
            return "locked"
        m = await self.svc.link.request("open-link", limit=20, url=url, wake=not self.screen_open())
        if self.svc.locked() is not False:
            return "locked"
        if m is None:
            return "no_route"
        if m.get("ok") is not True:
            return "failed"
        return "locked_phone" if m.get("locked") is True else None

    def screen_open(self):
        screen = self.svc.part("screen")
        if screen is None:
            return False
        try:
            return (screen.state().get("screen") or {}).get("state") == "open"
        except Exception:
            return False

    async def door(self, port, reader, writer):
        """One connection of the phone's browser through a door of the kit."""
        await self.doors.came(reader, writer, port)
        return True

    # ---------- the log of an app

    def open_log(self, args):
        """`pocketside applog open [PACKAGE]`: a terminal runs the log. Started and not waited for."""
        if len(args) > 1 or not all(PACKAGE.fullmatch(a) for a in args):
            return False, TEXT["not_understood"]
        self.children = [p for p in self.children if p.poll() is None]      # the ended ones are reaped
        argv = ["xdg-terminal-exec", str(TERMINAL_PHONE), "applog", *args, "--pause"]
        try:
            self.children.append(subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        except OSError:
            return False, TEXT["open_failed"]
        return True, ""

    async def applog(self, args, reader, writer):
        """`pocketside applog [PACKAGE]` (see parts.applog): one line {"ok","text"}, then the log until one side ends
        it. Always answers, so True."""
        try:
            await self.log(args, reader, writer)
        except OSError:
            pass
        return True

    async def log(self, args, reader, writer):
        if self.svc.locked() is not False:
            return reply(writer, False, TEXT["locked"])
        if not self.able():
            return reply(writer, False, self.away())
        args = strip_pause(args)
        if args is None:
            return reply(writer, False, TEXT["not_understood"])
        self.logging = True
        try:
            ticket, came = self.svc.link.ticket("bridge", TICKET)
            m = await self.svc.link.request("applog-start", limit=LIMIT_LOG, package=args[0] if args else "",
                                            ticket=ticket)
            if not (m is not None and m.get("ok") is True):
                came.cancel()
                return reply(writer, False, log_words(m, args))
            pkg, label = m.get("package"), m.get("label")
            if not (isinstance(pkg, str) and PACKAGE.fullmatch(pkg) and isinstance(label, str)
                    and len(label) <= LABEL_MOST):
                came.cancel()
                self.svc.spawn(self.svc.link.request("applog-stop", limit=5))
                return reply(writer, False, TEXT["log_failed"])
            await asyncio.wait({came}, timeout=LOG_WAIT)
            if not came.done() or came.cancelled():
                came.cancel()
                self.svc.spawn(self.svc.link.request("applog-stop", limit=5))
                return reply(writer, False, TEXT["log_failed"])
            dreader, dwriter = came.result()
            try:
                head = fill(TEXT["log_head"], name=clean(label, 40) or pkg, package=pkg)
                reply(writer, True, head)
                await writer.drain()
                await self.run_log(dreader, writer, reader)
            finally:
                dwriter.close()
        finally:
            self.logging = False
            self.changed()

    async def run_log(self, dreader, writer, reader):
        """Lines from the phone to the terminal until one side ends it. A newer log ends this one with its own line."""
        ending = asyncio.get_running_loop().create_future()
        old, self.run = self.run, ending
        if old is not None and not old.done():
            old.set_result("another")
        tail = Tail()
        watch = asyncio.ensure_future(terminal_closed(reader))
        fed = asyncio.ensure_future(feed(dreader, tail))
        sender = asyncio.ensure_future(out(tail, writer))
        try:
            await asyncio.wait({watch, fed, ending}, return_when=asyncio.FIRST_COMPLETED)
            if watch.done():                    # the terminal closed: the phone's log is stopped
                self.svc.spawn(self.svc.link.request("applog-stop", limit=5))
            else:
                if fed.done():                  # the phone ended its stream: a newer log may be starting right now
                    await asyncio.wait({ending}, timeout=1)
                    tail.end(end_line(ending.result()) if ending.done() else TEXT["phone_gone"])
                else:                           # the phone's stream goes on; a newer log or a stop takes its place
                    fed.cancel()
                    tail.end(end_line(ending.result()))
                await asyncio.wait({sender, watch}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (watch, fed, sender):
                t.cancel()
            if self.run is ending:
                self.run = None
            self.changed()


def local_sentence(code):
    if code == "port":
        return TEXT["doors"]["range"]
    if code == "local":
        return page.TEXT["local"]
    return page.TEXT.get(code, TEXT["doors"]["range"])


def strip_pause(args):
    """The log's arguments without the trailing --pause of a terminal. None when they are not one package."""
    if not isinstance(args, list):
        return None
    a = list(args)
    if a and a[-1] == "--pause":
        a = a[:-1]
    return a if len(a) <= 1 and all(isinstance(x, str) and PACKAGE.fullmatch(x) for x in a) else None


def end_line(why):
    if why == "another":
        return TEXT["other_log"]
    if why == "locked":
        return TEXT["locked_log"]
    return None


def reply(writer, ok, text):
    writer.write(json.dumps({"ok": ok, "text": text}).encode() + b"\n")


def log_words(m, args):
    error = m.get("error") if isinstance(m, dict) else None
    if error == "not_test":
        return TEXT["not_test"]
    if error == "gone":
        return TEXT["app_gone"]
    if error == "none":                     # nothing in front that can be named
        return TEXT["no_app"]
    return TEXT["log_failed"]


async def terminal_closed(reader):
    with contextlib.suppress(OSError):
        while await reader.read(4096):          # nothing is sent to us: the end is the terminal's own
            pass


async def feed(dreader, tail):
    """The phone's bytes, line by line, cleaned. A line that goes on past LINE_BYTES is cut, and the rest of it
    dropped; a half character at a cut is dropped too."""
    buf, dropping = b"", False
    with contextlib.suppress(OSError):
        while chunk := await dreader.read(65536):
            *lines, buf = (buf + chunk).split(b"\n")
            for raw in lines:
                if dropping:
                    dropping = False
                else:
                    tail.push(log_clean(raw.decode("utf-8", "ignore"))[:LINE_MOST])
            if dropping:
                buf = b""
            elif len(buf) > LINE_BYTES:
                tail.push(log_clean(buf.decode("utf-8", "ignore"))[:LINE_MOST])
                buf, dropping = b"", True
    if buf and not dropping:
        tail.push(log_clean(buf.decode("utf-8", "ignore"))[:LINE_MOST])


async def out(tail, writer):
    try:
        while True:
            if tail.left:
                writer.write(f"... {tail.left} lines left out\n".encode())
                tail.left = 0
            if not tail.lines:
                if tail.over:
                    await writer.drain()
                    return
                tail.more.clear()
                await tail.more.wait()
                continue
            line = tail.lines.popleft()
            tail.size -= len(line)
            writer.write((line + "\n").encode())
            await writer.drain()
    except OSError:                             # the terminal closed: nothing more is said to it
        return
