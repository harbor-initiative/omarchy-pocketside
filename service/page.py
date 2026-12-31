# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Sends a web address to the phone's browser: the page in front here (read from the browser's address bar, or from a
copy when the clipboard is shared), or an address the user gives on standard input. An address is checked before it
goes: http or https, no user name, no loopback or local name (those are pages of this computer, which stay here).
"""
import asyncio
import contextlib
import ipaddress
import json
import re
import shutil
import socket
import time
import unicodedata
from urllib.parse import quote, unquote

import parts
from common import log

URL_MAX = 4000
PRIMARY_MAX = 16384
PRIMARY_KEEP = 1 << 20        # the selection the person made is kept whole up to this size
RESTORE_LIMIT = 5                       # s a copy that puts the selection back may take; then it is ended
READ_LIMIT = 2                          # s a wl-paste read may take: a busy machine can take over a second
RECENT_COPY = 120            # an address copied this long ago still counts
TAP_GAP = 0.05
FIREFOX = frozenset("""firefox Firefox org.mozilla.firefox firefox-esr firefox-developer-edition firefoxdeveloperedition
    firefox-nightly librewolf io.gitlab.librewolf-community zen zen-alpha app.zen_browser.zen floorp waterfox""".split())
CHROMIUM = frozenset("""chromium Chromium chromium-browser org.chromium.Chromium google-chrome Google-chrome
    google-chrome-beta google-chrome-unstable brave-browser Brave-browser brave-browser-beta brave-browser-nightly
    brave-origin microsoft-edge Microsoft-edge microsoft-edge-beta microsoft-edge-dev vivaldi-stable Vivaldi-stable
    helium""".split())
BROWSERS = FIREFOX | CHROMIUM
WL_COPY, WL_PASTE = shutil.which("wl-copy"), shutil.which("wl-paste")

TEXT = {
    "locked": "Unlock this computer first.",
    "no_route": "Can't reach your phone. Check that it's on and nearby.",
    "old": "Pocketside on your phone is out of date. Choose Reconnect.",
    "failed": "That didn't work. Try again.",
    "not_web": "That isn't a web address.",
    "user": "That address has a name or password in it, so it wasn't sent.",
    "long": "That address is too long.",
    "local": "That page lives only on this computer.",
    "copy_first": "Copy the page's address, then press again.",
    "selection_long": "That selection is too long. Select the address alone, then press again.",
    "full": "Leave full screen, then press again.",
    "keeps": "Couldn't read an address from the address bar. Copy the address, then press again.",
    "moved": "The window changed. Press again.",
    "no_window": "Couldn't tell which window is active. Press again.",
    "no_primary": "Couldn't read the page's address. Press again.",
}


# ---------- the rules, with nothing of the service in them

def _unseen(c):
    """A space, a control, a character that draws nothing or turns the reading direction: no address has one."""
    return unicodedata.category(c)[0] in "CZ"


def one_address(text):
    """Is the whole text one http(s) address, as far as its shape goes?"""
    return (isinstance(text, str) and re.match(r"https?://.", text, re.I) is not None
            and not any(map(_unseen, text)))


def check_address(text):
    """(address in ASCII for the phone, host, None), or (None, None, which of TEXT says why not)."""
    def no(why):
        return None, None, why
    if not isinstance(text, str):
        return no("not_web")
    s = text.strip()
    if len(s) > 2 * URL_MAX:
        return no("long")
    m = re.match(r"(https?)://", s, re.I)
    if not m or any(map(_unseen, s)):
        return no("not_web")
    scheme, rest = m[1].lower(), s[m.end():]
    end = next((i for i, c in enumerate(rest) if c in "?#"), len(rest))
    head, tail = rest[:end].replace("\\", "/"), rest[end:]      # a browser reads \ as / up to here
    authority, slash, path = head.partition("/")
    if "@" in authority:
        return no("user")
    if authority.startswith("["):
        m = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\](?::([0-9]{0,5}))?", authority)
        if not m:
            return no("not_web")
        try:
            ip = ipaddress.ip_address(m[1])
        except ValueError:
            return no("not_web")
        four = getattr(ip, "ipv4_mapped", None)
        if ip.is_loopback or ip.is_unspecified or four and four.is_loopback:
            return no("local")
        host, port = f"[{m[1].lower()}]", m[2]
    else:
        host, _, port = authority.partition(":")
        try:
            host = unquote(host, errors="strict")
            # as a browser does before it looks a name up: wide letters plain, other full stops, small letters.
            # lower(), not casefold(), and punycode, not the "idna" codec: those turn ß into ss, another site
            host = unicodedata.normalize("NFKC", host).replace("\u3002", ".").lower()
            if any(map(_unseen, host)):
                return no("not_web")
            host = ".".join(x if x.isascii() else "xn--" + x.encode("punycode").decode() for x in host.split("."))
        except UnicodeError:
            return no("not_web")
        if not re.fullmatch(r"[a-z0-9._-]+", host) or not host.strip("."):
            return no("not_web")
        name = host.rstrip(".")
        if name == "localhost" or name.endswith(".localhost"):
            return no("local")
        with contextlib.suppress(OSError):          # 127.1, 2130706433 and 0x7f.1 are this computer too
            if re.fullmatch(r"[0-9a-fx.]+", name):
                four = socket.inet_aton(name)
                if four[0] == 127 or four == bytes(4):
                    return no("local")
    if port and not (re.fullmatch("[0-9]{1,5}", port) and int(port) <= 65535):
        return no("not_web")
    # what is printable and safe stays as it is, %xx included; the rest goes as UTF-8 percent codes
    safe = "!#$%&'()*+,-./:;<=>?@[]^_`{|}~"
    url = f"{scheme}://{host}" + (f":{port}" if port else "") + quote(slash + path + tail, safe=safe)
    return (url, host, None) if len(url) <= URL_MAX else no("long")


def page_error(text):
    """Why a typed or piped address is refused, or None."""
    return check_address(text)[2]


def site(host):
    return host if len(host) <= 60 else "\u2026" + host[-59:]


# ---------- programs of this computer

async def run(program, *args, limit=5, most=65536):
    """A short program: what it printed, at most `most` bytes, or None when it failed or took too long. What it prints
    past `most` is not read: it is stopped there."""
    if not program:
        return None
    p = None
    try:
        p = await asyncio.create_subprocess_exec(program, *args, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                                 start_new_session=True)
        out = await asyncio.wait_for(read_capped(p.stdout, most), limit)
        if len(out) > most:
            p.kill()
            return out[:most].decode(errors="replace")
        code = await asyncio.wait_for(p.wait(), limit)
        return out.decode(errors="replace") if code == 0 else None
    except (OSError, asyncio.TimeoutError):
        return None
    finally:
        if p is not None and p.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                p.kill()
            await p.wait()


async def read_capped(stream, limit):
    """What the stream gives, read on until it is over the limit: the last read may go past it, by one read at most."""
    out = bytearray()
    while len(out) <= limit:
        chunk = await stream.read(65536)
        if not chunk:
            break
        out += chunk
    return bytes(out)


class Stop(Exception):
    """A press that ends with one sentence: the code in TEXT, or a sentence of the part that answered."""

    def __init__(self, why, text=None):
        super().__init__(why)
        self.why = why
        self.text = text


class Part(parts.Part):
    COMMANDS = ("page",)

    def __init__(self, svc):
        super().__init__(svc)
        self.task = None                # the press that runs
        self.failed = None              # (window, time) of the last press that found no address
        self.owed = None                # (the selection, as it was) while a press has emptied it

    def names(self):
        return ["page"] if "open-link" in self.svc.link.can["bridge"] else []

    def reading(self):
        """An address is being read from the browser now: nothing is pasted into it meanwhile."""
        return bool(self.task and not self.task.done())

    def files(self):
        return self.svc.part("files")

    def command(self, cmd, said):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.svc.link.connected():
            return False, TEXT["no_route"]
        if "open-link" not in self.svc.link.can["bridge"]:
            return False, TEXT["old"]
        if said is not None:
            bad = page_error(said)
            if bad == "local":
                got = self.svc.parts.send_local(said, False)
                if got is not None:
                    return got
                return False, TEXT["local"]
            if bad:
                return False, TEXT[bad]
        if not self.task or self.task.done():    # a second press while one runs does nothing
            self.task = self.svc.spawn(self.press(said))
        return True, ""

    async def press(self, said):
        try:
            await (self.send_page(said) if said is not None else self.page())
        except Stop as e:
            self.fail(e.why, e.text)
        except Exception as e:                  # never silence after a press
            log("page_failed", type(e).__name__)
            self.fail("failed")

    def fail(self, why, text=None):
        log("page_failed", why)
        self.svc.tell(text or TEXT[why], True)

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self.owed is not None:                # a press that ended before its selection was put back
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.put_back(self.owed[0]), 2 * RESTORE_LIMIT + 1)
            self.owed = None

    # ---------- the address of the page in front

    async def page(self):
        window = await self.window_or_wait()
        addr = window.get("address")                       # no window at all: {}, not a fault
        browser = window.get("class") in BROWSERS
        failed, self.failed = self.failed, None
        clip = getattr(self.files(), "clip", None)
        watching = bool(clip and clip.on)
        now = time.monotonic()
        if watching:
            copied, at = clip.last
        else:
            copied = await self.read_copy()                # the one read of the clipboard that this press makes
            at = now
            if not (failed and failed[0] == addr and now - failed[1] <= RECENT_COPY and copied is not None):
                copied = None                              # the second press in the window takes what is copied
        fresh = copied is not None and now - at <= RECENT_COPY and one_address(copied.strip())
        if not browser:
            if not fresh:
                self.failed = (addr, now)
                raise Stop("copy_first")
            return await self.send_page(copied)
        # a copy made since a press failed in this window: with the switch on it is the newest address, so it goes first;
        # with the switch off the page in front comes first, and the copy only when that press finds no address either
        since = bool(fresh and failed and failed[0] == addr and at > failed[1])
        if watching and since:
            return await self.send_page(copied)
        try:
            found = await self.read_address(window)
        except Stop:
            if since and not watching:
                return await self.send_page(copied)
            self.failed = (addr, time.monotonic())
            raise
        await self.send_page(found, front=True)

    async def read_copy(self):
        """What is copied now, read once for this press. A copy marked as a password's is never read."""
        kinds = await run(WL_PASTE, "--list-types", limit=READ_LIMIT)
        if not kinds or "x-kde-passwordManagerHint" in kinds:
            return None
        return await run(WL_PASTE, "--no-newline", "--type", "text/plain", limit=READ_LIMIT, most=PRIMARY_MAX)

    async def window_or_wait(self):
        """From the menu there is no window for a moment: wait until it is back, 1 s at most."""
        end = time.monotonic() + 1
        while True:
            w = await self.active()
            if w or time.monotonic() >= end:
                break
            await asyncio.sleep(0.05)
        if w is None:
            raise Stop("no_window")
        return w

    async def active(self):
        """The active window: {} for none, None when Hyprland did not say."""
        out = await self.svc.hypr("activewindow", "-j")
        try:
            w = json.loads(out)
            if not w:
                return {}
            if re.fullmatch("0x[0-9a-f]{1,16}", w["address"]) and isinstance(w["class"], str):
                return w
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
        return None

    @staticmethod
    def full_screen(window):
        """Real full screen (bit 2), Hyprland's or what the program was told. Maximized (1) keeps the address bar."""
        return any(v is True or type(v) is int and v & 2
                   for v in (window.get("fullscreen"), window.get("fullscreenClient")))

    async def still(self, window):
        w = await self.active()
        return bool(w) and w["address"] == window["address"] and self.svc.locked() is False

    async def send_key(self, window, mods, key, state):
        # Hyprland 0.57 takes a window here ("address:0x..."), and sends exactly these modifiers, so that Super
        # and Ctrl still held by the user's fingers do not join in. A window that is gone is an error, and
        # nothing is sent elsewhere.
        said = await self.svc.hypr("dispatch", f'hl.dsp.send_key_state({{ mods = "{mods}", key = "{key}", '
                                   f'state = "{state}", window = "address:{window["address"]}" }})')
        return said is not None and said.strip() == "ok"

    async def tap(self, window, mods, key):
        """Down, 50 ms, up, as Omarchy sends its own; only while the window is the active one."""
        if not await self.still(window):
            raise Stop("moved")
        try:
            sent = await self.send_key(window, mods, key, "down")
            await asyncio.sleep(TAP_GAP)
        finally:
            await asyncio.shield(self.send_key(window, mods, key, "up"))     # never a key left down
        if not sent:
            raise Stop("moved")

    async def primary(self):
        """What the selection holds now, or None."""
        return await run(WL_PASTE, "--primary", "--no-newline", "--type", "text", limit=READ_LIMIT, most=PRIMARY_MAX)

    async def selection(self):
        """The selection the person made, whole up to PRIMARY_KEEP; None when nothing is selected. A selection that is too big,
        that is not text, or that takes too long to read stops the press before any key is sent, and nothing is emptied
        """
        if not WL_PASTE:
            return None
        p = None
        try:
            p = await asyncio.create_subprocess_exec(WL_PASTE, "--primary", "--no-newline", "--type", "text",
                                                     stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                     stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            out = await asyncio.wait_for(read_capped(p.stdout, PRIMARY_KEEP), READ_LIMIT)
            if len(out) > PRIMARY_KEEP:
                raise Stop("selection_long")
            code = await asyncio.wait_for(p.wait(), READ_LIMIT)
        except (OSError, asyncio.TimeoutError):
            raise Stop("copy_first")
        finally:
            if p is not None and p.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    p.kill()
                await p.wait()
        if code == 0:
            return out or None                              # the bytes as they are: a restore puts them back
        if await run(WL_PASTE, "--primary", "--list-types", limit=READ_LIMIT):
            raise Stop("copy_first")                        # something is selected, and it is not text
        return None

    async def empty_primary(self):
        """Empties the selection, and checks that it is empty: what lies there could pass for the page. This is the
        only place that clears anything, and only the selection."""
        if not WL_COPY or await run(WL_COPY, "--primary", "--clear", limit=5) is None:
            return False
        return not await self.primary()

    async def put_back(self, before):
        """The selection as it was before the press: its bytes, or emptied again when nothing was selected. A copy that
        fails is made once more; a copy that runs out of time is ended, so that it cannot copy later over a newer
        selection. Failed twice: one line in the log, no pop-up."""
        for _ in range(2):
            if await self.restore_once(before):
                return
        log("page_failed", "restore")

    async def restore_once(self, before):
        """One copy of the selection back, or the emptying of it when nothing was selected. True when it worked."""
        if before is None:
            return await self.empty_primary()
        if not WL_COPY:
            return False
        p = None
        try:
            p = await asyncio.create_subprocess_exec(WL_COPY, "--primary", "--type", "text/plain;charset=utf-8",
                                                     stdin=asyncio.subprocess.PIPE,
                                                     stdout=asyncio.subprocess.DEVNULL,
                                                     stderr=asyncio.subprocess.DEVNULL)
            data = before.encode("utf-8") if isinstance(before, str) else before
            await asyncio.wait_for(p.communicate(data), RESTORE_LIMIT)
            return p.returncode == 0
        except (OSError, asyncio.TimeoutError):
            return False
        finally:
            if p is not None and p.returncode is None:      # out of time, or cancelled: it must not copy later
                with contextlib.suppress(ProcessLookupError):
                    p.kill()
                await p.wait()

    async def read_address(self, window):
        """The address out of the browser by way of the selection. The selection is emptied first, so that what is
        found is what the keys selected now: also on a second press, and when that very address was selected before.
        Afterwards the selection is put back as it was, or emptied again when nothing was selected."""
        if self.full_screen(window):
            raise Stop("full")
        before = await self.selection()                      # stops before any key when too big, not text or slow
        found = None
        try:
            if not await self.empty_primary():
                raise Stop("no_primary")
            self.owed = (before,)                            # put back when the press ends, however it ends
            await self.tap(window, "CTRL", "L")
            await asyncio.sleep(0.15)
            await self.tap(window, "", "Home")
            await asyncio.sleep(0.1)
            await self.tap(window, "SHIFT", "End")
            end = time.monotonic() + 1.2
            while True:
                found = await self.primary()
                if one_address(found) or time.monotonic() >= end:
                    break
                await asyncio.sleep(0.05)
            if not one_address(found):
                await self.tap(window, "", "End")       # the page had the keys: the caret back, and nothing more
                raise Stop("keeps")
            if not await self.still(window):
                raise Stop("moved")                     # what was selected may be another window's
            with contextlib.suppress(Stop):             # the address is read: a window changed now costs nothing
                await asyncio.sleep(0.3)
                await self.tap(window, "", "Escape")
                if window["class"] in FIREFOX:
                    await asyncio.sleep(0.2)
                    await self.tap(window, "", "Escape")
            return found
        finally:
            await asyncio.shield(self.put_back(before))
            self.owed = None

    # ---------- the phone's browser

    async def send_page(self, text, front=False):
        url, host, bad = check_address(text)
        if bad == "local":
            got = self.svc.parts.send_local(text, front)
            if got is None:
                raise Stop("local")
            ok, sentence = got
            if not ok:
                raise Stop("local", sentence)
            if sentence:
                self.svc.tell(sentence, True)
            return
        if bad:
            raise Stop(bad)
        await self.leave_screen()
        if self.svc.locked() is not False:
            raise Stop("locked")
        m = await self.svc.link.request("open-link", limit=20, url=url, wake=not self.screen_open())
        if m is None:
            raise Stop("no_route")
        if m.get("ok") is not True:
            raise Stop("failed")
        if m.get("locked") is True:
            self.svc.tell("Unlock your phone to see it.", True)
        else:
            self.svc.tell(f"{site(host)} is open on your phone.", True)

    def screen_open(self):
        """Whether the phone's window is open now: the phone then needs no wake-up."""
        screen = self.svc.part("screen")
        if screen is None:
            return False
        return (screen.state().get("screen") or {}).get("state") == "open"

    async def leave_screen(self):
        """The phone's own window goes dark before a page opens there, when the screen part can do that."""
        screen = self.svc.part("screen")
        leave = getattr(screen, "leave_app", None)
        if leave is not None:
            await leave()
