# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Files and photos from and to the phone, the clipboard both ways, and what waits for an answer (held files, texts
and links that share.py offers). Everything from the phone is data: names are reduced to one name, sizes and counts
have limits, and nothing from it is ever run or opened by its content. Bytes move in small blocks, each file is
checked by its SHA-256 before it gets its name, and a file that did not arrive whole leaves nothing behind.
"""
import asyncio
import base64
import collections
import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import time
import unicodedata
from pathlib import Path

import bus
import common
import parts
from common import log

BLOCK = 65536
SPARE = 64 << 20                         # free space kept when a save writes one file (share.SPARE keeps more)
MAX_SEND, MAX_GET, MAX_QUEUE = 4 << 30, 2 << 30, 500
SHOWN, MAX_ENTRIES, MAX_THUMB = 8, 40, 200_000
FOUND, MAX_TOTAL, WORD_MOST, FIND_LIMIT = 24, 1000, 60, 15
PHOTO_NAME = re.compile(r"[a-z]{2,12}")
CLIP_MAX = 102_400
CLIP_PICTURE = 64 << 20           # a larger picture is saved and not copied
OPEN_LIMIT, STALL, LIST_LIMIT, ANSWER_LIMIT = 15, 30, 10, 120
WHOLE_LIMIT = 6 * 3600                   # the longest one file may take
CLIP_LIMIT = 10
THUMBS_IDLE = 600                        # the list and its previews go this long after the panel last asked
PUBLISH_EVERY = 0.5
ECHO_LIFE = 3.0
WAIT = 600                               # s a held file, a text or a link waits for its answer
WAITING_MAX = 40                         # answers that may wait at once
HELD_FILES, HELD_BYTES = 20, 1 << 30     # held files at once, and their bytes
HELD_NAME = re.compile(r"[0-9a-f]{32}\.held")
RECENT_COPY, RECENT_PHOTO = 120, 600     # s: a copy an address is read from; a photo that is pasted
FROM_PHONE = "From phone"

CHOOSER = shutil.which("omarchy-file-select") or "/usr/share/omarchy/bin/omarchy-file-select"
WL_COPY, WL_PASTE = shutil.which("wl-copy"), shutil.which("wl-paste")
OPENER = shutil.which("xdg-open")
# Omarchy's own way to the default browser: it also brings its window forward
BROWSER = shutil.which("omarchy-launch-browser") or "/usr/share/omarchy/bin/omarchy-launch-browser"
if not os.access(BROWSER, os.X_OK):
    BROWSER = OPENER

ITEM = re.compile(r"(img|doc):[0-9]{1,18}")
MIME = re.compile(r"image/[A-Za-z0-9.+-]{1,64}|application/pdf")          # it goes to wl-copy as an argument
LEFTOVER = re.compile(r"\.pocketside-[0-9a-f]{32}\.part")
OPTION_FILE = re.compile(r"[0-9a-f]{16}")                              # put into an option folder: its own file key

# sh runs this fixed text for `wl-paste --watch`: the shell is needed for the cases below. What is copied reaches
# it on standard input only, never as an argument. wl-paste marks a sensitive copy itself (CLIPBOARD_STATE=sensitive,
# checked on a hidden Hyprland); the hook also asks for the types, for a password manager's mark, and a copy of files
# (text/uri-list) is not text.
# "Open" for a saved file needs its type, its ending and its content to be harmless: an SVG can carry script, and
# xdg-open here goes by the content.
OPEN_TYPES = re.compile(r"(image|video|audio)/(?!svg)[a-z0-9.+-]+|application/pdf|text/plain")
CONTENTS = re.compile(r"(?!audio/x-(mpegurl|scpls)$)(" + OPEN_TYPES.pattern + r"|text/csv|application/ogg)")
OPEN_ENDINGS = frozenset(""".jpg .jpeg .png .gif .webp .bmp .heic .heif .avif .tif .tiff .dng .pdf .txt .md .csv .log
    .mp4 .m4v .mkv .webm .mov .3gp .avi .mp3 .m4a .aac .ogg .oga .opus .flac .wav .amr""".split())
FILE_TOOL = shutil.which("file")
LINKS_HOUR = 5                           # links an hour that open by themselves; the rest wait for a click

HOOK = """s=$CLIPBOARD_STATE
if [ "$s" = data ]; then
  case $("$0" --list-types 2>/dev/null) in
    *x-kde-passwordManagerHint*) s=sensitive ;;
    *text/uri-list*) s=other ;;
  esac
fi
if [ "$s" = data ]; then printf 'data '; head -c %d | base64 -w0; echo; else echo "$s"; fi
""" % (CLIP_MAX + 1)

TYPES = {"image/jpeg": (".jpg", ".jpeg"), "image/png": (".png",), "image/gif": (".gif",),
         "image/webp": (".webp",), "image/bmp": (".bmp",), "image/heic": (".heic",), "image/heif": (".heif",),
         "image/avif": (".avif",), "image/tiff": (".tif", ".tiff"), "image/x-adobe-dng": (".dng",),
         "image/svg+xml": (".svg",), "application/pdf": (".pdf",)}
OTHER_PICTURES = (".srw", ".arw", ".cr2", ".nef", ".raw", ".jxl", ".ico")

TEXT = {
    "no_route": "Can't reach your phone. Check that it's on and nearby.",
    "no_space": "Your phone is out of space.",
    "no_space_here": "This computer is out of space.",
    "cut": "A transfer was cut off. Try again.",
    "checksum": "That file didn't arrive complete. Nothing was saved. Try again.",
    "changed": "That file changed while it was being sent. Nothing was saved. Try again.",
    "unreadable": "That file can't be read.",
    "too_big": "That file is too large to send this way.",
    "limit": "Too many shares are waiting. Answer one first: Save or No.",
    "not_found": "That picture is no longer on your phone.",
    "not_listed": "That picture is no longer listed. Open the panel again.",
    "convert_failed": "Your phone couldn't turn that picture into a JPEG.",
    "busy": "Your phone is busy with other files. Try again in a moment.",
    "unknown_verb": "Pocketside on your phone is out of date. Choose Reconnect.",
    "failed": "That didn't work. Try again.",
    "list_failed": "Couldn't get the newest photos from your phone.",
    "find_failed": "Couldn't search your phone's photos. Try again.",
    "bad_word": "Type one or two words, like receipt.",
    "folder": "Folders can't be sent. Pick the files inside.",
    "not_a_file": "Only files can be sent.",
    "missing": "That file isn't there any more.",
    "too_many": "That's too many files at once. Send up to 500.",
    "chooser": "The file chooser didn't open. Try again.",
    "locked": "Unlock this computer first.",
    "photos_off": "Photos from your phone are off. Turn them on in Pocketside's options first.",
    "no_photo": "There's no photo on your phone yet.",
    "stopped": "Cancelled.",                                     # by the user: nobody says it, see `bring`
    "command": "That command wasn't understood.",
    "gone": "That's no longer here. Share it again.",
    "saved_here": "Saved in your From phone folder.",
    "copy_failed": "That couldn't be copied. Try again.",
    "open_failed": "That didn't open. Try again.",
    "folder_failed": "The folder didn't open. Try again.",
    "write_failed": "Couldn't write to your From phone folder. Check that it is writable.",
    "folder_gone": "The From phone folder is not there. Check that its drive is connected.",
    "queue_full": "Busy, try again in a moment.",
    "clip_long": "That copy is too long to send to your phone.",
    "picture_big": "That picture is too big to copy; it is saved in your From phone folder.",
    "links_held": "More links from your phone wait for a click. Five opened in the last hour.",
    "local": "That page lives only on this computer.",
}
# what a transfer says for each way it can go wrong; nothing further will arrive, so the rest of a batch is dropped
STOPS = {"no_route", "cut", "no_space", "unknown_verb"}


def photos_of(state, items=(), error=None):
    """The key `photos`: the newest pictures the phone lists, or why it could not list them."""
    return {"state": state, "items": list(items), "error": error}


class Fail(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code if code in TEXT else "failed"


def answered(m):
    """The code of an answer that was not ok."""
    if not isinstance(m, dict):
        return "cut"
    e = m.get("error")
    return e if isinstance(e, str) and e in TEXT else "failed"


def bad_word_char(c):
    return (ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029"
            or "\u202a" <= c <= "\u202e" or "\u2066" <= c <= "\u2069"
            or "\ud800" <= c <= "\udfff")


def plain(text, limit=200):
    """For the screen: no control characters, direction overrides or broken characters."""
    if not isinstance(text, str):
        return ""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c
                   for c in text[:limit * 2] if unicodedata.category(c) not in ("Cs", "Cf")).strip()[:limit]


def cut_name(name, mark="", limit=200):
    """stem + mark + ending, within `limit` bytes."""
    stem, end = os.path.splitext(name)
    if len(end) > 16:
        stem, end = name, ""
    while stem and len((stem + mark + end).encode("utf-8", "replace")) > limit:
        stem = stem[:-1]
    return stem + mark + end


def safe_name(raw, mime=None):
    """One name for a file from the phone or a share: never a path, never hidden, no control or direction
    characters, and with an ending that fits its type when the type is known."""
    s = "".join("_" if c in "/\\" or unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c
                for c in (raw if isinstance(raw, str) else "")[:1000] if unicodedata.category(c) != "Cf")
    s = s.strip().rstrip(". ")
    if s.startswith("."):
        s = "_" + s.lstrip(".")
    s = s or "file"
    if mime is None:
        return cut_name(s)
    end = os.path.splitext(s)[1].lower()
    fits = TYPES.get(mime)
    if fits:
        if end not in fits:
            s += fits[0]
    elif mime.startswith("image/") and end not in OTHER_PICTURES:
        s += ".img"                                         # a picture type this list does not know
    return cut_name(s)


def place(part, folder, name):
    """Give a finished temporary file its name, never taking the place of another file. The temporary file stays:
    the caller removes it."""
    for n in range(1, 10000):
        target = folder / (name if n == 1 else cut_name(name, f" ({n})"))
        try:
            try:
                os.link(part, target)                       # fails if the name is taken
            except OSError as e:
                if e.errno == errno.EEXIST:
                    raise
                os.close(os.open(target, os.O_CREAT | os.O_EXCL, 0o600))   # no hard links here: reserve
                try:
                    os.replace(part, target)
                except OSError:
                    with contextlib.suppress(OSError):      # what was reserved is not left under the name
                        os.unlink(target)
                    raise
            return target
        except FileExistsError:
            continue
    raise Fail("failed")


def copy_into(src, folder, name):
    """A held file copied into `folder` under `name`, for a folder on another file system than the held one: it
    is copied to a part in the folder, checked for size, then given its name there. The part goes in every case."""
    size = os.stat(src).st_size
    part = folder / f".pocketside-{secrets.token_hex(16)}.part"
    try:
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb", buffering=0) as out, open(src, "rb") as inp:
            shutil.copyfileobj(inp, out, BLOCK)
            os.fsync(out.fileno())
        if os.stat(part).st_size != size:
            raise OSError(errno.EIO, "short copy")
        return place(part, folder, name)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(part)


def regular(path):
    """Open a file to send. Never blocks on a pipe or a device."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise OSError(errno.EINVAL, "not a file")
    return fd, st.st_size


def disk(e):
    """The text for a write that failed: a full disk, or another fault."""
    return "no_space_here" if e.errno in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG) else "failed"


def reason(code):
    """A reason as the log takes it: one of this copy's own codes, else "other". A phone's own words are never logged."""
    return code if isinstance(code, str) and code in TEXT else "other"


async def folder_for(svc, kind):
    """Where a kind of file goes: the folder from settings, else the user's Pictures or Downloads from xdg-user-dir,
    and the "From phone" folder in it. Not made here: the first file makes it."""
    key, xdg = ("photos", "PICTURES") if kind == "image" else ("files", "DOWNLOAD")
    chosen = (svc.setting("folders") or {}).get(key)
    if chosen:
        base = Path(chosen)
        if not base.is_dir():         # the chooser offers folders that exist: a chosen one that is gone was deleted or unplugged
            raise Fail("folder_gone")
    else:
        said = (await common.capture("xdg-user-dir", xdg, t=2)).strip()
        base = Path(said) if os.path.isabs(said) else common.HOME / ("Pictures" if kind == "image" else "Downloads")
    return base / FROM_PHONE


def safe_folder(folder):
    """A folder we write to: made here, and never a link (a symlink there would lead outside)."""
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise Fail("failed")
    return folder


async def launch(program, argument):
    """A program with one argument and no shell, in a session of its own: True when it started. It is waited for
    here, so that it never stays behind as a zombie; a program that runs long is not waited for past 30 s."""
    if not program:
        return False
    env = {k: v for k, v in os.environ.items() if not k.startswith("MALLOC_")}
    env.setdefault("OMARCHY_PATH", "/usr/share/omarchy")
    env["PATH"] = env.get("PATH", "/usr/bin") + os.pathsep + env["OMARCHY_PATH"] + "/bin"
    try:
        p = await asyncio.create_subprocess_exec(program, argument, env=env, start_new_session=True,
                                                 stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.DEVNULL,
                                                 stderr=asyncio.subprocess.DEVNULL)
    except OSError as e:
        log("launch_failed", type(e).__name__)
        return False
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(p.wait(), 30)
    return True


def for_browser(url):
    """The address as the one argument. \\ before the question mark becomes the / a browser reads it as, so that
    the site named is the site opened. $ is encoded because systemd-run, on Omarchy's way to the browser, would
    put the value of a variable where ${NAME} stands, and send it to the site."""
    at = next((i for i, c in enumerate(url) if c in "?#"), len(url))
    s = url[:at].replace("\\", "/") + url[at:].replace("\\", "%5C")
    return re.sub(r'[$"<>`{}|^]', lambda m: f"%{ord(m[0]):02X}", s)


def openable(path, mime):
    """Is "Open" offered for this saved file, by its type and its ending? The content is checked by harmless()."""
    return bool(OPEN_TYPES.fullmatch(mime)) and Path(path).suffix.lower() in OPEN_ENDINGS


async def harmless(path):
    """Is what is in the file of a kind that "Open" is for? Not known is no: the folder can still be shown."""
    if not FILE_TOOL:
        return False
    try:
        p = await asyncio.create_subprocess_exec(FILE_TOOL, "--brief", "--mime-type", "--", str(path),
                                                 stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
    except OSError:
        return False
    try:
        out, _ = await asyncio.wait_for(p.communicate(), 5)
    except asyncio.TimeoutError:
        with contextlib.suppress(OSError):
            p.kill()
        await p.wait()
        return False
    return p.returncode == 0 and CONTENTS.fullmatch(out.decode("ascii", "replace").strip().lower()) is not None


async def file_manager_shows(path):
    """The file manager's ShowItems on the session bus: it shows the file and marks it. False when there is none."""
    if not path.exists():
        return False
    conn = bus.Bus(bus.session_address())
    try:
        await conn.connect()
        await conn.call("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                        "org.freedesktop.FileManager1", "ShowItems", "ass", [path.resolve().as_uri()], "", timeout=10)
        return True
    except (bus.DBusError, OSError, ValueError, IndexError, TimeoutError):
        return False
    finally:
        conn.close()


def age_words(when, now):
    """"today", "yesterday", "3 days ago": when the newest photo was taken."""
    then, today = time.localtime(when), time.localtime(now)
    days = round((time.mktime((*today[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*then[:3], 12, 0, 0, 0, 0, -1)))
                 / 86400)
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 7:
        return time.strftime("%A", then)
    return f"{then.tm_mday} {time.strftime('%B' if then.tm_year == today.tm_year else '%B %Y', then)}"


class Part(parts.Part):
    """Files and photos to and from the phone, the clipboard, and what waits for an answer. `svc.link` carries the
    requests; a transfer is one data stream with a ticket of its own."""
    COMMANDS = ("send", "cancel", "photos", "photo", "ask")

    def __init__(self, svc):
        super().__init__(svc)
        self.thumbs = common.RUN / "thumbs"
        self.held = common.CACHE / "held"
        self.index = self.held / "index.json"
        self.photos = photos_of("idle")
        self.listing = self.idle = None
        self.finding = False
        self.chooser = None
        self.queues = {"to_phone": collections.deque(), "from_phone": collections.deque()}
        self.workers = {}                                     # direction -> task
        self.copying = None                                   # the item being fetched now
        self.bringing = None                                  # the future of the one that comes for `bring`
        self.giving = None                                    # the same for `give`
        self.quiet = set()                                    # items fetched for a drag: not copied, not said
        self.both = set()                                     # those a click and a drag both wait for
        self.here = {}                                        # those that came: item -> (file, its type)
        self.progress = {}                                    # direction -> what the state shows
        self.said = 0.0                                       # last publish for progress
        self.waiting = collections.OrderedDict()              # number -> what waits for an answer
        self.said_at_unlock = False                           # a photo was kept while locked and the list was full
        self.number = secrets.randbelow(10 ** 8) + 1          # not from 1: a card from before a restart
        self.clip = Clipboard(self)

    # ---------- what the service calls

    def start(self):
        """Once, when the service starts: what broken transfers and an earlier run left, and the held files of
        before the restart that are not older than WAIT."""
        self.svc.spawn(self.sweep())
        self.load_held()                        # what waits is offered once the bar reports the unlock (locked_changed)
        self.forget_photos()

    async def sweep(self):
        """Parts that a broken transfer left in the folders of the phone's files and in the held folder."""
        folders = [await folder_for(self.svc, "image"), await folder_for(self.svc, "file"), self.held]
        for folder in folders:
            with contextlib.suppress(OSError):
                for name in os.listdir(folder):
                    if LEFTOVER.fullmatch(name):
                        os.unlink(folder / name)

    async def stop(self):
        if self.idle:                           # a timer, not a task: cancel it, never await it in gather
            self.idle.cancel()
            self.idle = None
        tasks = [*self.workers.values(), *([self.listing] if self.listing else [])]
        self.drop_jobs()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.clip.stop()
        self.forget_photos()
        self.write_index()

    def names(self):
        out = ["send"] if self.svc.link.connected() else []
        if self.svc.option("photos") and self.svc.link.connected():
            out.append("photos")
        if self.svc.option("clipboard") and self.clip.live:          # not while nothing runs
            out.append("clipboard")
        return out

    def connected(self, side):
        if side == "bridge":
            self.clip.restart()

    def disconnected(self, side):
        if side != "bridge":
            return
        broken = any(not t.done() for t in self.workers.values())
        self.drop_jobs()
        self.forget_photos()
        self.clip.restart()
        if broken:
            self.tell(TEXT["cut"])

    def dropped(self):
        self.drop_jobs()

    def message(self, side, m):
        """A line from the phone that answers no request: a change of its clipboard."""
        if side == "bridge" and isinstance(m, dict) and m.get("type") == "clip":
            self.clip.phone_changed()

    def locked_changed(self):
        """After every `locked` command. Locked, or unknown: nothing readable is kept, and what waits is named once
        the computer is unlocked."""
        if self.svc.locked() is not False:
            self.forget_photos()
        else:
            self.tell_waiting()
            if self.said_at_unlock:
                self.said_at_unlock = False
                self.tell(TEXT["saved_here"])
        self.clip.update()

    def option_changed(self, name):
        if name == "clipboard":
            self.clip.update()
        elif name == "photos" and not self.svc.option("photos"):
            self.forget_photos()
        self.publish()

    def busy(self):
        """A transfer is running: the phone link is checked as often as while the screen is open."""
        return bool(self.progress)

    def hold(self):
        """A switch of the options is refused while a file is on its way."""
        return "A file is still on its way. Wait for it to finish." if self.progress or any(self.queues.values()) \
            else None

    def state(self):
        """The keys `photos`, `transfer` and `ask` of the state file. Nothing readable is named while locked."""
        locked = self.svc.locked() is not False
        now = self.progress.get("from_phone") or self.progress.get("to_phone")
        photos = dict(self.photos)
        if self.here:                       # a photo that was fetched for a drag says where it is
            photos["items"] = [dict(x, path=str(self.here[x["id"]][0])) if x["id"] in self.here
                               and self.here[x["id"]][0].is_file() else x for x in photos["items"]]
        if now and locked:
            now = dict(now, name=None)
        return {"photos": photos, "transfer": dict(now) if now else None, "ask": self.asks()}

    def command(self, cmd, said=None):
        """send [PATH...] | send --cancel | cancel | photos refresh | photo get|fetch ID | photo grab | ask yes|no|
        open|copy N. Answers (ok, sentence) at once; long work goes on as a task."""
        match cmd:
            case ["send"]:
                return self.choose()
            case ["send", *paths]:
                return self.send(paths)
            case ["cancel"]:
                return self.cancel()
            case ["photos", "refresh"]:
                return self.refresh()
            case ["photo", "get", item] if ITEM.fullmatch(item):
                return self.fetch(item)
            case ["photo", "fetch", item] if ITEM.fullmatch(item):
                return self.fetch(item, quiet=True)
            case ["photo", "grab"]:
                return self.grab()
            case ["ask", ("yes" | "no" | "open" | "copy") as verb, n] if re.fullmatch("[0-9]{1,9}", n):
                return self.answer(verb, int(n))
        return False, TEXT["command"]

    def cancel(self):
        had = bool(self.progress or any(self.queues.values()))
        self.drop_jobs("stopped")
        return True, "Cancelled." if had else ""

    # ---------- small things

    def publish(self):
        self.svc.publish()

    def tell(self, text, pressed=False):
        """One pop-up, and none while the computer is locked. `pressed`: it answers the person's own hand."""
        if self.svc.locked() is False:
            self.svc.tell(text, pressed)

    def show(self, direction, name, done, total, now=False):
        self.progress[direction] = {"name": name, "done": done, "total": total, "direction": direction}
        if now or time.monotonic() - self.said >= PUBLISH_EVERY:
            self.said = time.monotonic()
            self.publish()

    def empty(self, direction, why="cut"):
        """Nothing that waits is done any more; who waits for a file of `bring` or `give` hears it."""
        q = self.queues[direction]
        while q:
            job = q.popleft()
            if not isinstance(job, str) and hasattr(job[-1], "set_exception") and not job[-1].done():
                job[-1].set_exception(Fail(why))

    def drop_jobs(self, why="cut"):
        for direction in self.queues:
            self.empty(direction, why)
        for done in (self.bringing, self.giving):
            if done and not done.done():
                done.set_exception(Fail(why))
        for t in self.workers.values():
            t.cancel()
        self.workers = {}
        self.progress = {}
        self.publish()

    def work(self, direction, job):
        self.queues[direction].append(job)
        t = self.workers.get(direction)
        if not t or t.done():
            run = self.sender if direction == "to_phone" else self.receiver
            self.workers[direction] = self.svc.spawn(run())

    # ---------- one request with a data stream of its own

    @contextlib.asynccontextmanager
    async def stream(self, verb, limit, **fields):
        """Gives (reader, writer, answer). The writer is closed when all went well, else aborted."""
        ticket, came = self.svc.link.ticket("bridge", OPEN_LIMIT)
        answer = asyncio.get_running_loop().create_task(
            self.svc.link.request(verb, limit=limit, ticket=ticket, **fields))
        writer, good = None, False
        try:
            await asyncio.wait({came, answer}, timeout=OPEN_LIMIT, return_when=asyncio.FIRST_COMPLETED)
            m = answer.result() if answer.done() else None
            if not came.done() and isinstance(m, dict) and m.get("ok") is True:
                await asyncio.wait({came}, timeout=1)       # the answer overtook its own stream
            if not came.done() or came.cancelled():
                raise Fail("no_route" if not answer.done() or m is None else answered(m))
            reader, writer = came.result()
            self.svc.link.data.add(writer)
            yield reader, writer, answer
            good = True
        finally:
            if not came.done():
                came.cancel()
            elif writer is None and not came.cancelled():
                came.result()[1].close()
            if writer:
                self.svc.link.data.discard(writer)
                if good:
                    writer.close()
                else:
                    writer.transport.abort()
            if not answer.done():
                answer.cancel()

    # ---------- send

    def choose(self):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.svc.link.connected():
            return False, TEXT["no_route"]
        if not CHOOSER or not os.access(CHOOSER, os.X_OK):
            return False, TEXT["chooser"]
        if not getattr(self, "chooser", None) or self.chooser.done():
            self.chooser = self.svc.spawn(self.ask_files())
        return True, ""

    async def ask_files(self):
        """The desktop's own file chooser. Nothing picked is a decision, not a fault."""
        p = None
        try:
            p = await asyncio.create_subprocess_exec(
                CHOOSER, "--multiple", "--title", "Send to your phone", stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            out = b""
            while piece := await p.stdout.read(BLOCK):
                out += piece
                if len(out) > 2_000_000:
                    raise Fail("too_many")
            code = await p.wait()
            paths = [os.fsdecode(x) for x in out.split(b"\n") if x]
            if code == 0 and paths:
                ok, text = self.send(paths)
                if not ok:
                    self.tell(text, True)
            elif code not in (0, 1):
                self.tell(TEXT["chooser"], True)
        except OSError:
            self.tell(TEXT["chooser"], True)
        except Fail as e:
            self.tell(TEXT[e.code], True)
        finally:
            if p and p.returncode is None:
                p.kill()

    def send(self, paths):
        """Check all of them first; a folder among them means nothing is sent."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.svc.link.connected():
            return False, TEXT["no_route"]
        if len(paths) + len(self.queues["to_phone"]) > MAX_QUEUE:
            return False, TEXT["too_many"]
        for p in paths:
            if not isinstance(p, str) or not p.startswith("/") or "\0" in p:
                return False, TEXT["command"]
            try:
                mode = os.stat(p).st_mode
            except (OSError, ValueError):
                return False, TEXT["missing"]
            if stat.S_ISDIR(mode):
                return False, TEXT["folder"]
            if not stat.S_ISREG(mode):
                return False, TEXT["not_a_file"]
        for p in paths:
            if p.lower().endswith(".apk") and self.svc.parts.apk(p):
                continue
            self.work("to_phone", p)
        return True, ""

    async def sender(self):
        sent, hidden, failed = 0, 0, None
        queue = self.queues["to_phone"]
        try:
            while queue:
                job = queue.popleft()
                if not isinstance(job, str):
                    await self.given(*job)
                    continue
                code, m = await self.put(job)
                listed = m.get("listed") is True
                if code:
                    failed = code
                    log("transfer_failed", "to_phone", code)
                    if code in STOPS:
                        self.empty("to_phone")
                else:
                    sent += 1
                    hidden += not listed
        finally:
            self.progress.pop("to_phone", None)
            self.publish()
        if not (sent or failed):                        # only what another part gave: that part speaks for itself
            return
        words = "1 file" if sent == 1 else f"{sent} files"
        if failed:
            self.tell(TEXT[failed] + (f" {words} did arrive." if sent else ""), True)
        elif hidden:
            self.tell(f"Sent {words} to your phone. It may take a moment to show there.")
        else:
            self.tell(f"Sent {words} to your phone.")

    async def give(self, path, to="downloads"):
        """A file into the folder of the phone that `to` names: "downloads", or the folder of a loaded option, which
        that option's own part asks for. The name it has there, or Fail: its code "stopped" means that the user
        cancelled the transfers. Nothing is said. Give the wait up and the transfer ends."""
        if not self.svc.link.connected():
            raise Fail("no_route")
        done = asyncio.get_running_loop().create_future()
        self.work("to_phone", (path, to, done))
        return await done

    async def given(self, path, to, done):
        if done.done():                                 # given up while it waited
            return
        self.giving = done
        t = asyncio.ensure_future(self.put(path, to))
        done.add_done_callback(lambda _: t.cancel())
        try:
            await asyncio.wait({t})
        finally:                                        # the queue itself was ended, or the file is there, or not
            if not t.done():
                t.cancel()
                await asyncio.gather(t, return_exceptions=True)
            self.progress.pop("to_phone", None)
            code, m = ("cut", {}) if t.cancelled() or t.exception() else t.result()
            if to == "downloads":
                name = m.get("name")
                ok = isinstance(name, str)
            else:
                name = m.get("file")
                ok = isinstance(name, str) and OPTION_FILE.fullmatch(name) is not None
            if not done.done():
                if code or not ok:
                    done.set_exception(Fail(code or "failed"))
                else:
                    done.set_result(name)
            self.publish()

    async def put(self, path, to="downloads"):
        """One file. Returns (None, the phone's answer) or (code, {})."""
        try:
            fd, size = regular(path)
        except OSError:
            return "unreadable", {}
        name = os.fsencode(os.path.basename(path)).decode("utf-8", "replace")
        shown, t0, loop = plain(name), time.monotonic(), asyncio.get_running_loop()
        try:
            if size > MAX_SEND:
                return "too_big", {}
            self.show("to_phone", shown, 0, size, now=True)
            async with self.stream("put", WHOLE_LIMIT, name=name, size=size, to=to) as (_, writer, answer):
                total, left, broke = hashlib.sha256(), size, False

                async def out(data):
                    nonlocal broke
                    try:
                        writer.write(data)
                        await asyncio.wait_for(writer.drain(), STALL)
                    except (OSError, asyncio.TimeoutError):
                        broke = True                       # the phone may still say why
                        writer.transport.abort()

                while left and not broke and not answer.done():    # an early answer: the phone has given up
                    piece = await loop.run_in_executor(None, os.read, fd, min(BLOCK, left))
                    if not piece:
                        raise Fail("changed")
                    total.update(piece)
                    left -= len(piece)
                    await out(piece)
                    self.show("to_phone", shown, size - left, size)
                if not left and not broke:
                    await out(total.digest())
                m = await asyncio.wait_for(asyncio.shield(answer), CLIP_LIMIT if broke else ANSWER_LIMIT)
                if not (isinstance(m, dict) and m.get("ok") is True) or left or broke:
                    raise Fail("cut" if isinstance(m, dict) and m.get("ok") is True else answered(m))
            log("sent", size, int((time.monotonic() - t0) * 1000))
            return None, m
        except Fail as e:
            return e.code, {}
        except (OSError, asyncio.TimeoutError):
            return "cut", {}
        finally:
            os.close(fd)

    # ---------- photos and grabs

    def forget_photos(self):
        """All of it: what is shown, what is on its way, and the thumbnails."""
        if self.idle:
            self.idle.cancel()
            self.idle = None
        if self.listing:
            self.listing.cancel()
            self.listing = None
        was = self.photos
        self.here.clear()
        self.photos = photos_of("idle")
        shutil.rmtree(self.thumbs, ignore_errors=True)
        if was != self.photos:
            self.publish()

    def keep_awhile(self):
        if self.idle:
            self.idle.cancel()
        self.idle = asyncio.get_running_loop().call_later(THUMBS_IDLE, self.forget_photos)

    def later(self, seconds, fn):
        """Once, after `seconds`: a timer, not a poll."""
        return asyncio.get_running_loop().call_later(seconds, fn)

    def photos_failed(self, code):
        self.photos = photos_of("error", error={"code": code, "text": TEXT[code]})
        shutil.rmtree(self.thumbs, ignore_errors=True)
        self.publish()

    def refresh(self):
        """The newest pictures, as the phone lists them. The last thing asked for wins. First any part that owns a
        photo search closes it and its own list."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        self.svc.parts.each("photos_close")
        if not self.svc.option("photos"):
            return False, TEXT["photos_off"]
        if not self.svc.link.connected():
            self.photos_failed("no_route")
            return False, TEXT["no_route"]
        self.keep_awhile()
        if self.listing and not self.listing.done():
            return True, ""                                   # the newest are on their way already
        self.photos = photos_of("loading", self.photos["items"])
        self.publish()
        self.listing = self.svc.spawn(self.list_photos())
        return True, ""

    async def list_photos(self):
        try:
            async with asyncio.timeout(LIST_LIMIT):
                items = await self.ask_photos()
            if self.svc.locked() is not False:
                return
            keep = {Path(x["thumb"]).name for x in items if x["thumb"]}
            for name in os.listdir(self.thumbs):
                if name not in keep:
                    os.unlink(self.thumbs / name)
            self.here.clear()                   # a photo may have been edited on the phone since
            self.photos = photos_of("ready", items)
            self.publish()
        except Fail as e:
            self.list_broke(e.code)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, asyncio.TimeoutError,
                asyncio.IncompleteReadError) as e:
            self.list_broke(type(e).__name__)

    def list_broke(self, why):
        log("photos_failed", why)
        code = why if why in ("no_route", "unknown_verb") else "list_failed"
        self.photos_failed(code)

    async def ask_photos(self):
        """One `photos`: the checked entries of the newest pictures."""
        items = []
        async with self.stream("photos", LIST_LIMIT + 5, max=SHOWN) as (reader, writer, answer):
            common.private_dir(common.RUN)
            common.private_dir(self.thumbs)
            for _n in range(MAX_ENTRIES):
                line = await reader.readline()
                d = json.loads(line)
                if d.get("end") is True:
                    break
                size = d.get("thumb")
                if type(size) is not int or not 0 <= size <= MAX_THUMB:
                    raise Fail("list_failed")
                small = await reader.readexactly(size)
                item = self.listed(d, small)
                if item and len(items) < SHOWN and all(x["id"] != item["id"] for x in items):
                    items.append(item)
            else:
                raise Fail("list_failed")             # far more than was asked for
            writer.close()                              # the phone lets go of the stream
            await asyncio.wait({answer}, timeout=2)
        return items

    def listed(self, d, small, folder=None):
        """One entry from the phone, checked. None when it is not one we show."""
        i, kind, when = d.get("id"), d.get("kind"), d.get("when")
        if not isinstance(i, str) or not ITEM.fullmatch(i) or kind != ("image" if i[0] == "i" else "pdf"):
            return None
        thumb = ""
        if small.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            path = (folder or self.thumbs) / (i.replace(":", "-") + ".jpg")
            fd = os.open(path.with_suffix(".new"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(small)
            os.replace(path.with_suffix(".new"), path)
            thumb = str(path)
        return {"id": i, "kind": kind, "name": plain(d.get("name")),
                "when": when if type(when) is int and 0 <= when < 1 << 40 else 0, "thumb": thumb}

    async def photos_from(self, name, word):
        """Ask the phone's Gallery for `word` into `RUN/<name>`: (checked items, total 0..1000, more). The word goes
        only into the request field and never into a log, file name or argument."""
        if not isinstance(name, str) or not PHOTO_NAME.fullmatch(name):
            raise ValueError("name")
        if self.svc.locked() is not False:
            raise Fail("locked")
        word = word.strip() if isinstance(word, str) else ""
        if not word or len(word) > WORD_MOST or any(bad_word_char(c) for c in word):
            raise Fail("bad_word")
        if not self.svc.link.connected():
            raise Fail("no_route")
        if self.finding:
            raise Fail("busy")
        self.finding = True
        try:
            async with asyncio.timeout(FIND_LIMIT + 5):
                return await self.ask_find(name, word)
        except Fail as e:
            code = e.code if e.code in ("locked", "missing", "no_route", "unknown_verb", "busy", "bad_word") \
                else "find_failed"
            raise Fail(code) from e
        except asyncio.TimeoutError:
            raise Fail("no_route")
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError,
                asyncio.IncompleteReadError):
            raise Fail("find_failed")
        finally:
            self.finding = False

    async def ask_find(self, name, word):
        items, ended = [], None
        folder = common.RUN / name
        async with self.stream("find", FIND_LIMIT + 5, max=FOUND, word=word) as (reader, writer, answer):
            common.private_dir(common.RUN)
            common.private_dir(folder)
            for _n in range(MAX_ENTRIES):
                line = await reader.readline()
                if not line.endswith(b"\n"):
                    raise Fail("find_failed")
                d = json.loads(line)
                if not isinstance(d, dict):
                    raise Fail("find_failed")
                if d.get("end") is True:
                    ended = d
                    break
                size = d.get("thumb")
                if type(size) is not int or not 0 <= size <= MAX_THUMB:
                    raise Fail("find_failed")
                small = await reader.readexactly(size)
                if not small.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
                    raise Fail("find_failed")
                item = self.listed(d, small, folder)
                if item and len(items) < FOUND and all(x["id"] != item["id"] for x in items):
                    items.append(item)
            else:
                raise Fail("find_failed")
            if ended is None:
                raise Fail("find_failed")
            total, more = ended.get("total"), ended.get("more") is True
            if type(total) is not int or not len(items) <= total <= MAX_TOTAL:
                raise Fail("find_failed")
            writer.close()
            await asyncio.wait({answer}, timeout=2)
        return items, total, more

    def grab(self):
        """The newest picture of the phone: copied here, and pasted into the window of the press when it was taken
        just now and that window is still the active one."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.svc.option("photos"):
            return False, TEXT["photos_off"]
        if not self.svc.link.connected() or "newest" not in self.svc.link.can["bridge"]:
            return False, TEXT["no_route"]
        self.svc.spawn(self.grab_task())
        return True, ""

    async def grab_task(self):
        at_press = await self.active_window()
        try:
            m = await self.svc.link.request("newest")
            if m is None:
                raise Fail("no_route")
            item, when, name = m.get("item"), m.get("when"), m.get("name")
            if m.get("ok") is not True:
                raise Fail("no_photo" if m.get("error") == "empty" else "failed")
            if not (isinstance(item, str) and re.fullmatch("img:[0-9]{1,18}", item) and type(when) is int
                    and 0 <= when < 1 << 40):
                raise Fail("failed")
            target, mime = await self.get(item, "image", name if isinstance(name, str) else "")
        except Fail as e:
            self.tell(TEXT[e.code], True)
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError, asyncio.TimeoutError) as e:
            log("photos_failed", type(e).__name__)
            self.tell(TEXT["failed"], True)
            return
        if self.svc.locked() is not False:
            if self.keep("saved", value=target, name=target.name, mime=mime, show=False) is None:
                self.said_at_unlock = True                    # the list is full: the line is said once unlocked
            return
        if self.clip.too_big(target, mime):
            self.tell(TEXT["picture_big"], True)
            return
        if not await self.clip.copy_file(target, mime):
            self.tell("Saved in your From phone folder, but not copied.", True)
            return
        now = time.time()
        if abs(now - when) > RECENT_PHOTO:
            self.tell(f"Your newest photo is from {age_words(when, now)}. It's copied.", True)
        elif await self.paste(at_press):
            self.tell("Copied and pasted.", True)
        else:
            self.tell("It's copied.", True)

    async def active_window(self):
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

    async def still(self, window):
        w = await self.active_window()
        return bool(w) and w["address"] == window["address"] and self.svc.locked() is False

    async def paste(self, at_press):
        """Into the window of the press, if it is still the active one; never into the phone's own, and never while a
        page's address is being read. Omarchy's universal paste sends the keys with exactly its own modifiers."""
        page = self.svc.part("page")
        if page is not None and page.reading():
            return False
        if not at_press or at_press.get("class") == "pocketside" or not await self.still(at_press):
            return False
        tags = at_press.get("tags")             # Omarchy marks terminals: a picture cannot be pasted into one
        if isinstance(tags, list) and any(isinstance(t, str) and t.rstrip("*") == "terminal" for t in tags):
            return False
        said = await self.svc.hypr("dispatch", "o.universal_paste")
        return said is not None and said.strip() == "ok"

    def _known_photo(self, item):
        """One listed item by id: the core's newest photos first, then an option's own list through `photo`."""
        known = next((x for x in self.photos["items"] if x["id"] == item), None)
        if known is not None:
            return {"id": known["id"], "kind": known["kind"], "name": known["name"]}
        for got in self.svc.parts.each("photo", item):
            if (isinstance(got, dict) and got.get("id") == item and got.get("kind") in ("image", "pdf")
                    and isinstance(got.get("name"), str)):
                return {"id": item, "kind": got["kind"], "name": plain(got["name"])}
        return None

    def fetch(self, item, quiet=False):
        """quiet: for a drag. The file comes, its place shows as `path` of the photo, and nothing is copied or said."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        if not self.svc.link.connected():
            return False, TEXT["no_route"]
        known = self._known_photo(item)
        if not known:
            return False, TEXT["not_listed"]
        self.keep_awhile()
        if item in self.here:
            if self.here[item][0].is_file():
                if not quiet:                           # dragged before, or let go too early
                    self.svc.spawn(self.hand_over(*self.here[item]))
                return True, ""
            self.here.pop(item)                         # the user has moved it since
        waiting = self.queues["from_phone"]
        coming = item == self.copying or any(j[0] == item for j in waiting if len(j) == 3)      # not those of `bring`
        if not quiet and not coming and len(waiting) >= SHOWN:
            return False, TEXT["queue_full"]        # said, not "ok" with nothing done
        if not quiet:
            self.quiet.discard(item)
        elif not coming:
            self.quiet.add(item)
        elif item not in self.quiet:            # a click waits for the same one: it gets its copy, the drag its file
            self.both.add(item)
        if not coming and len(waiting) < SHOWN:
            self.work("from_phone", (item, known["kind"], known["name"]))
        return True, ""

    async def bring(self, photo, folder):
        """For another part: a picture or PDF that stood in the list, into `folder`, in its turn. (file, type), or
        Fail: its code "stopped" means that the user cancelled the transfers. Not copied, not said, goes on while this
        computer is locked, and a click on the same one still gets its own. Give the wait up and the transfer ends."""
        if not self.svc.link.connected():
            raise Fail("no_route")
        item = photo.get("id") if isinstance(photo, dict) else None
        known = self._known_photo(item) if isinstance(item, str) else None
        if not known:
            raise Fail("not_listed")
        done = asyncio.get_running_loop().create_future()
        self.work("from_phone", (known["id"], known["kind"], known["name"], folder, done))
        return await done

    async def brought(self, item, kind, name, folder, done):
        if done.done():                                 # given up while it waited
            return
        self.bringing = done
        t = asyncio.ensure_future(self.get(item, kind, name, folder))       # so that giving up ends this one alone
        done.add_done_callback(lambda _: t.cancel())
        try:
            await asyncio.wait({t})
        finally:                                        # the queue itself was ended, or the file is there, or not
            if not t.done():
                t.cancel()
                await asyncio.gather(t, return_exceptions=True)
            self.progress.pop("from_phone", None)
            why = None if t.cancelled() else t.exception()
            if not done.done():
                if t.cancelled() or why:
                    done.set_exception(why if isinstance(why, Fail) else Fail("cut"))
                else:
                    done.set_result(t.result())
            self.publish()

    async def receiver(self):
        queue = self.queues["from_phone"]
        try:
            while queue:
                item, kind, name, *own = queue.popleft()
                if own:
                    await self.brought(item, kind, name, *own)
                    continue
                self.copying = item
                try:
                    target, mime = await self.get(item, kind, name)
                except Fail as e:
                    log("transfer_failed", "from_phone", e.code)
                    self.quiet.discard(item)
                    self.tell(TEXT[e.code])
                    if e.code in STOPS:
                        self.empty("from_phone")
                    continue
                self.copying = None
                self.progress.pop("from_phone", None)
                if item in self.quiet:
                    self.quiet.discard(item)
                    self.here[item] = (target, mime)
                    self.publish()
                    continue
                if item in self.both:
                    self.both.discard(item)
                    self.here[item] = (target, mime)
                self.publish()
                await self.hand_over(target, mime)
        finally:
            self.quiet.clear()
            self.both.clear()
            self.copying = None
            self.progress.pop("from_phone", None)
            self.publish()

    async def hand_over(self, target, mime):
        if self.clip.too_big(target, mime):
            self.tell(TEXT["picture_big"])
            return
        copied = await self.clip.copy_file(target, mime)
        self.tell("Saved in your From phone folder" + (" and copied." if copied else "."))

    async def get(self, item, kind, name, folder=None):
        """One file from the phone into its folder: (its path, its type). Checked by its SHA-256, never under its
        name until it is whole, and mode 0600."""
        folder = folder or await folder_for(self.svc, "image" if kind == "image" else "file")
        part = None
        t0 = time.monotonic()
        try:
            self.show("from_phone", name, 0, 0, now=True)
            async with self.stream("get", WHOLE_LIMIT, item=item) as (reader, _, answer):
                line = await asyncio.wait_for(reader.readline(), STALL)
                if not line.endswith(b"\n"):
                    m = await asyncio.wait_for(asyncio.shield(answer), CLIP_LIMIT)
                    raise Fail("cut" if isinstance(m, dict) and m.get("ok") is True else answered(m))
                head = json.loads(line)
                size, mime = head.get("size"), head.get("mime")
                if type(size) is not int or size < 0 or not isinstance(mime, str) or not MIME.fullmatch(mime):
                    raise Fail("failed")
                if not (mime.startswith("image/") if kind == "image" else mime == "application/pdf"):
                    raise Fail("failed")
                if size > MAX_GET:
                    raise Fail("too_big")
                final = safe_name(head.get("name"), mime)
                try:
                    safe_folder(folder)
                    if shutil.disk_usage(folder).free < size + SPARE:
                        raise Fail("no_space_here")
                    part = folder / f".pocketside-{secrets.token_hex(16)}.part"
                    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                except OSError as e:
                    raise Fail(disk(e))
                total, left = hashlib.sha256(), size
                with os.fdopen(fd, "wb", buffering=0) as f:
                    while left:
                        piece = await asyncio.wait_for(reader.read(min(BLOCK, left)), STALL)
                        if not piece:
                            raise Fail("cut")
                        try:
                            view = memoryview(piece)
                            while view:
                                view = view[f.write(view):]
                        except OSError as e:
                            raise Fail(disk(e))
                        total.update(piece)
                        left -= len(piece)
                        self.show("from_phone", plain(final), size - left, size)
                if await asyncio.wait_for(reader.readexactly(32), STALL) != total.digest():
                    raise Fail("checksum")
                try:
                    target = place(part, folder, final)
                except OSError as e:
                    raise Fail(disk(e))
            log("got", size, int((time.monotonic() - t0) * 1000))
            return target, mime
        except (OSError, ValueError, AttributeError, RecursionError, asyncio.TimeoutError,
                asyncio.IncompleteReadError):
            raise Fail("cut")
        finally:
            if part:
                with contextlib.suppress(OSError):
                    part.unlink(missing_ok=True)

    # ---------- what waits for an answer: held files, texts, links, and saved files

    def load_held(self):
        """The held files of before a restart: those younger than WAIT and still there stay; the others go."""
        try:
            d = json.loads(self.index.read_text())
            entries = d["files"] if isinstance(d, dict) and isinstance(d.get("files"), list) else []
        except (OSError, ValueError, KeyError, TypeError):
            entries = []
        now = time.time()
        for e in entries:
            if not isinstance(e, dict):
                continue
            try:
                name = e["file"]
                if not (isinstance(name, str) and HELD_NAME.fullmatch(name)):
                    raise ValueError("file")
                path, age = self.held / name, now - float(e["came"])
                if not (0 <= age < WAIT and path.is_file() and not path.is_symlink()):
                    raise ValueError("too old, or gone")
                self.waiting[int(e["n"])] = {"kind": "file", "value": path, "name": plain(e["name"], 200),
                                             "size": int(e["size"]), "mime": str(e["mime"]),
                                             "came": float(e["came"]), "waiting": True}
                self.later(WAIT - age, self.expire)
            except (KeyError, ValueError, TypeError):
                if isinstance(e.get("file"), str) and HELD_NAME.fullmatch(e["file"]):
                    with contextlib.suppress(OSError):
                        (self.held / e["file"]).unlink(missing_ok=True)
        self.number = max([self.number, *self.waiting]) if self.waiting else self.number
        # a held file that no valid entry names is left from a crash: it goes, and all of them when the index
        # could not be read
        named = {e["value"].name for e in self.waiting.values() if e["kind"] == "file"}
        with contextlib.suppress(OSError):
            for name in os.listdir(self.held):
                if HELD_NAME.fullmatch(name) and name not in named:
                    os.unlink(self.held / name)
        self.write_index()

    def write_index(self):
        """The held files, for the next start."""
        files = [{"n": n, "name": e["name"], "size": e["size"], "mime": e["mime"], "came": e["came"],
                  "file": e["value"].name}
                 for n, e in self.waiting.items() if e["kind"] == "file"]
        try:
            common.private_dir(common.CACHE)
            common.private_dir(self.held)
            common.write_file(self.index, json.dumps({"v": 1, "files": files}) + "\n")
        except OSError as e:
            log("held_unwritten", disk(e))

    def held_count(self):
        return sum(1 for e in self.waiting.values() if e["kind"] == "file")

    def held_bytes(self):
        return sum(e["size"] for e in self.waiting.values() if e["kind"] == "file")

    def full(self):
        """No more may wait: a new share is refused and nothing that waits is pushed out."""
        self.expire()
        return len(self.waiting) >= WAITING_MAX

    def keep(self, kind, value=None, name="", size=0, mime=None, show=True, opens=False):
        """Something waits for an answer under a new number. Its pop-up is shown now, or once the computer is unlocked
        (not at all when `show` is false: the caller shows it, with `shown`). A held file's bytes are already in the
        held folder: `value` is their path. None, and nothing kept, when the list is full."""
        self.expire()
        if len(self.waiting) >= WAITING_MAX:
            return None
        self.number = self.number % (10 ** 9 - 1) + 1
        n = self.number
        locked = self.svc.locked() is not False
        e = {"kind": kind, "value": value, "name": name, "size": size, "mime": mime, "came": time.time(),
             "waiting": locked, "opens": opens}
        self.waiting[n] = e
        self.later(WAIT, self.expire)
        self.write_index()
        if show and not locked:
            self.offer(n, e, pressed=True)
        self.publish()
        return n

    def shown(self, n):
        """The pop-up of a thing kept with show=False, once it is whole: now, or when the computer is unlocked."""
        e = self.waiting.get(n)
        if e is not None and self.svc.locked() is False and not e.get("waiting"):
            self.offer(n, e, pressed=True)

    def entry(self, n):
        """What waits under number n, or None. What is too old goes first."""
        self.expire()
        return self.waiting.get(n)

    def drop(self, n):
        """Forget what waits under n, and delete its held file. A saved file is only forgotten: it stays where it is."""
        e = self.waiting.pop(n, None)
        if e is None:
            return None
        if e["kind"] == "file" and e.get("value"):
            with contextlib.suppress(OSError):
                e["value"].unlink(missing_ok=True)
        self.write_index()
        self.publish()
        return e

    def expire(self):
        """What is older than WAIT goes, held files with it."""
        now = time.time()
        for n, e in list(self.waiting.items()):
            if now - e["came"] >= WAIT:
                self.drop(n)

    def asks(self):
        """The `ask` key: what waits for an answer. No name and no size while the computer is locked."""
        locked = self.svc.locked() is not False
        return [{"n": n, "kind": e["kind"], "name": None if locked else e["name"],
                 "size": None if locked else e["size"], "until": int(e["came"] + WAIT)}
                for n, e in self.waiting.items() if e["kind"] != "saved"]

    def tell_waiting(self):
        """After the unlock: the pop-up of each thing that waited is shown, once."""
        for n, e in list(self.waiting.items()):
            if e.pop("waiting", False):
                self.offer(n, e)

    def offer(self, n, e, pressed=False):
        """The pop-up of one thing that waits, with its buttons: "Save" and "No" for a file, "Copy" for a text,
        "Open" and "Copy" for a link, "Show in folder" for a saved file. `pressed` only when it has just arrived:
        a card that waited for the unlock or a restart keeps the phone's name."""
        ask = [("yes", "Save"), ("no", "No")]
        if e["kind"] == "file":
            body, buttons = f"A file from your phone: {e['name']}", [(label, ["ask", verb, str(n)]) for verb, label in ask]
        elif e["kind"] == "text":
            body, buttons = "Text from your phone.", [("Copy", ["ask", "copy", str(n)])]
        elif e["kind"] == "link":
            body, buttons = f"A link from your phone: {e['name']}", [("Open", ["ask", "open", str(n)]),
                                                                     ("Copy", ["ask", "copy", str(n)])]
        else:
            body, buttons = TEXT["saved_here"], [("Show in folder", ["share", "folder", str(n)])] + (
                [("Open", ["ask", "open", str(n)])] if e.get("opens") else [])
        self.popup(f"ask:{n}", body, [{"label": label, "cmd": cmd} for label, cmd in buttons], pressed)

    def popup(self, key, body, buttons, pressed=False):
        """A pop-up with its buttons, from the alerts part when it has that; else the sentence alone. None while the
        computer is locked. Loud (through Do Not Disturb) only when `pressed`."""
        if self.svc.locked() is not False:
            return
        card = getattr(self.svc.part("alerts"), "popup", None)
        if card is None:
            self.tell(body, pressed)
        else:
            card(key, body, buttons, self.svc.loud() if pressed else None)

    def answer(self, verb, n):
        """ask yes|no|open|copy N: the user's choice for something that waits."""
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        e = self.entry(n)
        if e is None or e.get("saving"):            # a file being saved is not answered again
            return False, TEXT["gone"]
        if verb == "no":
            self.drop(n)
            return True, ""
        if verb == "yes" and e["kind"] == "file":
            e["saving"] = True
            self.svc.spawn(self.save(n, e))
            return True, ""
        if verb == "open" and e["kind"] == "link":
            self.svc.spawn(self.open_link(n, e["value"]))
            return True, ""
        if verb == "open" and e["kind"] == "saved" and e.get("opens"):
            self.svc.spawn(self.open_saved(e))
            return True, ""
        if verb == "copy" and e["kind"] in ("text", "link"):
            self.svc.spawn(self.copy_waiting(n, e["value"]))
            return True, ""
        return False, TEXT["gone"]

    async def copy_waiting(self, n, text):
        """The text or link of a card, onto the clipboard here, by the user's own click. The card is answered."""
        if await self.clip.give(text):
            self.drop(n)
        else:
            self.tell(TEXT["copy_failed"], True)

    async def open_link(self, n, url):
        """A link in the browser, by the user's own click. The card is answered."""
        if await launch(BROWSER, for_browser(url)):
            self.drop(n)
        else:
            self.tell(TEXT["open_failed"], True)

    async def save(self, n, e):
        """Ends a save with the entry answerable again unless it was dropped: whatever ended the save."""
        try:
            await self.save_file(n, e)
        finally:
            e.pop("saving", None)

    async def save_file(self, n, e):
        """A held file into its folder, under its name or the next free one, and shown there. A file that is not saved
        waits again for an answer. Nothing is left behind under the shared name."""
        try:
            if self.svc.locked() is not False:
                return
            folder = safe_folder(await folder_for(self.svc, "image" if e["mime"].startswith("image/") else "file"))
            if shutil.disk_usage(folder).free < e["size"] + SPARE:
                raise Fail("no_space_here")
            name = safe_name(e["name"], e["mime"])
            try:
                target = place(e["value"], folder, name)
            except OSError as ex:
                if ex.errno != errno.EXDEV:
                    raise                               # another file system, or a mount: copied in, then named there
                target = await asyncio.to_thread(copy_into, e["value"], folder, name)
        except OSError as ex:
            self.tell(TEXT["no_space_here"] if disk(ex) == "no_space_here" else TEXT["write_failed"], True)
            return
        except Fail as ex:
            said = ex.code if ex.code in ("no_space_here", "folder_gone") else "write_failed"
            self.tell(TEXT[said], True)
            return
        self.drop(n)
        opens = openable(target, e["mime"]) and await harmless(target)
        if self.keep("saved", value=target, name=target.name, mime=e["mime"], opens=opens) is None:
            self.tell(TEXT["saved_here"])

    def show_folder(self, n):
        """share folder N: the saved file is shown by the file manager, which marks it; else its folder opens."""
        e = self.entry(n)
        if e is None or e["kind"] != "saved":
            return False, TEXT["gone"]
        self.svc.spawn(self.show_in_folder(e["value"]))
        return True, ""

    async def show_in_folder(self, path):
        if not await file_manager_shows(path) and not await launch(OPENER, str(path.parent)):
            self.tell(TEXT["folder_failed"], True)

    async def open_saved(self, e):
        """A saved file in its program, by the user's own click, while it is still what "Open" is for."""
        path, mime = e["value"], e["mime"]
        if not (openable(path, mime) and await harmless(path)) or not await launch(OPENER, str(path)):
            self.tell(TEXT["open_failed"], True)


class Clipboard:
    """Text both ways, while the bridge is connected, the computer unlocked and the switch on. wl-paste watches here;
    the phone only says that something changed, and the text is then asked for. A copy made with the switch off is
    only put here by the user's own click (give) or a picture's copy by the user's own press."""

    def __init__(self, part):
        self.part = part
        self.tasks = []
        self.proc = None
        self.on = False
        self.live = False                       # the watch and the copies run now
        self.outgoing = None                    # the newest local text not yet sent
        self.expect = None                      # (text, until): our own wl-copy, not to be sent back
        self.last = (None, 0.0)                 # the newest text copied here, and when: only while the switch is on
        self.send_now = asyncio.Event()
        self.read_now = asyncio.Event()

    @property
    def link(self):
        return self.part.svc.link

    def wanted(self):
        return bool(self.link.connected() and self.part.svc.option("clipboard") and self.part.svc.locked() is False
                    and WL_COPY and WL_PASTE)

    def restart(self):
        self.off()
        self.update()

    def update(self):
        """Start or stop to match what is wanted now."""
        want = self.wanted()
        if want == self.on:
            return
        if not want:
            self.off()
            return
        self.on = True
        self.tasks = [self.part.svc.spawn(self.begin())]

    async def begin(self):
        """Watch here only once the phone has said it will take part. A phone program from before there was a
        clipboard says it knows no such thing, and then nothing copied here ever leaves."""
        m = None
        for pause in (0, 5, 30):
            await asyncio.sleep(pause)
            m = await self.link.request("clip", op="watch", on=True)
            if m is not None:
                break
        if isinstance(m, dict) and m.get("ok") is True:
            spawn = self.part.svc.spawn
            self.live = True
            self.tasks += [spawn(self.watch()), spawn(self.to_phone()), spawn(self.from_phone())]
        else:
            self.on = False                      # nothing runs now: the next connection starts it again
            self.tasks = []

    def off(self):
        if not self.on:
            return
        self.on = False
        self.live = False
        self.kill()                              # at once, not when the task next runs
        for t in self.tasks:
            t.cancel()
        self.tasks = []
        self.outgoing = self.expect = None
        self.last = (None, 0.0)
        self.send_now.clear()
        self.read_now.clear()
        if self.link.connected():                # still connected: the computer was locked, or the switch went
            self.part.svc.spawn(self.link.request("clip", op="watch", on=False))

    def kill(self):
        p, self.proc = self.proc, None
        if p and p.returncode is None:
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)

    async def stop(self):
        tasks = self.tasks
        self.off()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def ask(self, *args):
        """Does wl-paste say yes? What it prints is not read."""
        p = await asyncio.create_subprocess_exec(WL_PASTE, *args, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(p.wait(), 3) == 0
        except asyncio.TimeoutError:
            return True
        finally:
            if p.returncode is None:
                p.kill()

    async def watch(self):
        """wl-paste runs the hook once for what is there now, then at every change. For something without
        text, a picture, it does not: the first line is then already a new copy."""
        pause = 1
        while True:
            p = None
            try:
                first = not await self.ask("--list-types") or await self.ask("--no-newline", "--type", "text/plain")
                p = self.proc = await asyncio.create_subprocess_exec(
                    WL_PASTE, "--type", "text/plain", "--watch", "sh", "-c", HOOK, WL_PASTE,
                    stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, start_new_session=True, limit=CLIP_MAX * 2)
                while line := await p.stdout.readline():
                    if first:
                        first = False            # what was copied before now stays here
                        continue
                    self.local(line)
                    pause = 1
                log("clip_stopped")
            except (OSError, ValueError) as e:
                log("clip_failed", "watch", type(e).__name__)
            finally:
                if p and p.returncode is None:
                    with contextlib.suppress(OSError):
                        os.killpg(p.pid, signal.SIGKILL)
                    with contextlib.suppress(Exception):
                        await asyncio.shield(p.wait())
            await asyncio.sleep(pause)
            pause = min(pause * 4, 60)

    def local(self, line):
        """A line from the hook. Only text that is not sensitive, not too long and not our own is kept."""
        if not line.startswith(b"data "):
            return
        try:
            raw = base64.b64decode(line[5:].strip(), validate=True)
            text = raw.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return
        if not text:
            return
        if len(raw) > CLIP_MAX:
            self.part.tell(TEXT["clip_long"])                # said, not dropped without a word
            return
        if self.expect and self.expect[0] == text and time.monotonic() < self.expect[1]:
            self.expect = None
            return
        self.expect = None
        self.last = (text, time.monotonic())
        self.outgoing = text
        self.send_now.set()

    async def to_phone(self):
        while True:
            await self.send_now.wait()
            self.send_now.clear()
            text, self.outgoing = self.outgoing, None
            if text is None or not self.wanted():
                continue
            data = text.encode()
            try:
                async with self.part.stream("clip", CLIP_LIMIT, op="set", size=len(data)) as (_, writer, answer):
                    writer.write(data)
                    await asyncio.wait_for(writer.drain(), CLIP_LIMIT)
                    m = await asyncio.wait_for(asyncio.shield(answer), CLIP_LIMIT)
                    if not (isinstance(m, dict) and m.get("ok") is True):
                        code = m.get("error") if isinstance(m, dict) else None
                        if code != "locked":            # a locked phone is not a fault
                            log("clip_refused", reason(code))
            except Fail as e:
                if e.code != "locked":
                    log("clip_failed", "to_phone", e.code)
            except (OSError, asyncio.TimeoutError) as e:
                log("clip_failed", "to_phone", type(e).__name__)
            await asyncio.sleep(0.2)             # many copies in a row: the newest one goes

    def phone_changed(self):
        if self.on:
            self.read_now.set()

    async def from_phone(self):
        while True:
            await self.read_now.wait()
            self.read_now.clear()
            try:
                async with self.part.stream("clip", CLIP_LIMIT, op="read") as (reader, _, _a):
                    async with asyncio.timeout(CLIP_LIMIT):
                        size = json.loads(await reader.readline()).get("size")
                        if type(size) is not int or not 0 < size <= CLIP_MAX:
                            raise Fail("failed")
                        text = (await reader.readexactly(size)).decode("utf-8")
                if self.part.svc.locked() is False and self.wanted():     # the lock is looked at again here
                    self.expect = (text, time.monotonic() + ECHO_LIFE)
                    await self.copy(text.encode(), "text/plain;charset=utf-8")
            except Fail:
                pass                              # locked, sensitive, empty or gone by now
            except (OSError, ValueError, AttributeError, RecursionError, asyncio.TimeoutError,
                    asyncio.IncompleteReadError) as e:
                log("clip_failed", "from_phone", type(e).__name__)
            await asyncio.sleep(0.2)             # a phone that never stops saying "changed" is paced

    async def give(self, text):
        """A text onto the clipboard here, by the user's click, and not back to the phone."""
        if self.part.svc.locked() is not False:
            return False
        self.expect = (text, time.monotonic() + ECHO_LIFE)
        return await self.copy(text.encode(), "text/plain;charset=utf-8")

    async def copy(self, data, mime):
        """data is bytes or an open file. It goes in as input, never as an argument, and nothing is ever cleared."""
        if not WL_COPY:
            return False
        try:
            given = isinstance(data, bytes)
            p = await asyncio.create_subprocess_exec(
                WL_COPY, "--type", mime, stdin=asyncio.subprocess.PIPE if given else data,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            if given:
                await asyncio.wait_for(p.communicate(data), 5)
            else:
                await asyncio.wait_for(p.wait(), 10)
            return p.returncode == 0
        except (OSError, asyncio.TimeoutError):
            log("clip_copy_failed")
            return False

    def too_big(self, target, mime):
        """A picture larger than CLIP_PICTURE is saved and not copied. A PDF goes as its address only."""
        if not mime.startswith("image/"):
            return False
        try:
            return target.stat().st_size > CLIP_PICTURE
        except OSError:
            return False

    async def copy_file(self, target, mime):
        """A picture goes on the clipboard as a picture, a PDF as a file. Only when the computer is unlocked."""
        if self.part.svc.locked() is not False:
            return False
        if mime == "application/pdf":
            return await self.copy((target.as_uri() + "\r\n").encode(), "text/uri-list")
        try:
            with open(target, "rb") as f:
                return await self.copy(f, mime)
        except OSError:
            return False
