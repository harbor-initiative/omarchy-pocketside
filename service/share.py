# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Share to this computer: what the phone's Share menu gives to Pocketside arrives here as text, a link, pictures or
files. The app offers (`share`), this side takes one ticket at a time, and each item comes on a data stream of its
own. A file is saved by itself when `save` is on, else it waits for the user's answer in the held folder; a text is
copied by itself when `clipboard` is on, else it waits; a link opens by itself when `links` is on and it is https
with a plain name, else it waits. All of it is hostile: names, types, sizes, addresses. None of it is logged.
"""
import asyncio
import collections
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import time
import unicodedata
from urllib.parse import unquote

import common
import files
import parts
from common import log

MAX_ITEM, TEXT_MAX, MAX_COUNT, PIECE = 2 << 30, 102_400, 20, 65536
HOUR_FILES, HOUR_BYTES, HOUR_TEXTS = 100, 8 << 30, 100
SPARE = 1 << 30                  # free space kept when a share is received: many files, so more than a save keeps
CHECK_EVERY = 64 << 20           # how often the free space is looked at again while a file grows
TICKET_LIFE, STALL, LINGER = 30, 30, 5
COMES = 12                       # s from the phone's "ok" to its stream; it gives a share up after 15 of silence
WHOLE = 6 * 3600                 # the longest one item may take, however it trickles
OPEN_GAP, COPY_GAP = 30, 10      # seconds between two things done here without a press
SEEN = 20                        # share ids remembered, so that the same one again is not saved twice
ADDRESS_MAX, AUTO_MAX = 8000, 4000
CLIP_PICTURE = files.CLIP_PICTURE  # a larger picture is saved and not copied
SLOW_AFTER, SLOW_BYTES = 300, 64 << 10   # a stream with less than SLOW_BYTES in any SLOW_AFTER s is cut

ID = re.compile(r"[0-9a-fA-F]{32}")
MIME = re.compile(r"[A-Za-z0-9.+-]{1,100}/[A-Za-z0-9.+-]{1,100}")
START = re.compile(r"https?://(?=[^/\\?#])", re.I | re.ASCII)
LOCAL = ("local", "lan", "internal", "home.arpa", "ts.net", "localhost")


# ---------- the rules, with nothing of the service in them

def _outside(c):
    """Space, control, invisible and unassigned characters: none belongs in an address."""
    return c.isspace() or unicodedata.category(c)[0] in "CZ"


def _host(url):
    """The host a browser goes to: it reads \\ as /, ends this part at / ? #, and drops all up to the last @."""
    rest = url.replace("\\", "/").partition("//")[2]
    host = re.split(r"[/?#]", rest, maxsplit=1)[0].rpartition("@")[2]
    return host.partition("]")[0] + "]" if host.startswith("[") else host.partition(":")[0]


def site_name(url):
    """The site, for a pop-up, and honest about lookalikes: letters of another alphabet show as punycode."""
    host = unquote(_host(url))
    # what a browser does before it looks a name up: wide letters made plain, other full stops, invisibles out
    host = unicodedata.normalize("NFKC", host).replace("\u3002", ".").lower()
    # no real name is longer than 253, and punycode of thousands of letters would hold up everything else
    host = "".join(c for c in host if unicodedata.category(c) != "Cf")[-253:]
    host = ".".join(x if x.isascii() else "xn--" + x.encode("punycode", "replace").decode() for x in host.split("."))
    name = re.sub(r"[^a-z0-9._:\[\]-]", "?", host).rstrip(".")
    # a long one keeps its end: that is who it belongs to
    return name if len(name) <= 60 else "\u2026" + name[-59:]


def address(text):
    """The web address that the whole text is, or None."""
    s = text.strip()
    return s if len(s) <= ADDRESS_MAX and START.match(s) and not any(map(_outside, s)) and site_name(s) else None


def opens_by_itself(url):
    """https only, no user name, no backslash or control character, a name with a dot in ASCII or punycode that is
    no IP address in any spelling and not a local one."""
    if not isinstance(url, str) or len(url) > AUTO_MAX or "\\" in url or any(map(_outside, url)):
        return False
    m = re.match(r"https://([A-Za-z0-9._-]+)(?::([0-9]{1,5}))?(?=[/?#]|\Z)", url, re.I | re.ASCII)
    if not m or int(m[2] or 0) > 65535:
        return False
    host = m[1].lower().removesuffix(".")
    labels = host.split(".")
    return (len(host) <= 253 and len(labels) > 1 and all(0 < len(x) <= 63 for x in labels)
            # every spelling of an IP address ends in a number (127.1, 2130706433, 0x7f.0x1)
            and re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}", labels[-1]) is not None
            and not any(host == x or host.endswith("." + x) for x in LOCAL))


def preview(text):
    """The first of a text, for a pop-up: 80 characters, plain."""
    return files.plain(text, 80)


def kept_name(raw):
    """A name for a shared file that keeps its ending: no path, no hidden name, no direction characters."""
    return files.safe_name(raw)


class No(Exception):
    """An item that is not taken: the code that goes back to the phone."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def room(folder, more):
    if shutil.disk_usage(folder).free < SPARE + more:
        raise No("no_space")


class Job:
    def __init__(self, sid, kind, count, seen):
        self.id, self.kind, self.count = sid, kind, count
        self.seen = seen                 # what is remembered of this id, also over a lost link
        self.done = seen["done"]         # item number -> the checksum of what was taken
        self.saved = []                  # (path, type) of the files saved, not yet told
        self.missed = 0                  # tickets that brought no stream
        self.over = False                # nothing more will be taken for it
        self.task = None


class Part(parts.Part):
    COMMANDS = ("share",)

    def __init__(self, svc):
        super().__init__(svc)
        self.job = None
        self.seen = collections.OrderedDict()            # share id -> what came of it (see Job)
        self.spent = collections.deque()                 # [when, kind, bytes] of each item of the last hour
        self.opened = self.copied = float("-inf")
        self.opens = collections.deque()                 # when the links opened by themselves, the last hour
        self.links_said = float("-inf")                  # when the person was last told that links wait
        self.stopping = False

    def files(self):
        return self.svc.part("files")

    # ---------- what the service calls

    def message(self, side, m):
        if side != "app" or m.get("type") != "share" or "share" not in self.svc.link.can["app"]:
            return
        sid, kind, count = m.get("id"), m.get("kind"), m.get("count")
        if not (isinstance(sid, str) and ID.fullmatch(sid)):
            log("share_refused", "no_id")
            return
        if self.job and not self.job.over and not self.job.task.done():
            if sid != self.job.id:       # the phone queues them itself: a second one is not waited for in silence
                self.refuse(sid, "failed")
            return
        if self.files() is None:
            return self.refuse(sid, "failed")
        if kind not in ("text", "files") or type(count) is not int or count < 1:
            return self.refuse(sid, "failed")
        if count > MAX_COUNT:
            return self.refuse(sid, "limit")
        seen = self.seen.pop(sid, None) or {"done": {}, "unheard": None}
        self.seen[sid] = seen
        while len(self.seen) > SEEN:
            self.seen.popitem(last=False)
        self.job = Job(sid, kind, count, seen)
        self.job.task = self.svc.spawn(self.run(self.job))

    def disconnected(self, side):
        if side == "app" and self.job and not self.job.over:
            self.job.over = True         # at once: the app may be back and offer it again before the task has ended
            self.job.task.cancel()
            log("share_gone")

    def busy(self):
        return bool(self.job and not self.job.over)

    def hold(self):
        return "A share is still coming in. Wait for it to finish." if self.busy() else None

    def command(self, cmd, said):
        match cmd:
            case ["share", "folder", n] if re.fullmatch("[0-9]{1,9}", n):
                if self.svc.locked() is not False:
                    return False, files.TEXT["locked"]
                return self.files().show_folder(int(n))
        return super().command(cmd, said)

    async def stop(self):
        self.stopping = True
        if self.job and self.job.task and not self.job.task.done():
            self.job.task.cancel()
            await asyncio.gather(self.job.task, return_exceptions=True)

    # ---------- one share

    def refuse(self, sid, why):
        """Tells the phone that this share is refused, with its reason."""
        log("share_refused", why)
        app = self.svc.part("alerting")
        if app is not None:
            self.svc.spawn(app.ask("share-no", share=sid, why=why))

    def used(self):
        """(files, texts, bytes of files) in the last hour."""
        while self.spent and self.spent[0][0] <= time.monotonic() - 3600:
            self.spent.popleft()
        of = [r for r in self.spent if r[1] == "files"]
        return len(of), len(self.spent) - len(of), sum(r[2] for r in of)

    def full(self, kind):
        n, texts, size = self.used()
        return (n >= HOUR_FILES or size >= HOUR_BYTES) if kind == "files" else texts >= HOUR_TEXTS

    async def run(self, job):
        # Offered again after a lost link: what is here is not asked for, except the one whose "ok" may not have
        # reached the phone (nothing came after it). Its checksum keeps it from being saved twice.
        todo = [n for n in range(1, job.count + 1) if n not in job.done or n == job.seen["unheard"]] or [job.count]
        started, good, missed = time.monotonic(), 0, 0
        try:
            for n in todo:
                if self.full(job.kind):
                    return self.refuse(job.id, "limit")
                stream = await self.ask_for(job, n)
                if not stream:
                    log("share_missed")
                    missed += 1
                    job.missed = missed
                    app = self.svc.part("alerting")
                    if missed > 1 or app is None or not app.connected():
                        return
                    continue
                code = await self.item(job, n, *stream, last=n == todo[-1])
                if code is None:
                    good += 1
                elif code in ("limit", "no_space"):
                    return self.refuse(job.id, "limit" if code == "limit" else "space")
        finally:
            job.over = True
            log("share_done", good, len(todo), job.kind, int((time.monotonic() - started) * 1000))
            if not self.stopping:
                self.announce(job)

    async def ask_for(self, job, n):
        """One ticket: (reader, writer) of the stream that came on it, or None."""
        app = self.svc.part("alerting")
        if app is None:
            return None
        ticket, came = self.svc.link.ticket("app", TICKET_LIFE)
        answer = self.svc.spawn(app.ask("share-go", limit=TICKET_LIFE, share=job.id, n=n, ticket=ticket))
        taken = False
        try:
            await asyncio.wait({came, answer}, return_when=asyncio.FIRST_COMPLETED)
            if not came.done():
                m = answer.result()
                if not (isinstance(m, dict) and m.get("ok") is True):
                    return None
                await asyncio.wait({came}, timeout=COMES)   # it dials at once
            if not came.done() or came.cancelled():
                return None
            taken = True
            return came.result()
        finally:
            answer.cancel()
            if not taken:                                   # a stream that still comes is closed
                came.add_done_callback(lambda f: f.cancelled() or f.result()[1].transport.abort())

    async def item(self, job, n, reader, writer, last):
        """Take one item and answer for it. Returns None, or why it was not taken."""
        take = self.a_text if job.kind == "text" else self.a_file
        allowed = HOUR_BYTES - self.used()[2]
        row = [time.monotonic(), job.kind, 0]
        self.spent.append(row)
        self.svc.link.data.add(writer)
        job.seen["unheard"] = None              # the phone went on, so it heard what came before
        code, answered = None, False
        try:
            try:
                async with asyncio.timeout(WHOLE):
                    if self.files().full() and not (job.kind == "files" and self.svc.option("save")):
                        raise No("limit")               # the list is full: refused before anything is taken
                    await take(job, n, reader, row, allowed)
            except No as e:
                code = e.code
            except (OSError, EOFError, TimeoutError):
                code = "cut"
            except (ValueError, RecursionError):
                code = "failed"
            if code:
                log("share_item", code)
            else:
                job.seen["unheard"] = n
            job.over = job.over or last          # before the answer: the next share may follow it at once
            with contextlib.suppress(OSError, TimeoutError):
                writer.write(json.dumps({"ok": False, "error": code} if code else {"ok": True}).encode() + b"\n")
                await asyncio.wait_for(writer.drain(), STALL)
                if code and code != "cut":       # still being sent: closing now could lose the answer to a reset
                    async with asyncio.timeout(LINGER):
                        while await reader.read(PIECE):
                            pass
            writer.close()
            answered = True
            return code
        finally:
            self.svc.link.data.discard(writer)
            if not answered:
                writer.transport.abort()

    async def head(self, reader):
        line = await asyncio.wait_for(reader.readline(), STALL)
        if not line.endswith(b"\n"):
            raise No("cut")
        d = json.loads(line)
        if not isinstance(d, dict):
            raise No("failed")
        mime, size = d.get("mime"), d.get("size")
        return (d.get("name"),
                mime.lower() if isinstance(mime, str) and MIME.fullmatch(mime) else "application/octet-stream",
                size if type(size) is int and size > 0 else 0)          # a hint only: never trusted

    async def pieces(self, reader, row, limit, allowed, put):
        """The pieces to `put`, counted as they come: the checksum of them all, and their bytes. A stream that brings less
        than SLOW_BYTES in any SLOW_AFTER seconds is cut."""
        total, sha, mark, mark_total = 0, hashlib.sha256(), time.monotonic(), 0
        while length := int.from_bytes(await asyncio.wait_for(reader.readexactly(4), STALL), "big"):
            if length > PIECE:
                raise No("failed")
            if total + length > limit:
                raise No("too_big")
            if total + length > allowed:
                raise No("limit")
            while length:
                piece = await asyncio.wait_for(reader.read(length), STALL)
                if not piece:
                    raise No("cut")
                sha.update(piece)
                put(piece, total)
                total += len(piece)
                row[2] += len(piece)
                length -= len(piece)
                if time.monotonic() - mark > SLOW_AFTER:
                    if total - mark_total < SLOW_BYTES:
                        raise No("cut")
                    mark, mark_total = time.monotonic(), total
        if await asyncio.wait_for(reader.readexactly(32), STALL) != sha.digest():
            raise No("checksum")
        return sha.digest(), total

    async def a_file(self, job, n, reader, row, allowed):
        name, mime, size = await self.head(reader)
        if size > MAX_ITEM:
            raise No("too_big")
        store = self.files()
        saving = self.svc.option("save")
        if not saving:
            # the announced size is refused early; what really arrives counts too, against the same cap
            if store.held_count() >= files.HELD_FILES or store.held_bytes() + size > files.HELD_BYTES:
                raise No("limit")
            allowed = min(allowed, files.HELD_BYTES - store.held_bytes())
        folder = await self.saved_folder(mime) if saving else self.held_folder()
        # files.py removes what bears such a name when the service starts, should this one not end properly
        part = folder / f".pocketside-{secrets.token_hex(16)}.part"
        try:
            try:
                room(folder, size)
                f = os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                              "wb", buffering=0)
            except OSError as e:
                raise No(self.code(e))

            def put(piece, at):
                try:
                    view = memoryview(piece)
                    while view:
                        view = view[f.write(view):]
                    if at // CHECK_EVERY != (at + len(piece)) // CHECK_EVERY:
                        room(folder, 0)
                except OSError as e:
                    raise No(self.code(e))

            with f:
                digest, total = await self.pieces(reader, row, MAX_ITEM, allowed, put)
            if job.done.get(n) != digest:                       # not the one we already have
                if saving:
                    try:
                        target = files.place(part, folder, kept_name(name))
                    except OSError as e:
                        raise No(self.code(e))
                    except files.Fail:
                        raise No("failed")
                    job.saved.append((target, mime))
                else:
                    if store.full():
                        raise No("limit")                       # refused; nothing that waits is pushed out
                    target = store.held / f"{secrets.token_hex(16)}.held"
                    # the index names the file before it is moved in: a crash in between leaves no orphan
                    number = store.keep("file", value=target, name=kept_name(name), size=total, mime=mime, show=False)
                    if number is None:
                        raise No("limit")
                    try:
                        os.replace(part, target)
                    except OSError as e:
                        store.drop(number)
                        raise No(self.code(e))
                    store.shown(number)
                job.done[n] = digest
        finally:
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)

    @staticmethod
    def code(e):
        return "no_space" if files.disk(e) == "no_space_here" else "failed"

    def held_folder(self):
        """The held folder, made private; it holds files of the user's shares until the answer."""
        try:
            common.private_dir(self.files().held)
        except OSError as e:
            raise No(self.code(e))
        return self.files().held

    async def saved_folder(self, mime):
        """The folder a saved file goes to, made here; a folder that is a link is refused."""
        kind = "image" if mime.startswith("image/") else "file"
        try:
            return files.safe_folder(await files.folder_for(self.svc, kind))
        except OSError as e:
            raise No("no_space" if files.disk(e) == "no_space_here" else "failed")
        except files.Fail:
            raise No("failed")

    async def a_text(self, job, n, reader, row, allowed):
        _, _, size = await self.head(reader)
        if size > TEXT_MAX:
            raise No("too_big")
        got = bytearray()
        digest, _ = await self.pieces(reader, row, TEXT_MAX, TEXT_MAX, lambda piece, at: got.extend(piece))
        text = got.decode()
        if not text.strip():
            raise No("failed")
        if job.done.get(n) != digest:
            if not self.arrived(text):
                raise No("limit")                               # the list is full: refused
            job.done[n] = digest

    # ---------- what is done with it

    def arrived(self, text):
        """A text, or a link, that came from the phone: copied or opened by itself when its switch is on and the
        computer is unlocked, else it waits for the user's answer. False when it could not be kept (the list is full)."""
        url = address(text)
        unlocked = self.svc.locked() is False
        if url is None:
            if self.svc.option("clipboard") and unlocked and time.monotonic() - self.copied >= COPY_GAP:
                self.copied = time.monotonic()
                self.svc.spawn(self.copy_new(text))
                return True
            return self.files().keep("text", value=text, name=preview(text), size=len(text.encode())) is not None
        if self.svc.option("links") and unlocked and opens_by_itself(url) and self.links_open_now():
            self.opened = time.monotonic()
            self.opens.append(self.opened)
            self.svc.spawn(self.open_by_itself(url))
            return True
        # a link that waits: its card names the site, honest about lookalikes
        return self.files().keep("link", value=url, name=site_name(url), size=len(url)) is not None

    def links_open_now(self):
        """A link may open by itself now: the gap since the last one has passed, and fewer than LINKS_HOUR opened in the
        last hour. When the hour is full, the person is told once, and the link waits for a click."""
        now = time.monotonic()
        while self.opens and self.opens[0] <= now - 3600:
            self.opens.popleft()
        if now - self.opened < OPEN_GAP:
            return False
        if len(self.opens) >= files.LINKS_HOUR:
            if now - self.links_said >= 3600:
                self.links_said = now
                self.files().tell(files.TEXT["links_held"], True)
            return False
        return True

    async def copy_new(self, text):
        if await self.files().clip.give(text):
            # while the shell is quiet, no word of what was shared: the text stays off the screen
            quiet = self.svc.loud() is not None
            self.files().tell("Copied." if quiet else f"Copied: {preview(text)}", True)
        elif self.files().keep("text", value=text, name=preview(text), size=len(text.encode())) is None:
            self.files().tell(files.TEXT["limit"], True)              # said, when the list is full

    async def open_by_itself(self, url):
        if await files.launch(files.BROWSER, files.for_browser(url)):
            self.files().tell(f"Opened {site_name(url)}.", True)
        else:
            self.files().keep("link", value=url, name=site_name(url), size=len(url))

    def announce(self, job):
        """After a share: what it saved is told once, with a button to show its folder, and what did not arrive is said."""
        saved, job.saved = job.saved, []
        if (not saved and not job.missed) or self.files() is None:
            return
        self.svc.spawn(self.tell_saved(saved, job.missed, job.count))

    async def tell_saved(self, saved, missed, count):
        f_part = self.files()
        if not saved:
            f_part.tell(f"{missed} of {count} files did not arrive.", True)
            return
        last, mime = saved[-1]
        text = ("Saved in your From phone folder." if len(saved) == 1
                else f"{len(saved)} files saved in your From phone folder.")
        if missed:
            text += f" {missed} of {count} files did not arrive."
        opens = len(saved) == 1 and files.openable(last, mime) and await files.harmless(last)
        n = f_part.keep("saved", value=last, name=last.name, show=False, mime=mime, opens=opens)
        if n is None:                                                    # the list is full: said, not listed
            f_part.tell(text, True)
            return
        buttons = [{"label": "Show in folder", "cmd": ["share", "folder", str(n)]}]
        if opens:
            buttons.append({"label": "Open", "cmd": ["ask", "open", str(n)]})
        f_part.popup(f"share:{n}", text, buttons, True)          # arrived just now: loud
        if (count == 1 and mime.startswith("image/") and files.MIME.fullmatch(mime)
                and self.svc.locked() is False and self.svc.option("clipboard")):
            with contextlib.suppress(OSError):
                if last.stat().st_size <= CLIP_PICTURE:
                    self.svc.spawn(f_part.clip.copy_file(last, mime))
