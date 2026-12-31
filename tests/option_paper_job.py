# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The rows and sentences of paper on the computer side: choosing pages, making one PDF, each failure, a lock while a
job runs, a cancelled job, and a choice that goes when its list or the phone does. The page programs are stand-ins."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

JPEG = (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 8
        + b"\xff\xc0\x00\x0b\x08\x00\x64\x00\x64\x01\x01\x11\x00\xff\xd9")
PDF = b"%PDF-1.4\n%%EOF\n"
HEIC = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"

WORK = Path(__import__("tempfile").mkdtemp(prefix="pk-paper-job-"))
BIN = WORK / "bin"
BIN.mkdir()
SCEN = WORK / "scenario.json"
PLOG = WORK / "prog.log"
PID = WORK / "bwrap.pid"

(BIN / "xdg-user-dir").write_text('#!/bin/sh\nif [ "$1" = "DOCUMENTS" ]; then echo "$HOME/Documents"; else exit 1; fi\n')
(BIN / "xdg-user-dir").chmod(0o755)
(BIN / "magick").write_text("#!/bin/sh\nexit 0\n")
(BIN / "magick").chmod(0o755)
(BIN / "tesseract").write_text("#!/bin/sh\nexit 0\n")
(BIN / "tesseract").chmod(0o755)
(BIN / "pdfunite").write_text("#!/bin/sh\nexit 0\n")
(BIN / "pdfunite").chmod(0o755)
BWRAP = BIN / "bwrap"
BWRAP.write_text('''#!/usr/bin/env python3
import json, os, shutil, sys, time
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--size": 1, "--proc": 1, "--dev": 1, "--tmpfs": 1,
         "--chdir": 1, "--setenv": 2}
i, rw, chdir = 0, None, None
while i < len(args):
    a = args[i]
    if a in pairs:
        v = args[i + 1:i + 1 + pairs[a]]
        if a == "--bind" and v[0] == v[1]:
            rw = v[0]
        if a == "--chdir":
            chdir = v[0]
        i += 1 + pairs[a]
    elif a.startswith("--"):
        i += 1
    else:
        break
cmd = args[i:]
with open(os.environ["PK_PAPER_LOG"], "a") as f:
    f.write(json.dumps({"pid": os.getpid(), "cmd": cmd}) + "\\n")
if os.environ.get("PK_PAPER_PID"):
    with open(os.environ["PK_PAPER_PID"], "w") as f:
        f.write(str(os.getpid()))
scenario = json.loads(open(os.environ["PK_PAPER_SCENARIO"]).read())
if scenario.get("sleep"):
    time.sleep(scenario["sleep"])
work = chdir or rw
base = os.path.basename(cmd[0])
if any(x.endswith("read_page.py") for x in cmd):
    if scenario.get("whole", True):
        open(os.path.join(work, "whole.jpg"), "wb").write(scenario.get("jpeg", "").encode("latin1"))
    if scenario.get("cut"):
        open(os.path.join(work, "cut.jpg"), "wb").write(scenario.get("jpeg", "").encode("latin1"))
    sys.exit(int(scenario.get("page_exit", 0)))
if base == "tesseract":
    stem = cmd[2]
    if scenario.get("pdf", True):
        open(os.path.join(work, stem + ".pdf"), "wb").write(b"%PDF-1.4\\n%%EOF\\n")
    with open(os.path.join(work, stem + ".tsv"), "w") as f:
        for n in range(int(scenario.get("words", 5))):
            f.write("5\\t1\\t1\\t0\\t0\\t0\\t0\\t10\\t10\\t50\\t90\\tword%d\\n" % n)
    sys.exit(int(scenario.get("tess_exit", 0)))
if base == "pdfunite":
    shutil.copyfile(cmd[1], cmd[-1])
    sys.exit(0)
sys.exit(0)
''')
BWRAP.chmod(0o755)
HEXJ = JPEG.decode("latin1")


def scenario(**kw):
    d = {"whole": True, "page_exit": 0, "words": 5, "pdf": True, "jpeg": HEXJ}
    d.update(kw)
    SCEN.write_text(json.dumps(d))


scenario()
PATH = f"{BIN}:{P.FILES_FAKE}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"


def make_box(settings=None, files_stand=False):
    settings = settings or {"on": {"paper": True, "photos": True}}
    env = {"PATH": PATH, "PK_PAPER_SCENARIO": str(SCEN), "PK_PAPER_LOG": str(PLOG), "PK_PAPER_PID": str(PID)}
    if files_stand:
        env["PK_LIMITS"] = json.dumps({"SHOWN": 40})
        return L.Box(settings=settings, env=env, stand_ins={"bus": str(L.HERE / "_files_bus.py"),
                                                            "files": str(L.HERE / "_files_limits.py")}).start()
    return P.box(settings=settings, env=env)


def notes(b):
    p = b.fake_dir / "notify.log"
    out = []
    for line in p.read_text().splitlines() if p.exists() else []:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        out.append(d)
    return out


def wait_note(b, before, body, limit=10):
    return L.until(limit, lambda: next((n for n in notes(b)[before:] if n.get("body") == body), None))


def stock(p, extra=None):
    p.stock = {"img:1": ("one.jpg", "image/jpeg", JPEG),
               "img:2": ("two.jpg", "image/jpeg", JPEG),
               "doc:1": ("already.pdf", "application/pdf", PDF)}
    p.stock.update(extra or {})


def scan_files(b):
    scans = b.home / "Documents" / "Scans"
    return sorted(p.name for p in scans.iterdir()) if scans.is_dir() else []


def job(b, ids, before=None):
    """Pick ids, then make, and return the sentence the command gave."""
    for i in ids:
        ok, text = b.command(["paper", "pick", i])
        if not ok:
            return False, text
    if before is not None:
        before = len(notes(b))
    return b.command(["paper", "make"])


try:
    box = make_box()
    try:
        p = P.connect(box)
        stock(p)
        box.command(["photos", "refresh"])
        L.check("a list of photos is shown and paper is ready",
                bool(box.wait_state(lambda s: len(s["photos"]["items"]) >= 3 and "paper" in s["ready"], 8)),
                box.state() and box.state().get("ready"))
        st = box.state()
        L.check("the state has the empty choice and no step", st["paper"] == {"pick": [], "step": None, "page": None,
                                                                             "of": None}, st.get("paper"))

        # picking adds, takes, refuses a PDF, a missing picture and a 21st
        ok, text = box.command(["paper", "pick", "doc:1"])
        L.check("a PDF cannot be chosen as a page", not ok and text == "That's a PDF already.", (ok, text))
        ok, text = box.command(["paper", "pick", "img:99"])
        L.check("a picture not in the list is refused with the core's sentence",
                not ok and text == "That picture is no longer listed. Open the panel again.", (ok, text))
        box.command(["paper", "pick", "img:1"])
        L.check("a chosen picture is in the choice, in order",
                bool(box.wait_state(lambda s: s["paper"]["pick"] == ["img:1"], 5)),
                box.state().get("paper"))
        box.command(["paper", "pick", "img:1"])
        L.check("a second pick takes the picture out", box.wait_state(lambda s: s["paper"]["pick"] == [], 5))
        box.command(["paper", "pick", "img:2"])
        box.wait_state(lambda s: s["paper"]["pick"] == ["img:2"], 5)
        box.command(["paper", "clear"])
        L.check("clear lets the whole choice go", box.wait_state(lambda s: s["paper"]["pick"] == [], 5))

        # make with nothing chosen
        ok, text = box.command(["paper", "make"])
        L.check("make with nothing chosen says so", not ok and text == "Pick at least one picture.", (ok, text))

        # searchable single page: one pop-up with its buttons, a PDF in Documents/Scans, no .part
        scenario()
        before = len(notes(box))
        ok, text = job(box, ["img:1"])
        L.check("make starts the job", ok and text == "", (ok, text))
        note = wait_note(box, before, "Saved as a searchable PDF.", 10)
        files_now = scan_files(box)
        part = list((box.home / "Documents" / "Scans").glob(".pocketside-*.part")) if files_now else []
        L.check("one page: the searchable sentence with Show in folder and Open",
                bool(note) and [a[0] for a in note.get("actions", [])] == ["Show in folder", "Open"],
                note)
        L.check("the PDF is in Documents/Scans under Scan YYYY-MM-DD HH.MM.pdf, and no .part is left",
                len(files_now) == 1 and files_now[0].startswith("Scan ") and files_now[0].endswith(".pdf")
                and part == [] and (box.home / "Documents" / "Scans" / files_now[0]).read_bytes().startswith(b"%PDF"),
                (files_now, part))
        L.check("the job ends with no step and the choice gone",
                box.wait_state(lambda s: s["paper"]["pick"] == [] and s["paper"]["step"] is None, 5))
        L.check("the log names the option, the event and the code",
                "option paper: end saved" in box.log(), box.log()[-300:])

        # two pages: the count is in the sentence; a second PDF with the same minute gets its own name
        scenario()
        before = len(notes(box))
        job(box, ["img:1", "img:2"])
        note = wait_note(box, before, "Saved as a searchable PDF, 2 pages.", 10)
        L.check("two pages: the sentence names the count", bool(note), note)
        L.check("a second PDF never overwrites the first", len(scan_files(box)) == 2, scan_files(box))
        # a second job in the same minute gets a name of its own
        before = len(notes(box))
        job(box, ["img:1"])
        wait_note(box, before, "Saved as a searchable PDF.", 10)
        L.check("a third PDF makes a third name, never over a file", len(scan_files(box)) == 3, scan_files(box))

        # unread: tesseract saw no words
        scenario(words=0)
        before = len(notes(box))
        job(box, ["img:1"])
        note = wait_note(box, before, "Saved as a PDF. No words could be read.", 10)
        L.check("no words read: the page is saved with that sentence", bool(note), note)

        # a page program that took too long, with no page made, gives the slow sentence
        scenario(page_exit=3, whole=False)
        before = len(notes(box))
        job(box, ["img:1"])
        note = wait_note(box, before, "That took too long. Try fewer pages.", 10)
        L.check("a page program that took too long gives its sentence", bool(note), note)

        # not a picture
        scenario(page_exit=1, whole=False)
        before = len(notes(box))
        job(box, ["img:1"])
        note = wait_note(box, before, "That photo can't be made into a PDF.", 10)
        L.check("a page program that refuses the picture gives its sentence", bool(note), note)

        # HEIC
        p.stock["img:5"] = ("phone.heic", "image/jpeg", HEIC)
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: any(x["id"] == "img:5" for x in s["photos"]["items"]), 8)
        before = len(notes(box))
        job(box, ["img:5"])
        note = wait_note(box, before, "This computer can't read HEIC photos.", 10)
        L.check("a HEIC photo gives its own sentence", bool(note), note)

        # Documents/Scans is a link: refused with its sentence and nothing written where it leads
        elsewhere = WORK / "elsewhere"
        elsewhere.mkdir()
        scans = box.home / "Documents" / "Scans"
        moved = False
        if scans.exists():
            shutil.rmtree(scans)
        scans.symlink_to(elsewhere)
        scenario()
        before = len(notes(box))
        job(box, ["img:1"])
        note = wait_note(box, before, "Couldn't save in Documents.", 10)
        L.check("a scans folder that is a link is refused and nothing goes where it leads",
                bool(note) and list(elsewhere.iterdir()) == [], (note, list(elsewhere.iterdir())))
        scans.unlink()

        # a cancelled job: nothing said, nothing left, the program gone
        scenario(sleep=5)
        before = len(notes(box))
        PID.unlink(missing_ok=True)
        ok, _ = job(box, ["img:1"])
        L.until(5, lambda: box.state() and box.state()["paper"]["step"] is not None)
        L.until(5, lambda: PID.exists())
        pid = int(PID.read_text()) if PID.exists() else 0
        ok2, text2 = box.command(["paper", "cancel"])
        L.until(8, lambda: box.state() and box.state()["paper"]["step"] is None)
        gone = pid and not Path(f"/proc/{pid}").exists()
        scratch = box.dir / "cache" / "pocketside" / "paper"
        left = list(scratch.iterdir()) if scratch.exists() else []
        L.check("cancel stops the job, says nothing, leaves no program, file or scratch",
                ok2 and text2 == "" and len(notes(box)) == before and gone and left == [],
                (ok2, text2, notes(box)[before:], pid, left))
        scans_dir = box.home / "Documents" / "Scans"
        L.check("a cancelled job leaves no PDF part behind",
                not list(scans_dir.glob(".pocketside-*.part")) if scans_dir.exists() else True)

        # a refused make while the last job runs keeps the choice
        scenario(sleep=4)
        before = len(notes(box))
        job(box, ["img:1"])
        L.until(5, lambda: box.state() and box.state()["paper"]["step"] is not None)
        box.command(["paper", "pick", "img:2"])
        ok, text = box.command(["paper", "make"])
        L.check("a second make while the last PDF is made is refused and keeps the new choice",
                not ok and text == "Still making the last PDF."
                and box.wait_state(lambda s: s["paper"]["pick"] == ["img:2"], 5), (ok, text,
                                                                                   box.state().get("paper")))
        box.command(["paper", "cancel"])
        box.wait_state(lambda s: s["paper"]["step"] is None, 8)
        box.command(["paper", "clear"])

        # a picture that leaves the shown list leaves the choice
        scenario()
        box.command(["paper", "pick", "img:2"])
        box.wait_state(lambda s: s["paper"]["pick"] == ["img:2"], 5)
        del p.stock["img:2"]
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: all(x["id"] != "img:2" for x in s["photos"]["items"]), 8)
        L.check("a new list without a chosen picture drops it from the choice",
                box.wait_state(lambda s: s["paper"]["pick"] == [], 5), box.state().get("paper"))

        # the phone goes: the choice goes
        box.command(["paper", "pick", "img:1"])
        box.wait_state(lambda s: s["paper"]["pick"] == ["img:1"], 5)
        p.close()
        L.check("the phone going drops the choice and paper is no longer ready",
                bool(box.wait_state(lambda s: s["paper"]["pick"] == [] and "paper" not in s["ready"], 8)),
                box.state().get("paper"))
    finally:
        box.close()

    # the phone goes while a page is fetched: the core's no route is said
    box = make_box()
    try:
        p = P.connect(box)
        stock(p)
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: len(s["photos"]["items"]) >= 3 and "paper" in s["ready"], 8)
        p.fault["get"] = "stall"
        scenario(sleep=0)
        before = len(notes(box))
        job(box, ["img:1"])
        L.until(5, lambda: box.state() and box.state()["paper"]["step"] == "getting")
        p.close()
        note = wait_note(box, before, "Can't reach your phone. Check that it's on and nearby.", 10)
        L.check("the phone going while a page is fetched says no route", bool(note), notes(box)[before:])
    finally:
        box.close()

    # a 21st page is refused with its own sentence (the shown list is widened by the files stand-in)
    box = make_box(files_stand=True)
    try:
        box.cli("locked", "no")
        p = P.connect(box)
        stock(p)
        p.stock.update({f"img:{n}": (f"p{n}.jpg", "image/jpeg", JPEG) for n in range(3, 24)})
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: len(s["photos"]["items"]) >= 21 and "paper" in s["ready"], 8)
        ids = [x["id"] for x in box.state()["photos"]["items"] if x["kind"] == "image"][:21]
        for i in ids[:20]:
            box.command(["paper", "pick", i])
        box.wait_state(lambda s: len(s["paper"]["pick"]) == 20, 5)
        ok, text = box.command(["paper", "pick", ids[20]])
        L.check("a 21st page is refused with 20 pages at most", not ok and text == "20 pages at most.", (ok, text))
    finally:
        box.close()

    # locked: the choice drops, a running job goes on and says nothing; after unlocking one sentence
    box = make_box()
    try:
        p = P.connect(box)
        stock(p)
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: len(s["photos"]["items"]) >= 3 and "paper" in s["ready"], 8)
        scenario()
        box.command(["paper", "pick", "img:1"])
        box.command(["paper", "pick", "img:2"])
        box.wait_state(lambda s: s["paper"]["pick"] == ["img:1", "img:2"], 5)
        box.cli("locked", "yes")
        L.check("locking drops the choice from the state",
                box.wait_state(lambda s: s["paper"]["pick"] == [], 5), box.state().get("paper"))
        ok, text = box.command(["paper", "make"])
        L.check("make while locked answers with the core's locked sentence",
                not ok and text == "Unlock this computer first.", (ok, text))
        scenario(sleep=1)
        # a job started before the lock goes on under it
        box.cli("locked", "no")
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: len(s["photos"]["items"]) >= 3 and "paper" in s["ready"], 8)
        before = len(notes(box))
        ok, _ = job(box, ["img:1"])
        box.wait_state(lambda s: s["paper"]["step"] is not None, 5)
        box.cli("locked", "yes")
        # the job finishes while locked: no pop-up then
        L.until(10, lambda: box.state() and box.state()["paper"]["step"] is None)
        time.sleep(0.5)
        locked_notes = notes(box)[before:]
        L.check("a job that finishes while locked shows no pop-up", locked_notes == [], locked_notes)
        box.cli("locked", "no")
        note = wait_note(box, before, "Saved as a searchable PDF.", 10)
        L.check("after unlocking the result is said once, without a file name",
                bool(note) and len(notes(box)[before:]) == 1
                and "Scan" not in json.dumps(note) and ".pdf" not in json.dumps(note), notes(box)[before:])
    finally:
        box.close()

    # a job that finishes while the phone is away during reading still saves
    box = make_box()
    try:
        p = P.connect(box)
        stock(p)
        box.command(["photos", "refresh"])
        box.wait_state(lambda s: len(s["photos"]["items"]) >= 3 and "paper" in s["ready"], 8)
        scenario(sleep=1)
        before = len(notes(box))
        job(box, ["img:1"])
        box.wait_state(lambda s: s["paper"]["step"] == "getting", 5)
        L.until(5, lambda: box.state() and box.state()["paper"]["step"] == "reading")
        p.close()
        note = wait_note(box, before, "Saved as a searchable PDF.", 10)
        L.check("the phone going while a page is read does not stop the PDF", bool(note), note)
    finally:
        box.close()
finally:
    shutil.rmtree(WORK, ignore_errors=True)

# In-process checks of the sentences and rules that the service's list cannot reach.
import asyncio  # noqa: E402
import importlib.util  # noqa: E402

sys.path.insert(0, str(HERE.parent / "service"))
spec = importlib.util.spec_from_file_location("option_paper_job", HERE.parent / "options" / "paper" / "__init__.py")
paper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paper)


class FilesPart:
    def __init__(self, items):
        self.photos = {"items": items}
        self.kept, self.popups, self.tells = [], [], []

    def keep(self, kind, **kw):
        self.kept.append(dict(kw, kind=kind))
        return 7

    def popup(self, key, body, buttons, pressed=False):
        self.popups.append((key, body, buttons, pressed))

    def tell(self, text, pressed=False):
        self.tells.append(text)


class Link:
    def connected(self):
        return True


class Svc:
    def __init__(self, items, locked=False):
        self.files = FilesPart(items)
        self.link = Link()
        self._locked = locked

    def locked(self):
        return self._locked

    def part(self, name):
        return self.files if name == "files" else None

    def option(self, name):
        return True

    def publish(self):
        pass

    def spawn(self, coro):
        coro.close()
        return None


items = [{"id": f"img:{n}", "kind": "image", "name": f"p{n}.jpg"} for n in range(1, 23)]
items.append({"id": "doc:1", "kind": "pdf", "name": "a.pdf"})
svc = Svc(items)
o = paper.Option(svc)
o.ok = True
o.pick = [f"img:{n}" for n in range(1, 22)]
ok, text = o.make()
L.check("make with over 20 pages is refused with Pick up to 20 pictures. and keeps the choice",
        not ok and text == "Pick up to 20 pictures." and len(o.pick) == 21, (ok, text))
o.pick = ["img:1", "img:1"]
ok, text = o.make()
L.check("make with a repeated picture is refused with Pick each picture once. and keeps the choice",
        not ok and text == "Pick each picture once." and o.pick == ["img:1", "img:1"], (ok, text))
o.pick = ["img:99"]
ok, text = o.make()
L.check("make with a picture no longer listed keeps the choice and gives the core's sentence",
        not ok and text == "That picture is no longer listed. Open the panel again." and o.pick == ["img:99"],
        (ok, text))

o.short = True
asyncio.run(o.offer(Path(__file__), 5, 1))
L.check("a reading cut short gives the partly-read sentence and keeps the saved file for its buttons",
        svc.files.popups[-1][1] == "Saved as a PDF. Reading it took too long, so not all its words can be found."
        and [b["label"] for b in svc.files.popups[-1][2]] == ["Show in folder", "Open"]
        and svc.files.kept[-1]["kind"] == "saved" and svc.files.kept[-1]["mime"] == "application/pdf"
        and svc.files.kept[-1]["show"] is False and svc.files.kept[-1]["opens"] is True
        and svc.files.popups[-1][3] is True, (svc.files.kept, svc.files.popups))

locked_svc = Svc(items, locked=True)
lo = paper.Option(locked_svc)
lo.ok = True
lo.short = True
asyncio.run(lo.offer(Path(__file__), 5, 1))
PARTLY = "Saved as a PDF. Reading it took too long, so not all its words can be found."
L.check("a result while locked keeps one sentence and makes no pop-up", locked_svc.files.popups == []
        and lo.held == PARTLY, lo.held)
locked_svc._locked = False
lo.locked_changed()
L.check("after unlocking the held sentence is said once, with no file name",
        locked_svc.files.tells == [PARTLY], locked_svc.files.tells)
L.finish()
