#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The search option's computer side: state and list, search opens the line, the newest word wins and an older
answer is thrown away, errors and their sentences, previews only at RUN/search/(img|doc)-N.jpg and dropped on close,
lock, a lost phone, stop and 10 minutes after an answer, photos refresh cancels a search in flight, option list fetch
works with the core photos switch off, and the word is in no state, log or file name. Breaks checked: a word kept,
an old answer overwriting a newer one, a list left while locked or after stop, previews left, a search surviving
photos refresh, Gallery error text passed on."""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import _files_phone as FP  # noqa: E402
import files  # noqa: E402

UNIT = Path(tempfile.mkdtemp(prefix="option-search-unit-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(UNIT / sub)

folder = L.SRC / "options" / "search"
import parts  # noqa: E402
parts.load_file("option_search_service_unit", folder / "__init__.py", "Option", folder)
M = sys.modules["option_search_service_unit"]
import common  # noqa: E402

WORD = "zqmadeup"


class FakeFiles:
    def __init__(self):
        self.calls = []
        self.answers = []           # (word, items, total, more) or exception per call
        self.started = asyncio.Event()
        self.release = None
        self.wrote = []
        self.refreshes = 0

    def refresh(self):
        self.refreshes += 1
        return True, ""

    async def photos_from(self, name, word):
        self.calls.append((name, word))
        self.started.set()
        if self.release is not None:
            await self.release.wait()
        answer = self.answers.pop(0) if self.answers else ([], 0, False)
        if isinstance(answer, Exception):
            raise answer
        _, items, total, more = answer
        folder = common.RUN / "search"
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for iid in items:
            p = folder / (iid.replace(":", "-") + ".jpg")
            p.write_bytes(b"\xff\xd8\xff\xd9")
            p.chmod(0o600)
            self.wrote.append(p)
            out.append({"id": iid, "kind": "image", "name": "Made up.jpg", "when": 1700000000, "thumb": str(p)})
        return out, total, more


class FakeLink:
    def __init__(self, can=("search",), connected=True):
        self.can = {"bridge": frozenset(can)}
        self._connected = connected

    def connected(self):
        return self._connected


class FakeSvc:
    def __init__(self):
        self.files = FakeFiles()
        self.link = FakeLink()
        self.published = 0
        self.locked_val = False
        self.option_val = True
        self.tasks = []

    def option(self, name):
        return self.option_val if name == "search" else False

    def locked(self):
        return self.locked_val

    def publish(self):
        self.published += 1

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(t)
        return t

    def part(self, name):
        return self.files if name == "files" else None


def item_state(s):
    return s["search"]


async def unit_cases():
    # opening, search, photo, photos_close, preview pruning and stop
    svc = FakeSvc()
    o = M.Option(svc)
    L.check("at rest: no timer, idle state, no word",
            o.idle is None and o.state()["search"] == {"open": False, "state": "idle", "items": [], "error": None,
                                                       "total": None, "more": False}, o.state())
    ok, text = o.command(["search", "open"])
    L.check("search open opens the line idle", ok and text == "" and item_state(o.state())["open"] is True
            and item_state(o.state())["state"] == "idle", o.state())
    svc.files.answers = [("receipt", ["img:1", "doc:2"], 2, True)]
    ok, text = o.command(["search"], " receipt ")
    s = item_state(o.state())
    await asyncio.sleep(0.02)
    L.check("search sets loading at once with the word trimmed and sent as a field",
            ok and s["state"] == "loading" and svc.files.calls == [("search", "receipt")], (ok, s, svc.files.calls))
    await asyncio.sleep(0.05)
    s = item_state(o.state())
    previews = sorted(p.name for p in (common.RUN / "search").iterdir())
    L.check("an answer gives items, total and more in the state",
            s["state"] == "ready" and [x["id"] for x in s["items"]] == ["img:1", "doc:2"]
            and s["total"] == 2 and s["more"] is True and s["error"] is None, s)
    L.check("previews live only at RUN/search/(img|doc)-N.jpg",
            previews == ["doc-2.jpg", "img-1.jpg"], previews)
    L.check("the word is in no state or preview name",
            "receipt" not in json.dumps(o.state())
            and all("receipt" not in p.name for p in (common.RUN / "search").iterdir()), o.state())
    L.check("photo() gives the listed item and refuses another",
            o.photo("img:1") == {"id": "img:1", "kind": "image", "name": "Made up.jpg"}
            and o.photo("img:9") is None, o.photo("img:1"))
    L.check("photos_close returns True, cancels, clears the list and previews and closes the line",
            o.photos_close() is True and item_state(o.state()) == {
                "open": False, "state": "idle", "items": [], "error": None, "total": None, "more": False}
            and not (common.RUN / "search").exists(), (o.state(), (common.RUN / "search").exists()))

    # search close asks the core photos part to refresh only when a search was shown
    svc = FakeSvc()
    svc.files.answers = [("receipt", ["img:1"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "receipt")
    await asyncio.sleep(0.03)
    ok, text = o.command(["search", "close"])
    L.check("break: a service close after a shown search asks the core for photos refresh once",
            ok and svc.files.refreshes == 1 and item_state(o.state())["state"] == "idle", (ok, svc.files.refreshes))
    o.command(["search", "open"])
    ok, text = o.command(["search", "close"])
    L.check("close with the line open idle asks for no photos refresh",
            ok and svc.files.refreshes == 1, svc.files.refreshes)

    # the newest word wins; the older answer is thrown away unseen; queued words in between do not run
    svc = FakeSvc()
    svc.files.release = asyncio.Event()
    svc.files.answers = [("first", ["img:1"], 1, False), ("third", ["img:3"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "first")
    await svc.files.started.wait()
    o.command(["search"], "second")
    o.command(["search"], "third")
    svc.files.release.set()
    await asyncio.sleep(0.1)
    s = item_state(o.state())
    L.check("a newer word wins and the older answer is not shown",
            s["state"] == "ready" and [x["id"] for x in s["items"]] == ["img:3"], s)
    L.check("only the newest queued word ran (not the one replaced meanwhile)",
            [w for _, w in svc.files.calls] == ["first", "third"], svc.files.calls)

    # errors and sentences
    for fail, code, text in ((files.Fail("locked"), "locked", M.TEXT["phone_locked"]),
                             (files.Fail("missing"), "missing", M.TEXT["missing"]),
                             (files.Fail("no_route"), "no_route", M.TEXT["no_route"]),
                             (files.Fail("busy"), "busy", M.TEXT["failed"]),
                             (files.Fail("bad_word"), "bad_word", M.TEXT["bad_word"]),
                             (RuntimeError("Gallery said zqmadeup"), "failed", M.TEXT["failed"])):
        svc = FakeSvc()
        svc.files.answers = [fail]
        o = M.Option(svc)
        o.command(["search", "open"])
        o.command(["search"], "thing")
        await asyncio.sleep(0.03)
        s = item_state(o.state())
        L.check(f"a {code} failure gives the documented sentence and no Gallery words",
                s["state"] == "error" and s["error"] == {"code": code, "text": text}
                and "zqmadeup" not in json.dumps(o.state()), s)

    # locked computer: state and list cleared, previews dropped, commands refused
    svc = FakeSvc()
    svc.files.answers = [("secret", ["img:1"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "secret")
    await asyncio.sleep(0.03)
    L.check("a list stands before locking", bool(item_state(o.state())["items"]))
    svc.locked_val = True
    o.locked_changed()
    L.check("break: a lock clears open, state, items, error, total and more and drops previews",
            item_state(o.state()) == {"open": False, "state": "idle", "items": [], "error": None,
                                      "total": None, "more": False}
            and not (common.RUN / "search").exists(), o.state())
    for cmd in (["search", "open"], ["search", "close"], ["search"]):
        ok, text = o.command(cmd, "secret" if cmd == ["search"] else None)
        L.check(f"a command while locked is refused: {cmd}",
                not ok and text == M.TEXT["locked"], (ok, text))
    svc.locked_val = False

    # lock during a search cancels it and keeps nothing
    svc = FakeSvc()
    svc.files.release = asyncio.Event()
    svc.files.answers = [("secret", ["img:1"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "secret")
    await svc.files.started.wait()
    svc.locked_val = True
    o.locked_changed()
    svc.files.release.set()
    await asyncio.sleep(0.05)
    L.check("break: a search in flight does not put a list back after a lock",
            item_state(o.state())["state"] == "idle" and not item_state(o.state())["items"]
            and not (common.RUN / "search").exists(), o.state())
    svc.locked_val = False

    # disconnected: a search in flight gives the no-route error and closes; an idle one says nothing
    svc = FakeSvc()
    svc.files.release = asyncio.Event()
    svc.files.answers = [("secret", ["img:1"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "secret")
    await svc.files.started.wait()
    o.disconnected("bridge")
    s = item_state(o.state())
    L.check("break: losing the phone during a search sets the no-route error and closes the line",
            s["open"] is False and s["state"] == "error" and s["error"] == {"code": "no_route",
                                                                           "text": M.TEXT["no_route"]}
            and not (common.RUN / "search").exists(), s)
    svc.files.release.set()
    svc2 = FakeSvc()
    o2 = M.Option(svc2)
    o2.command(["search", "open"])
    o2.disconnected("bridge")
    L.check("losing the phone with no search running closes the line and says nothing in the state",
            item_state(o2.state()) == {"open": False, "state": "idle", "items": [], "error": None,
                                      "total": None, "more": False}, o2.state())

    # 10 minutes: idle timer forgets the line, list and previews; no timer at rest
    svc = FakeSvc()
    svc.files.answers = [("secret", ["img:1"], 1, False)]
    o = M.Option(svc)
    old_idle = M.IDLE
    M.IDLE = 0.08
    try:
        L.check("break: no timer exists at rest", o.idle is None)
        o.command(["search", "open"])
        o.command(["search"], "secret")
        await asyncio.sleep(0.04)
        L.check("the timer is set after an answer and the list is still here", o.idle is not None
                and bool(item_state(o.state())["items"]), o.state())
        await asyncio.sleep(0.12)
        L.check("break: the 10-minute timer forgets the line, list and previews",
                item_state(o.state()) == {"open": False, "state": "idle", "items": [], "error": None,
                                          "total": None, "more": False}
                and not (common.RUN / "search").exists(), o.state())
    finally:
        M.IDLE = old_idle

    # stop clears the list, previews, timer and a running task
    svc = FakeSvc()
    svc.files.release = asyncio.Event()
    svc.files.answers = [("secret", ["img:1"], 1, False)]
    o = M.Option(svc)
    o.command(["search", "open"])
    o.command(["search"], "secret")
    await svc.files.started.wait()
    await o.stop()
    L.check("break: stop cancels a search, clears the list and previews and leaves no timer",
            item_state(o.state())["state"] == "idle" and not item_state(o.state())["items"]
            and not (common.RUN / "search").exists() and o.idle is None, o.state())
    svc.files.release.set()
    await asyncio.sleep(0.05)
    L.check("break: no list comes back after stop", not item_state(o.state())["items"], o.state())


asyncio.run(unit_cases())


# ---------- the real service, a stand-in phone

class FindPhone(FP.Phone):
    def __init__(self, box, can=("open-link", "photos", "get", "search"), **kw):
        super().__init__(box, **kw)
        self.can = can
        self.mode = "ok"
        self.find_words = []
        self.items = [("img:1", "image", "Found.jpg"), ("doc:2", "pdf", "Paper.pdf")]
        self.total, self.more = 2, True
        self.hold_for = None
        self.hold = threading.Event()
        self.started = threading.Event()
        self.first_sent = threading.Event()
        self.photo_lists = 0

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "hello":
            r = FP.Phone.answer(self, m)
            r["sdk"] = 36
            r["can"] = list(self.can)
            return r
        if m.get("do") == "photos":
            self.photo_lists += 1
            return super().answer(m)
        if m.get("do") == "find":
            self.find_words.append(m.get("word"))
            if self.mode in ("locked", "missing", "busy"):
                return {"re": m["id"], "ok": False, "error": self.mode}
            threading.Thread(target=self.work_find, args=(m,), daemon=True).start()
            return {"re": m["id"], "ok": True, "count": len(self.items), "total": self.total}
        return super().answer(m)

    def verb_get(self, m):
        self.got.append(m["item"])
        return FP.Phone.verb_get(self, m)

    def work_find(self, m):
        try:
            self.started.set()
            if self.hold_for == m.get("word"):
                self.hold.wait(10)
            sock = self.dial_data(m["ticket"])
            try:
                for item, kind, name in self.items:
                    thumb = b"\xff\xd8\xff\xd9"
                    line = {"id": item, "kind": kind, "name": name, "when": 1700000000, "thumb": len(thumb)}
                    sock.sendall(json.dumps(line).encode() + b"\n" + thumb)
                    self.first_sent.set()
                end = {"end": True, "more": self.more}
                if self.mode != "bad_total":
                    end["total"] = self.total
                sock.sendall(json.dumps(end).encode() + b"\n")
            finally:
                sock.close()
        except OSError:
            pass


box = L.Box(settings={"on": {"search": True, "photos": True}}).start()
ph = None
try:
    box.cli("locked", "no")
    ph = FindPhone(box).dial()
    L.check("search is ready with a phone whose bridge says search",
            bool(box.wait_state(lambda s: "search" in (s.get("ready") or []), 8)),
            box.state() and box.state().get("ready"))
    ok, text = box.command(["search", "open"])
    L.check("search open is accepted", ok and text == "", (ok, text))
    L.check("opening gives open true, idle, empty items",
            bool(box.wait_state(lambda s: (s.get("search") or {}).get("open") is True
                                and s["search"]["state"] == "idle" and s["search"]["items"] == [], 5)),
            box.state() and box.state().get("search"))

    ok, text = box.command(["search"], WORD)
    L.check("search opens/starts with the word as input", ok and text == "", (ok, text))
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready", 8)
    L.check("the answer is listed with 24 at most, total and more",
            bool(s) and [x["id"] for x in s["search"]["items"]] == ["img:1", "doc:2"]
            and s["search"]["total"] == 2 and s["search"]["more"] is True and s["search"]["error"] is None,
            s and s.get("search"))
    folder = box.run_dir / "pocketside" / "search"
    names = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    L.check("previews land only at RUN/search/(img|doc)-N.jpg, mode 600",
            names == ["doc-2.jpg", "img-1.jpg"]
            and all(re.fullmatch(r"(img|doc)-[0-9]{1,18}\.jpg", n) for n in names)
            and all((folder / n).stat().st_mode & 0o777 == 0o600 for n in names), names)
    L.check("break: the word is in no state, log, error or file name",
            WORD not in json.dumps(box.state()) and WORD not in box.log()
            and not any(WORD in p.name for p in box.run_dir.rglob("*")),
            (box.log()[-200:], s and s.get("search")))
    L.check("search writes only the closed log words, no counts or word",
            "option search: find ok" in box.log() and re.search(r"option search: find ok \d", box.log()) is None,
            box.log()[-300:])

    # option list fetch with the core photos switch off (second box below)

    # invalid words
    for bad in ("x" * 61, "a\x07b", "a\u202eb"):
        ok, text = box.command(["search"], bad)
        L.check(f"break: an invalid word is refused: {json.dumps(bad)[:16]}",
                not ok and text == files.TEXT["bad_word"] and WORD not in box.log(),
                (ok, text))
    L.check("a refused invalid word logs bad_word, never the word",
            "option search: find bad_word" in box.log() and "a\u202eb" not in box.log(), box.log()[-300:])

    # phone locked, Gallery missing, bad total: state error sentences, no Gallery words
    ph.mode = "locked"
    ok, text = box.command(["search"], WORD)
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "error"
                       and s["search"]["error"]["code"] == "locked", 8)
    L.check("a locked phone is the locked sentence, line stays open, previews gone",
            ok and bool(s) and s["search"]["error"]["text"] == "Unlock your phone to search its photos."
            and s["search"]["open"] is True and not folder.exists(), s and s.get("search"))
    ph.mode = "missing"
    box.command(["search"], WORD)
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("error") or {}).get("code") == "missing", 8)
    L.check("a Gallery that cannot search says so",
            bool(s) and s["search"]["error"]["text"] == "Your phone's Gallery can't search from here." and
            "option search: find missing" in box.log(), s and s.get("search"))
    ph.mode = "bad_total"
    box.command(["search"], WORD)
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "error"
                       and (s["search"].get("error") or {}).get("code") == "failed", 8)
    L.check("break: a bad total is failed with the documented sentence and no items",
            bool(s) and s["search"]["error"]["text"] == "Couldn't search your phone's photos. Try again."
            and s["search"]["items"] == [] and "option search: find failed" in box.log(), s and s.get("search"))
    ph.mode = "ok"

    # newest word wins over an older answer (service)
    ph.items = [("img:5", "image", "First.jpg")]
    ph.total, ph.more = 1, False
    ph.find_words = []
    ph.hold_for = "first"
    ph.hold.clear()
    ph.started.clear()
    box.command(["search"], "first")
    L.check("the first search starts and waits on the phone", ph.started.wait(5))
    ph.items = [("img:6", "image", "Second.jpg")]
    box.command(["search"], "second")
    ph.hold.set()
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready"
                       and [x["id"] for x in s["search"]["items"]] == ["img:6"], 8)
    L.check("break: the older answer is thrown away unseen and the newest word's list stands",
            bool(s) and ph.find_words == ["first", "second"], (s and s.get("search"), ph.find_words))
    ph.hold_for = None
    ph.items = [("img:1", "image", "Found.jpg"), ("doc:2", "pdf", "Paper.pdf")]
    ph.total, ph.more = 2, True

    # photos refresh cancels a search in flight through photos_close
    ph.hold_for = "heldword"
    ph.hold.clear()
    ph.started.clear()
    box.command(["search"], "heldword")
    L.check("a held search starts", ph.started.wait(5))
    L.until(5, lambda: folder.exists() and any(folder.iterdir()))
    ok, text = box.command(["photos", "refresh"])
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "idle"
                       and s["search"]["open"] is False and s["search"]["items"] == [], 8)
    L.check("break: photos refresh calls photos_close first and cancels the search and its previews",
            bool(s) and not folder.exists() and "search" in box.state()["ready"], (ok, text, s and s.get("search")))
    ph.hold.set()
    ph.hold_for = None
    ok, text = box.command(["photos", "refresh"])
    L.until(8, lambda: (box.state() or {}).get("photos", {}).get("state") == "ready")

    # photo fetch of a found item works through the core with its option list
    box.command(["search"], WORD)
    box.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready"
                   and [x["id"] for x in s["search"]["items"]] == ["img:1", "doc:2"], 8)
    ph.stock = {"img:1": ("Found.jpg", "image/jpeg", b"example-image-bytes")}
    ph.got = []
    ok, text = box.command(["photo", "fetch", "img:1"])
    L.check("an item of the search list is fetched through photo fetch",
            ok and L.until(8, lambda: "img:1" in ph.got), (ok, text, ph.got))
    ok, text = box.command(["photo", "get", "img:99"])
    L.check("an id not in the list is not_listed", not ok and text == files.TEXT["not_listed"], (ok, text))

    # search close: line and list gone, previews dropped, and the core newest photos are refreshed once
    before_lists = ph.photo_lists
    ok, text = box.command(["search", "close"])
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "idle"
                       and s["search"]["open"] is False, 5)
    reloaded = L.until(8, lambda: ph.photo_lists == before_lists + 1
                       and ((box.state() or {}).get("photos") or {}).get("state") == "ready")
    L.check("search close closes the line, clears the list and drops previews",
            ok and bool(s) and s["search"]["items"] == [] and not folder.exists(), s and s.get("search"))
    L.check("break: search close asks the core for photos refresh once and reloads the newest list",
            bool(reloaded) and ph.photo_lists == before_lists + 1,
            (ph.photo_lists - before_lists, box.state() and box.state().get("photos")))
    before_lists = ph.photo_lists
    box.command(["search", "open"])
    ok, text = box.command(["search", "close"])
    await_none = L.until(0.4, lambda: ph.photo_lists != before_lists)
    L.check("closing a line that never searched asks for no photos refresh",
            ok and not await_none and ph.photo_lists == before_lists, ph.photo_lists - before_lists)

    # lock clears state and refuses commands
    box.command(["search", "open"])
    box.command(["search"], WORD)
    box.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready", 8)
    box.cli("locked", "yes")
    s = box.wait_state(lambda s: (s.get("search") or {}).get("open") is False
                       and s["search"]["items"] == [] and s["search"]["state"] == "idle", 5)
    L.check("break: a locked computer clears open, state, items and previews",
            bool(s) and s["search"]["error"] is None and s["search"]["total"] is None
            and s["search"]["more"] is False and not folder.exists(), s and s.get("search"))
    for cmd in (["search", "open"], ["search", "close"], ["search"]):
        ok, text = box.command(cmd, WORD if cmd == ["search"] else None)
        L.check(f"a command while the computer is locked is refused: {cmd}",
                not ok and text == "Unlock this computer first.", (ok, text))
    box.cli("locked", "no")
    box.wait_state(lambda s: s.get("ready") is not None, 5)

    # phone going away during a search
    ph.hold_for = "awayword"
    ph.hold.clear()
    ph.started.clear()
    box.command(["search"], "awayword")
    L.check("the search before the phone goes starts", ph.started.wait(5))
    ph.close()
    s = box.wait_state(lambda s: (s.get("search") or {}).get("state") == "error"
                       and ((s["search"].get("error") or {}).get("code") == "no_route"), 8)
    L.check("break: losing the phone during a search gives no_route, closes the line and drops previews",
            bool(s) and s["search"]["error"]["text"] == "Can't reach your phone. Check that it's on and nearby."
            and s["search"]["open"] is False and not folder.exists(), s and s.get("search"))
    ph.hold.set()
    L.check("no search is ready while the phone is away",
            "search" not in (box.state() or {}).get("ready", []), box.state() and box.state().get("ready"))
    ok, text = box.command(["search", "open"])
    L.check("search open while the phone is away says it cannot reach the phone",
            not ok and text == "Can't reach your phone. Check that it's on and nearby.", (ok, text))

    # older phone part: connected, but the bridge does not offer search
    ph2 = FindPhone(box, can=("open-link", "photos", "get")).dial()
    box.wait_state(lambda s: s["phone"]["bridge"] and "search" not in (s.get("ready") or []), 8)
    ok, text = box.command(["search", "open"])
    L.check("break: an older phone part is not ready and commands say the core phone_old sentence",
            not ok and text == "Your phone's copy of Pocketside needs an update. Run pocketside update.",
            (ok, text, box.state() and box.state().get("ready")))
    ok, text = box.command(["search"], WORD)
    L.check("an older phone part refuses search with the core phone_old sentence",
            not ok and text == "Your phone's copy of Pocketside needs an update. Run pocketside update.", (ok, text))
    ph2.close()
finally:
    if ph is not None:
        ph.close()
    box.close()

# option list fetch with the core photos switch off
box2 = L.Box(settings={"on": {"search": True, "photos": False}}).start()
ph3 = None
try:
    box2.cli("locked", "no")
    ph3 = FindPhone(box2).dial()
    box2.wait_state(lambda s: "search" in (s.get("ready") or []), 8)
    box2.command(["search"], WORD)
    s = box2.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready", 8)
    ph3.stock = {"img:1": ("Found.jpg", "image/jpeg", b"example-image-bytes")}
    ph3.got = []
    ok, text = box2.command(["photo", "fetch", "img:1"])
    L.check("break: an option's found item is fetched while the core photos switch is off",
            bool(s) and "photos" not in s.get("ready", []) and ok
            and L.until(8, lambda: "img:1" in ph3.got), (ok, text, ph3.got))
    ok, text = box2.command(["photo", "get", "img:99"])
    L.check("an unknown id is still not_listed", not ok and text == files.TEXT["not_listed"], (ok, text))
finally:
    if ph3 is not None:
        ph3.close()
    box2.close()

shutil.rmtree(UNIT, ignore_errors=True)
L.finish()
