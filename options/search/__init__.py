# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Find photos in the phone's Gallery by what is in them.

The word is kept only in memory while a search or its answer is here: never in the state, a log line, a preview name
or a command argument. One search runs at a time; a newer word waits and replaces an older queued one. The list and
its previews under RUN/search go on close, lock, a lost phone, stop, or ten minutes after the last answer."""
import asyncio
import contextlib
import shutil
from pathlib import Path

import common
import files
from common import log
from parts import Part

WORD_MOST = 60
IDLE = 600                              # seconds after the last answer that the list and previews stay

TEXT = {
    "locked": "Unlock this computer first.",
    "bad_word": "Type one or two words, like receipt.",
    "phone_locked": "Unlock your phone to search its photos.",
    "missing": "Your phone's Gallery can't search from here.",
    "no_route": "Can't reach your phone. Check that it's on and nearby.",
    "failed": "Couldn't search your phone's photos. Try again.",
    "old": common.LINK_TEXT["phone_old"],
}


def words(value):
    """One line of 1 to 60 code points, trimmed, with no control, direction or half character."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s or len(s) > WORD_MOST:
        return None
    if any((ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029"
            or "\u202a" <= c <= "\u202e" or "\u2066" <= c <= "\u2069" or "\ud800" <= c <= "\udfff")
           for c in s):
        return None
    return s


class Option(Part):
    COMMANDS = ("search",)

    def __init__(self, svc):
        super().__init__(svc)
        self.open = False
        self.state_name = "idle"
        self.items = []
        self.error = None
        self.total = None
        self.more = False
        self.want = None                # the newest queued word, or None
        self.task = None                # the one runner task
        self.old = []                   # cancelled runners waited for before the next search
        self.idle = None                # 10-minute timer after an answer

    # ---------- what the service and other parts call

    def names(self):
        return ["search"] if self.svc.option("search") and "search" in self.svc.link.can["bridge"] else []

    def state(self):
        if not self.svc.option("search"):
            return {"search": None}
        if self.svc.locked() is not False:
            self._clear(close=True, drop=True)
        return {"search": self._shown()}

    def photo(self, item):
        """{"id", "kind", "name"} for an item in the current list, never while locked."""
        if self.svc.locked() is not False:
            return None
        for x in self.items:
            if x.get("id") == item:
                return {"id": x["id"], "kind": x["kind"], "name": x["name"]}
        return None

    def photos_close(self):
        """Core photos refresh: end the search, the list and its previews, and close the line."""
        self._clear(close=True, drop=True)
        self.svc.publish()
        return True

    def locked_changed(self):
        if self.svc.locked() is not False:
            self._clear(close=True, drop=True)
            self.svc.publish()

    def disconnected(self, side):
        if side != "bridge":
            return
        running = (self.state_name == "loading" or self.want is not None
                   or (self.task is not None and not self.task.done()))
        self._clear(close=True, drop=True)
        if running:
            self.state_name = "error"
            self.error = {"code": "no_route", "text": TEXT["no_route"]}
            self._note("failed")
        self.svc.publish()

    async def stop(self):
        self._cancel_timer()
        self._cancel_task()
        waiting = [t for t in self.old if not t.done()]
        self.old = []
        self.open = False
        self.state_name = "idle"
        self.items = []
        self.error = None
        self.total = None
        self.more = False
        self._drop_previews()
        for t in waiting:
            t.cancel()
        if waiting:
            await asyncio.gather(*waiting, return_exceptions=True)

    def command(self, cmd, said=None):
        match cmd:
            case ["search", "open"]:
                return self.open_line()
            case ["search", "close"]:
                return self.close_line()
            case ["search"]:
                return self.search(said)
        return False, "That command wasn't understood."

    # ---------- commands

    def _ready_why(self):
        if not self.svc.link.connected():
            return TEXT["no_route"]
        if "search" not in self.svc.link.can["bridge"]:
            return TEXT["old"]
        return None

    def open_line(self):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        why = self._ready_why()
        if why is not None:
            return False, why
        if not self.open:
            self._clear(close=True, drop=True)
            self.open = True
            self.svc.publish()
        return True, ""

    def close_line(self):
        if self.svc.locked() is not False:
            return False, TEXT["locked"]
        had = (self.state_name != "idle" or bool(self.items) or self.error is not None
               or self.want is not None or (self.task is not None and not self.task.done()))
        self._clear(close=True, drop=True)
        self.svc.publish()
        if had:
            part = self.svc.part("files")
            if part is not None:
                part.refresh()             # the newest photos come back; photos_close keeps this from looping
        return True, ""

    def search(self, said):
        if self.svc.locked() is not False:
            self._note("locked")
            return False, TEXT["locked"]
        word = words(said)
        if word is None:
            self._note("bad_word")
            return False, TEXT["bad_word"]
        why = self._ready_why()
        if why is not None:
            self._note("failed")
            return False, why
        if not self.open:
            self._clear(close=True, drop=True)
            self.open = True
        self.want = word
        self.state_name = "loading"
        self.error = None
        self._cancel_timer()
        self.svc.publish()
        self._spawn()
        return True, ""

    # ---------- one runner: one request at a time, only the newest word runs

    def _spawn(self):
        if self.task is not None and not self.task.done():
            return
        old = [t for t in self.old if not t.done()]
        self.old = []
        self.task = self.svc.spawn(self._run(old))

    def _cancel_task(self):
        task, self.task = self.task, None
        self.want = None
        if task is not None and not task.done():
            task.cancel()
            self.old.append(task)

    def _cancel_timer(self):
        if self.idle is not None:
            self.idle.cancel()
            self.idle = None

    def _schedule_idle(self):
        self._cancel_timer()
        self.idle = asyncio.get_running_loop().call_later(IDLE, self._forget)

    def _forget(self):
        self.idle = None
        self._clear(close=True, drop=True)
        self.svc.publish()

    async def _run(self, old):
        try:
            for t in old:
                await asyncio.gather(t, return_exceptions=True)
            while self.want is not None:
                word, self.want = self.want, None
                await self._one(word)
        except asyncio.CancelledError:
            raise
        finally:
            if self.task is asyncio.current_task():
                self.task = None

    async def _one(self, word):
        code = None
        items, total, more = [], None, False
        part = self.svc.part("files")
        try:
            if part is None:
                raise files.Fail("failed")
            items, total, more = await part.photos_from("search", word)
        except asyncio.CancelledError:
            raise
        except files.Fail as e:
            code = e.code
        except Exception:
            code = "failed"
        if self.svc.locked() is not False:
            return
        if self.want is not None:
            return                              # a newer word is queued: this answer is not looked at
        if code is not None:
            self._failed(code)
        else:
            self._done(items, total, more)

    def _done(self, items, total, more):
        self.state_name = "ready"
        self.items = list(items)
        self.total = total if type(total) is int and 0 <= total <= files.MAX_TOTAL else None
        self.more = more is True
        self.error = None
        self._prune_previews()
        self._note("ok" if self.items else "none")
        self._schedule_idle()
        self.svc.publish()

    def _failed(self, code):
        text = TEXT["failed"]
        log_code = "failed"
        shown_code = "failed"
        if code == "locked":
            text, log_code, shown_code = TEXT["phone_locked"], "locked", "locked"
        elif code == "missing":
            text, log_code, shown_code = TEXT["missing"], "missing", "missing"
        elif code == "no_route":
            text, shown_code = TEXT["no_route"], "no_route"
        elif code == "unknown_verb":
            text = TEXT["old"]
        elif code == "busy":
            log_code, shown_code = "busy", "busy"
        elif code == "bad_word":
            text, log_code, shown_code = TEXT["bad_word"], "bad_word", "bad_word"
        self.state_name = "error"
        self.items = []
        self.error = {"code": shown_code, "text": text}
        self.total = None
        self.more = False
        self._drop_previews()
        self._note(log_code)
        self._schedule_idle()
        self.svc.publish()

    # ---------- state, previews and the log

    def _shown(self):
        error = dict(self.error) if isinstance(self.error, dict) else None
        return {
            "open": bool(self.open),
            "state": self.state_name,
            "items": [dict(x) for x in self.items],
            "error": error,
            "total": self.total,
            "more": bool(self.more),
        }

    def _clear(self, close=False, drop=False):
        self._cancel_timer()
        self._cancel_task()
        self.want = None
        if close:
            self.open = False
        self.state_name = "idle"
        self.items = []
        self.error = None
        self.total = None
        self.more = False
        if drop:
            self._drop_previews()

    def _folder(self):
        return common.RUN / "search"

    def _drop_previews(self):
        folder = self._folder()
        with contextlib.suppress(OSError):
            if folder.is_symlink() or folder.is_file():
                folder.unlink()
            else:
                shutil.rmtree(folder, ignore_errors=True)

    def _prune_previews(self):
        folder = self._folder()
        if not folder.is_dir():
            return
        keep = {Path(x["thumb"]).name for x in self.items if isinstance(x.get("thumb"), str) and x["thumb"]}
        with contextlib.suppress(OSError):
            for p in folder.iterdir():
                if p.name not in keep and not p.is_dir():
                    p.unlink()

    def _note(self, code):
        log("option_note", "search", "find", code)
