# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Paper into Documents: one picture, or several, made into one PDF whose words can be searched, saved in
Documents/Scans on this computer. The phone only takes the picture as it always does; nothing runs on it.

One job at a time. Its pictures are fetched first (so that the phone may go), then read, each in its own box: the
programs run in bwrap (see `box_argv`), with only the page's folder writable. A job is cancelled by `paper cancel`, by
the user's cancel of transfers (the fetch fails with "stopped"), by a stop of the service (the programs die with it,
see --die-with-parent), and by the whole job's time limit. Every ending removes the job's folder, the state goes back
to null, and at most one pop-up says how it ended.
"""
import asyncio
import contextlib
import errno
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import common
import files
from common import log
from parts import Part

APP = Path(__file__).resolve().parent
PAGE = APP / "read_page.py"
PY = sys.executable
NEEDED = ("tesseract", "magick", "bwrap", "pdfunite")
MOST = 20                                   # pictures in one PDF
WHOLE_LIMIT = 5 * 60, 2 * 60                # the whole job, seconds: so much, and so much more a page
PAGE_LIMIT, PROGRAM_LIMIT = 300, 150        # read_page.py, and any other program in the box, seconds: ten times the usual
SLOW = 3                                    # read_page.py's exit code when a program of its own took too long
PDF_MOST, JPEG_MOST = 50_000_000, 30_000_000
FILE_MOST = 600_000_000                     # no file a program in the box writes gets bigger
LONG_SIDE = 11                              # inches: a photograph does not say how big the paper is, so a page is a letter
SURE_ALL = 5                                # fewer sure words on all pages: no words could be read
CUT_SHARE = 0.9                             # the cut is kept when it has this share of the whole's sure words
SPARE = 64 << 20                            # left free on a disk we write to
STRICT_ENV = {"OMP_THREAD_LIMIT": "1", "MAGICK_MEMORY_LIMIT": "400MiB", "MAGICK_MAP_LIMIT": "400MiB",
              "MAGICK_DISK_LIMIT": "512MiB", "MAGICK_THREAD_LIMIT": "1", "MAGICK_TIME_LIMIT": "140",
              "MAGICK_WIDTH_LIMIT": "16000", "MAGICK_HEIGHT_LIMIT": "16000", "LANG": "C.UTF-8"}
HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}

TEXT = {
    "busy": "Still making the last PDF.",
    "none": "Pick at least one picture.",
    "most": "Pick up to 20 pictures.",
    "full": "20 pages at most.",
    "twice": "Pick each picture once.",
    "pdf": "That's a PDF already.",
    "not_picture": "That photo can't be made into a PDF.",
    "heic": "This computer can't read HEIC photos.",
    "slow": "That took too long. Try fewer pages.",
    "saved_here": "Couldn't save in Documents.",
    "unread": "Saved as a PDF. No words could be read.",
    "partly": "Saved as a PDF. Reading it took too long, so not all its words can be found.",
    "searchable": "Saved as a searchable PDF.",
    "searchable_pages": "Saved as a searchable PDF, {n} pages.",
}


class Refused(Exception):
    """The job ends with this sentence; why says where, for the log (never a name, a word or a path)."""

    def __init__(self, text, why=""):
        super().__init__(text)
        self.text, self.why = text, why


def picture_kind(path):
    """jpeg, png or webp, from the first bytes; Refused for HEIC, and for anything else."""
    with open(path, "rb") as f:
        head = f.read(16)
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp" and head[8:12] in HEIC_BRANDS:
        raise Refused(TEXT["heic"], "heic")
    raise Refused(TEXT["not_picture"], "bytes")


def plain(path, most):
    """Whether this is an ordinary file with something in it, no bigger than `most`. The programs in the box read a
    picture somebody else may have made: a link they leave in place of a file is never followed out here."""
    try:
        s = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(s.st_mode) and 0 < s.st_size <= most


def is_pdf(path):
    if not plain(path, PDF_MOST * MOST):
        return False
    with open(path, "rb") as f:
        return f.read(4) == b"%PDF"


def is_word(text):
    """Two letters or digits at least, and no more signs than those: "Hello," is one, "|_1" is not."""
    good = sum(c.isalnum() for c in text)
    return good >= 2 and good * 2 >= len(text)


def sure_words(tsv):
    """Words tesseract is sure of (60 or more), from its tsv. Read line by line, at most 2 MB; a line that is not as
    tesseract writes it is no word."""
    n = 0
    if not plain(tsv, 50_000_000):
        return 0
    with open(tsv, "rb") as f:
        data = f.read(2_000_000)
    for line in data.decode("utf-8", "replace").splitlines():
        cols = line.split("\t")
        if len(cols) != 12 or cols[0] != "5":
            continue
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        if conf >= 60 and is_word(cols[11]):
            n += 1
    return n


def jpeg_size(path):
    """(width, height, components) of a JPEG, from its frame header; None when there is none."""
    with open(path, "rb") as f:
        data = f.read(2_000_000)
    i = 2
    while i + 9 < len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return (int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big"), data[i + 9])
        i += 2 + length
    return None


def dots(jpeg):
    """Dots per inch that make the picture's longer side LONG_SIDE, for the size of the page in the PDF."""
    size = jpeg_size(jpeg)
    return min(max(round(max(size[:2]) / LONG_SIDE), 70), 600) if size else 200


def picture_pdf(jpeg, out):
    """A one-page PDF around a JPEG, as it is: the page for a picture whose text could not be read."""
    # looked at again: programs have run in its folder since it was made
    size = jpeg_size(jpeg) if plain(jpeg, JPEG_MOST) else None
    if not size or size[2] not in (1, 3):
        raise Refused(TEXT["not_picture"])
    w, h, comps = size
    data = Path(jpeg).read_bytes()
    colour = b"/DeviceRGB" if comps == 3 else b"/DeviceGray"
    pt = lambda px: round(px * 72 / dots(jpeg), 2)  # noqa: E731
    content = f"q {pt(w)} 0 0 {pt(h)} 0 0 cm /Im0 Do Q".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pt(w)} {pt(h)}] /Resources << /XObject << /Im0 4 0 R >> >> "
        f"/Contents 5 0 R >>".encode(),
        f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace {colour.decode()} "
        f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    out_bytes, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out_bytes))
        out_bytes += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out_bytes)
    out_bytes += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out_bytes += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out_bytes += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(out).write_bytes(bytes(out_bytes))


def turned_wins(turned, kept):
    """Whether the page read the other way round is the right one: clearly more sure words, not just a few."""
    return turned >= 2 * kept and turned >= kept + 5


def choose(cut, whole):
    """Which of the two is kept: "cut" when it has at least 90 % of the whole's sure words and some; None when neither
    could be read. cut and whole are the sure-word counts, or None where the reading failed."""
    if cut is not None and whole is not None:
        return "cut" if cut > 0 and cut >= CUT_SHARE * whole else "whole"
    if cut is not None or whole is not None:
        return "cut" if cut is not None else "whole"
    return None


def copy(pdf, fd):
    with os.fdopen(fd, "wb") as f, open(pdf, "rb") as src:
        shutil.copyfileobj(src, f)


class Option(Part):
    COMMANDS = ("paper",)

    def __init__(self, svc):
        super().__init__(svc)
        self.tools = {}                     # name -> program, looked for once at the start
        self.ok = False
        self.job = None                     # the task of the job that runs
        self.short = False
        self.step = None                    # {"step": "getting" | "reading", "page": n, "of": N} or None
        self.held = None                    # a sentence for when the computer unlocks
        self.root = common.CACHE / "paper"
        self.docs = None
        self.pick = []                      # picture ids chosen for the next PDF, in their order

    # ---------- what the service asks

    def start(self):
        self.docs = self.documents()
        shutil.rmtree(self.root, ignore_errors=True)            # what an earlier run left, in any folder of its own
        with contextlib.suppress(OSError):
            for name in os.listdir(self.docs / "Scans"):
                if files.LEFTOVER.fullmatch(name):
                    os.unlink(self.docs / "Scans" / name)
        self.tools = {n: shutil.which(n) for n in NEEDED}
        self.ok = all(self.tools.values()) and PAGE.is_file()
        if not self.ok:
            log("option_note", "paper", "end", "failed")

    def _ready(self):
        return self.ok and self.svc.part("files") is not None and self.svc.link.connected()

    def names(self):
        return ["paper"] if self._ready() else []

    def state(self):
        files_part = self.svc.part("files")
        locked = self.svc.locked() is not False
        if locked or not self._ready():
            self.pick = []
        elif files_part is not None:
            shown = {x["id"] for x in files_part.photos["items"]}
            if any(i not in shown for i in self.pick):
                self.pick = [i for i in self.pick if i in shown]
        step = self.step or {}
        return {"paper": {"pick": [] if locked else list(self.pick), "step": step.get("step"),
                          "page": step.get("page"), "of": step.get("of")}}

    def locked_changed(self):
        if self.svc.locked() is not False:
            self.pick = []
            return
        if self.held:
            text, self.held = self.held, None
            self.say(text)

    def disconnected(self, side):
        if side == "bridge":
            self.pick = []

    def option_changed(self, name):
        if name == "photos" and not self.svc.option("photos"):
            self.pick = []

    def command(self, cmd, said):
        match cmd:
            case ["paper", "pick", item]:
                return self.pick_item(item)
            case ["paper", "clear"]:
                return self.clear()
            case ["paper", "make"]:
                return self.make()
            case ["paper", "cancel"]:
                return self.cancel()
        return super().command(cmd, said)

    async def stop(self):
        if self.job and not self.job.done():
            self.job.cancel()
            await asyncio.gather(self.job, return_exceptions=True)

    # ---------- the commands

    def pick_item(self, item):
        if not self.ok:
            return False, files.TEXT["failed"]
        if self.svc.locked() is not False:
            return False, files.TEXT["locked"]
        files_part = self.svc.part("files")
        listed = {x["id"]: x for x in files_part.photos["items"]} if files_part is not None else {}
        if not (isinstance(item, str) and files.ITEM.fullmatch(item)) or item not in listed:
            return False, files.TEXT["not_listed"]
        if listed[item]["kind"] != "image":
            return False, TEXT["pdf"]
        if item in self.pick:
            self.pick.remove(item)
        elif len(self.pick) >= MOST:
            return False, TEXT["full"]
        else:
            self.pick.append(item)
        self.svc.publish()
        return True, ""

    def clear(self):
        self.pick = []
        self.svc.publish()
        return True, ""

    def make(self):
        if not self.ok:
            return False, files.TEXT["failed"]
        if self.svc.locked() is not False:
            return False, files.TEXT["locked"]
        files_part = self.svc.part("files")
        if files_part is None or not self.svc.link.connected():
            return False, files.TEXT["no_route"]
        before = self.job if self.job and not self.job.done() else None
        if before and not before.cancelling():
            return False, TEXT["busy"]
        ids = list(self.pick)
        if not ids:
            return False, TEXT["none"]
        if len(ids) > MOST:
            return False, TEXT["most"]
        if len(set(ids)) != len(ids):
            return False, TEXT["twice"]
        listed = {x["id"]: x for x in files_part.photos["items"]}
        picks = []
        for i in ids:
            if not (isinstance(i, str) and files.ITEM.fullmatch(i)) or i not in listed:
                return False, files.TEXT["not_listed"]
            x = listed[i]
            if x["kind"] != "image":
                return False, TEXT["pdf"]
            picks.append({"id": i, "kind": x["kind"], "name": x["name"]})      # copied: the list may go meanwhile
        self.pick = []
        self.job = self.svc.spawn(self.run(picks, time.time(), before))
        return True, ""

    def cancel(self):
        if self.job and not self.job.done():
            self.job.cancel()
        return True, ""

    # ---------- the job

    async def run(self, picks, asked, before=None):
        if before:                                  # one that was just cancelled clears up first
            await asyncio.wait([before])
        self.short = False                          # a page was not read to its end in time
        folder, saved, said, how, cut_count, words = None, None, None, "failed", 0, 0
        try:
            folder = self.new_folder()
            async with asyncio.timeout(WHOLE_LIMIT[0] + WHOLE_LIMIT[1] * len(picks)):
                saved, words, cut_count = await self.build(picks, folder, asked)
        except TimeoutError:
            said, how = TEXT["slow"], "slow"
        except Refused as e:
            how = "slow" if e.text == TEXT["slow"] else "refused"
            said = e.text
        except files.Fail as e:
            if e.code == "stopped":                 # the user cancelled the transfers: nothing is said
                said = None
            else:
                files_part = self.svc.part("files")
                said = files.TEXT["no_route"] if files_part is None or not self.svc.link.connected() \
                    else files.TEXT[e.code]
        except OSError as e:
            said = files.TEXT["no_space_here"] if e.errno in (errno.ENOSPC, errno.EDQUOT) else files.TEXT["failed"]
        except Exception:                           # a fault of ours: nothing is left, and one sentence says so
            said = files.TEXT["failed"]
        finally:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            self.step = None
            self.svc.publish()
        if saved is not None:
            try:
                await self.offer(saved, words, len(picks))
            except Exception:                       # the file is there: a pop-up that fails is no failure of the job
                pass
            log("option_note", "paper", "end", "saved")
        elif said:
            log("option_note", "paper", "end", how)
            self.say(said)

    async def build(self, picks, folder, asked):
        """(the saved file, sure words on all pages, pages read from the cut)."""
        n = len(picks)
        pages = []
        files_part = self.svc.part("files")
        for i, photo in enumerate(picks, 1):
            pf = folder / str(i)
            pf.mkdir(mode=0o700)
            self.show("getting", i, n)
            target, _ = await files_part.bring(photo, pf)
            os.replace(target, pf / "in")
            pages.append((pf, picture_kind(pf / "in")))
        pdfs, words, cut_count = [], 0, 0
        for i, (pf, kind) in enumerate(pages, 1):
            self.show("reading", i, n)
            pdf, sure, from_cut, _ = await self.read(pf, kind)
            pdfs.append(pdf)
            words += sure
            cut_count += from_cut
        pdf = await self.join(folder, pdfs)
        saved = await self.save(pdf, asked)
        return saved, words, cut_count

    async def read(self, pf, kind):
        """(pdf, sure words, whether the cut was kept, what read_page.py said) for one page."""
        how, maybe, slow = "", [], False
        try:
            slow = await self.box(pf, [PY, "-I", str(PAGE), kind], limit=PAGE_LIMIT) == SLOW
            if plain(pf / "said", 100):
                said = re.fullmatch(r"(page|whole) (0|90|180|270) (0|90|180|270)\n", (pf / "said").read_text("ascii", "replace"))
                how, maybe = (f"{said[1]} {said[2]}", [int(said[3])] if said[3] != "0" else []) if said else ("", [])
        except TimeoutError:
            slow = self.short = True                # the whole picture may be there, but not whether it stands upright
        except OSError:
            pass
        if not plain(pf / "whole.jpg", JPEG_MOST):
            if shutil.disk_usage(pf).free < SPARE:
                raise files.Fail("no_space_here")
            if slow:
                raise Refused(TEXT["slow"], "read_page.py slow")
            raise Refused(TEXT["not_picture"], f"read_page.py {how or 'failed'}")
        got = {}
        for name in ("cut", "whole"):
            if plain(pf / f"{name}.jpg", JPEG_MOST):
                ocr = await self.ocr(pf, name)
                if ocr is not None:
                    got[name] = ocr                 # (pdf, sure words)
        kept = choose(got["cut"][1] if "cut" in got else None, got["whole"][1] if "whole" in got else None)
        if kept is None:                            # neither could be read: the picture goes in as it is
            out = pf / "picture.pdf"
            picture_pdf(pf / "whole.jpg", out)
            return out, 0, False, how
        pdf, sure = got[kept]
        # not sure which way up: read it the other way too. With hardly a word, the other ways as well
        if sure < SURE_ALL:
            maybe += [d for d in (180, 90, 270) if d not in maybe]
        for degrees in maybe if not self.short else []:
            other = await self.turned(pf, kept, degrees)
            if other and turned_wins(other[1], sure):
                (pdf, sure), how = other, f"{how.split()[0] if how else 'page'} {degrees}"
                break
        return pdf, sure, kept == "cut", how

    async def turned(self, pf, name, degrees):
        """The page `name` turned and read again: (pdf, sure words), or None."""
        try:
            if await self.box(pf, [PY, "-I", str(PAGE), "turn", str(degrees), name]) != 0:
                return None
        except (TimeoutError, OSError):
            return None
        return await self.ocr(pf, "turned") if plain(pf / "turned.jpg", JPEG_MOST) else None

    async def ocr(self, pf, name):
        """(pdf, sure words) of one picture, or None when tesseract cannot read it in time."""
        try:
            rc = await self.box(pf, [self.tools["tesseract"], f"{name}.jpg", name, "--psm", "3", "-l", "eng",
                                     "--dpi", str(dots(pf / f"{name}.jpg")), "pdf", "tsv"])
        except TimeoutError:
            self.short = True
            return None
        except OSError:
            return None
        pdf = pf / f"{name}.pdf"
        if rc != 0 or not is_pdf(pdf) or pdf.stat().st_size > PDF_MOST:
            return None
        return pdf, sure_words(pf / f"{name}.tsv")

    async def join(self, folder, pdfs):
        if len(pdfs) == 1:
            return pdfs[0]
        out = folder / "join"
        out.mkdir(mode=0o700)
        rc = await self.box(out, [self.tools["pdfunite"], *map(str, pdfs), str(out / "all.pdf")], ro=folder)
        if rc != 0 or not is_pdf(out / "all.pdf"):
            raise Refused(files.TEXT["failed"], f"pdfunite {rc}")
        return out / "all.pdf"

    async def save(self, pdf, asked):
        """The finished file into Documents/Scans, under its own name. The copy is made under a leftover name first,
        so that a stop in the middle leaves nothing that looks like a file of the user's."""
        scans = self.docs / "Scans"
        try:
            if scans.is_symlink():
                raise Refused(TEXT["saved_here"])
            scans.mkdir(mode=0o755, parents=True, exist_ok=True)
            size = pdf.stat().st_size
            if shutil.disk_usage(scans).free < size + SPARE:
                raise files.Fail("no_space_here")
            part = scans / f".pocketside-{secrets.token_hex(16)}.part"
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            try:
                os.fchmod(fd, 0o644)
                # beside the service's own work: many pages are many megabytes. A cancel waits for its end
                copying = asyncio.ensure_future(asyncio.to_thread(copy, pdf, fd))
                try:
                    await asyncio.shield(copying)
                except asyncio.CancelledError:
                    await asyncio.wait([copying])
                    raise
                name = time.strftime("Scan %Y-%m-%d %H.%M.pdf", time.localtime(asked))
                return files.place(part, scans, name)
            finally:
                with contextlib.suppress(OSError):
                    part.unlink(missing_ok=True)
        except files.Fail as e:
            if e.code == "no_space_here":
                raise
            raise Refused(TEXT["saved_here"])
        except OSError as e:
            if e.errno in (errno.ENOSPC, errno.EDQUOT):
                raise files.Fail("no_space_here")
            raise Refused(TEXT["saved_here"])

    async def offer(self, saved, words, pages):
        if self.short:
            says = TEXT["partly"]
        elif words < SURE_ALL:
            says = TEXT["unread"]
        elif pages > 1:
            says = TEXT["searchable_pages"].format(n=pages)
        else:
            says = TEXT["searchable"]
        if self.svc.locked() is not False:
            self.held = says                     # said once, in one sentence, after unlocking
            return
        files_part = self.svc.part("files")
        if files_part is None:
            self.svc.tell(says, True)
            return
        n = files_part.keep("saved", value=saved, name=saved.name, size=saved.stat().st_size,
                            mime="application/pdf", show=False, opens=True)
        if n is None:
            files_part.tell(says, True)
            return
        buttons = [{"label": "Show in folder", "cmd": ["share", "folder", str(n)]},
                   {"label": "Open", "cmd": ["ask", "open", str(n)]}]
        files_part.popup(f"paper:{n}", says, buttons, pressed=True)

    # ---------- small things

    def new_folder(self):
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        folder = self.root / secrets.token_hex(16)
        folder.mkdir(mode=0o700)
        return folder

    def show(self, step, page, of):
        self.step = {"step": step, "page": page, "of": of}
        self.svc.publish()

    def say(self, text):
        """One sentence of ours. While this computer is locked it waits for the unlock, as a share's pop-up does."""
        if self.svc.locked() is not False:
            self.held = text
            return
        files_part = self.svc.part("files")
        if files_part is None:
            self.svc.tell(text)
        else:
            files_part.tell(text)

    def documents(self):
        try:
            p = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=5, check=False)
            found = Path(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else None
        except (OSError, subprocess.TimeoutExpired):
            found = None
        return found if found and found.is_absolute() else Path.home() / "Documents"

    # ---------- programs, in the box

    def box_argv(self, argv, rw, ro=None):
        """bwrap: /usr read-only, no /etc, no home, no network, its own process space; only `rw` is writable, and `ro`
        (a job's folder with the pictures of the others) read. Only read_page.py is ours in it."""
        cmd = ["nice", "-n", "19", "ionice", "-c", "3", "prlimit", f"--fsize={FILE_MOST}",
               self.tools["bwrap"], "--unshare-all", "--die-with-parent",
               "--new-session", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
               "--proc", "/proc", "--dev", "/dev", "--size", str(16 << 20), "--tmpfs", "/tmp"]
        cmd += ["--ro-bind", str(PAGE), str(PAGE)]
        if ro:
            cmd += ["--ro-bind", str(ro), str(ro)]
        cmd += ["--bind", str(rw), str(rw), "--chdir", str(rw), "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
                "--setenv", "HOME", str(rw), "--setenv", "TMPDIR", str(rw)]
        for k, v in STRICT_ENV.items():
            cmd += ["--setenv", k, v]
        return cmd + argv

    async def box(self, rw, argv, ro=None, limit=None):
        """Runs one program in the box and gives its exit code; what it says is not listened to. Killed after its
        limit, or when the job ends."""
        proc = await asyncio.create_subprocess_exec(*self.box_argv(argv, rw, ro), stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            await asyncio.wait_for(proc.wait(), limit or PROGRAM_LIMIT)
        except BaseException:
            # bwrap has --die-with-parent: when it is killed, nothing it started is left
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
            raise
        return proc.returncode
