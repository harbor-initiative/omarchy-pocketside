# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""files.Part.photos_from asks find on its own stream with the word only as a field, checks previews into
RUN/<name>/(img|doc)-N.jpg mode 600, maps errors and refuses bad words/concurrent calls; photo get/fetch works for an
option's list while photos is off; unknown ids are not_listed; photos refresh closes a part's search first."""
import asyncio
import json
import os
import re
import sys
import threading
import time
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import files  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="corec-find-"))
OPT = ROOT / "search"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "search", "title": "Find a photo", "says": "Search the phone's photos.", "phone": True, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "import shutil\n"
    "import common\n"
    "import files\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('search',)\n"
    "    def __init__(self, svc):\n"
    "        super().__init__(svc)\n"
    "        self.task = None\n"
    "        self.d = {'state': 'idle', 'items': [], 'total': None, 'more': False, 'code': None, 'closed': 0}\n"
    "    def state(self):\n"
    "        return {'search': dict(self.d)}\n"
    "    def command(self, cmd, said):\n"
    "        if cmd == ['search']:\n"
    "            if self.task and not self.task.done():\n"
    "                return False, 'busy'\n"
    "            self.task = self.svc.spawn(self.run(said))\n"
    "            return True, ''\n"
    "        return super().command(cmd, said)\n"
    "    async def run(self, word):\n"
    "        self.d.update(state='loading', code=None, items=[], total=None, more=False)\n"
    "        self.svc.publish()\n"
    "        try:\n"
    "            items, total, more = await self.svc.part('files').photos_from('search', word)\n"
    "        except files.Fail as e:\n"
    "            self.d.update(state='error', code=e.code)\n"
    "            self.svc.publish()\n"
    "            return\n"
    "        except Exception as e:\n"
    "            self.d.update(state='error', code=type(e).__name__)\n"
    "            self.svc.publish()\n"
    "            return\n"
    "        self.d.update(state='ready', items=items, total=total, more=more)\n"
    "        self.svc.publish()\n"
    "    def photo(self, item):\n"
    "        for x in self.d.get('items') or []:\n"
    "            if x['id'] == item:\n"
    "                return {'id': x['id'], 'kind': x['kind'], 'name': x['name']}\n"
    "        return None\n"
    "    def photos_close(self):\n"
    "        if self.task and not self.task.done():\n"
    "            self.task.cancel()\n"
    "        self.task = None\n"
    "        shutil.rmtree(common.RUN / 'search', ignore_errors=True)\n"
    "        self.d.update(state='closed', items=[], total=None, more=False)\n"
    "        self.d['closed'] = self.d.get('closed', 0) + 1\n"
    "        self.svc.publish()\n"
    "        return True\n"
    "    async def stop(self):\n"
    "        if self.task:\n"
    "            self.task.cancel()\n"
    "        shutil.rmtree(common.RUN / 'search', ignore_errors=True)\n")


class FindPhone(P.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.find_msg = None
        self.mode = "ok"
        self.items = [("img:1", "image", "Found.jpg"), ("doc:2", "pdf", "Paper.pdf")]
        self.total, self.more = 2, True
        self.got = []
        self.hold = None
        self.first_sent = threading.Event()

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["can"] = ["open-link", "newest", "clip", "put", "get", "search"]
            return r
        if do == "find":
            self.find_msg = m
            if self.mode in ("locked", "missing", "busy"):
                return {"re": m["id"], "ok": False, "error": self.mode}
            threading.Thread(target=self.work_find, args=(m,), daemon=True).start()
            return {"re": m["id"], "ok": True, "count": len(self.items), "total": self.total}
        return super().answer(m)

    def work_find(self, m):
        try:
            sock = self.dial_data(m["ticket"])
            try:
                for item, kind, name in self.items:
                    thumb = b"\xff\xd8\xff\xd9"
                    line = {"id": item, "kind": kind, "name": name, "when": 1700000000, "thumb": len(thumb)}
                    sock.sendall(json.dumps(line).encode() + b"\n" + thumb)
                    self.first_sent.set()
                    if self.hold is not None:
                        self.hold.wait(8)
                end = {"end": True, "more": self.more}
                if self.mode != "bad_total":
                    end["total"] = self.total
                sock.sendall(json.dumps(end).encode() + b"\n")
            finally:
                sock.close()
        except OSError:
            pass

    def verb_get(self, m):
        self.got.append(m["item"])
        return super().verb_get(m)


# in-process: word rules, numeric/missing answer mapping, one request at a time
class FakeLink:
    can = {"bridge": {"find"}}

    def __init__(self, answer, delay=0.0):
        self.answer, self.delay = answer, delay

    def connected(self):
        return True

    def ticket(self, side, life=None):
        return "t", asyncio.get_running_loop().create_future()

    async def request(self, verb, limit=None, **kw):
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.answer


class FakeSvc:
    def __init__(self, link):
        self.link = link
        self.parts = SimpleNamespace(each=lambda *a: [])

    def locked(self):
        return False


async def inproc():
    part = files.Part(FakeSvc(FakeLink({"ok": False, "error": "failed"})))
    for bad in ("", "   ", "x" * 61, "a\x07b", "a\u202eb", "a\ud800b"):
        try:
            await part.photos_from("search", bad)
            got = None
        except files.Fail as e:
            got = e.code
        L.check(f"photos_from refuses a bad word {repr(bad)[:20]}", got == "bad_word", got)
    try:
        await part.photos_from("Bad", "receipt")
        name_got = None
    except ValueError:
        name_got = "ValueError"
    L.check("photos_from accepts only a [a-z]{{2,12}} name", name_got == "ValueError", name_got)
    for label, answer, want in (("numeric", 42, "find_failed"), ("missing", {}, "find_failed"),
                                ("unknown_verb", {"ok": False, "error": "unknown_verb"}, "unknown_verb")):
        part = files.Part(FakeSvc(FakeLink(answer)))
        try:
            await part.photos_from("search", "receipt")
            got = None
        except files.Fail as e:
            got = e.code
        L.check(f"a {label} answer is {want}", got == want, got)
    part = files.Part(FakeSvc(FakeLink({"ok": False, "error": "busy"}, delay=0.5)))
    first = asyncio.create_task(part.photos_from("search", "receipt"))
    await asyncio.sleep(0.05)
    try:
        await part.photos_from("search", "other")
        got = None
    except files.Fail as e:
        got = e.code
    L.check("a second photos_from cannot start while one runs", got == "busy", got)
    first.cancel()
    await asyncio.gather(first, return_exceptions=True)


asyncio.run(inproc())

box = L.Box(settings={"on": {"search": True}}, patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    box.cli("locked", "no")
    ph = FindPhone(box).dial()
    L.check("the phone connects", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    L.until(5, lambda: any(m.get("do") == "hello" for m in ph.seen))
    time.sleep(0.3)
    ph.stock = {"img:1": ("Found.jpg", "image/jpeg", b"example-image-bytes")}

    word = "receipt"
    ok, text = box.command(["search"], word)
    L.check("photos_from accepts a search command", ok, (ok, text))
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("state") == "ready"), 10)
    L.check("search returns the checked items, total and more",
            bool(s) and len(s["search"]["items"]) == 2 and s["search"]["total"] == 2 and s["search"]["more"] is True,
            s and s.get("search"))
    m = ph.find_msg or {}
    L.check("find is sent with max 24 and its own ticket, the word only as a field",
            m.get("do") == "find" and m.get("max") == 24 and isinstance(m.get("ticket"), str)
            and m.get("word") == word and all(word not in str(v) for k, v in m.items() if k != "word"), m)
    run = box.run_dir / "pocketside"
    folder = run / "search"
    names = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    L.check("previews land only at RUN/search/(img|doc)-N.jpg",
            names == ["doc-2.jpg", "img-1.jpg"]
            and all(re.fullmatch(r"(img|doc)-[0-9]{1,18}\.jpg", n) for n in names), names)
    L.check("previews are mode 600", all((folder / n).stat().st_mode & 0o777 == 0o600 for n in names),
            {n: oct((folder / n).stat().st_mode & 0o777) for n in names})
    L.check("the word is in no log and in no file name",
            word not in box.log() and not any(word in p.name for p in box.run_dir.rglob("*")),
            box.log()[-200:])
    L.check("the option item is in its own state list, not the core photos list",
            [x["id"] for x in s["search"]["items"]] == ["img:1", "doc:2"]
            and not any(x["id"] == "img:1" for x in (s.get("photos") or {}).get("items") or []), s.get("search"))

    ok, text = box.command(["photo", "fetch", "img:1"])
    L.until(8, lambda: "img:1" in ph.got)
    L.check("an option item is fetched through photo fetch while the photos switch is off",
            ok and "img:1" in ph.got, (ok, text, ph.got))
    ok, text = box.command(["photo", "get", "img:999"])
    L.check("an unknown id is not_listed", not ok and text == files.TEXT["not_listed"], (ok, text))

    box.cli("locked", "yes")
    ok, text = box.command(["search"], "again")
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("code") == "locked"), 8)
    L.check("photos_from refuses while the computer is locked", bool(s), s and s.get("search"))
    ok, text = box.command(["photo", "fetch", "img:1"])
    L.check("photo fetch refuses while locked with the core sentence",
            not ok and text == files.TEXT["locked"], (ok, text))
    box.cli("locked", "no")

    ph.mode = "locked"
    box.command(["search"], "phone")
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("state") == "error"
                                   and (s.get("search") or {}).get("code") == "locked"), 8)
    L.check("the phone's locked answer is mapped to locked", bool(s), s and s.get("search"))
    ph.mode = "bad_total"
    box.command(["search"], "bad")
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("code") == "find_failed"), 8)
    L.check("a missing total is find_failed", bool(s), s and s.get("search"))
    ph.mode = "ok"

    ph.items = [("img:7", "image", "Held.jpg")]
    ph.total, ph.more = 1, False
    ph.hold = threading.Event()
    ph.first_sent = threading.Event()
    box.command(["search"], "kept")
    L.check("the held search sends its first preview", ph.first_sent.wait(5))
    L.until(5, lambda: (folder / "img-7.jpg").exists())
    L.check("the held preview is there", (folder / "img-7.jpg").exists())
    box.command(["photos", "refresh"])
    s = box.wait_state(lambda s: ((s.get("search") or {}).get("state") == "closed"), 8)
    L.check("photos refresh calls photos_close first and the part closes its list",
            bool(s) and (s["search"].get("closed") or 0) >= 1, s and s.get("search"))
    L.check("photos refresh cleared the previews through photos_close",
            not folder.exists() or not any(folder.iterdir()), folder.exists() and list(folder.iterdir()))
    ph.hold.set()
finally:
    box.close()
L.finish()
