# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Parts of the files code read in-process, where a box cannot reach them: a move that fails leaves no reserved name;
a copy given to the clipboard is not sent back to the phone; a save that ends with an unexpected error leaves the
file answerable again."""
import asyncio
import base64
import collections
import errno
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import files  # noqa: E402
import share  # noqa: E402

files.WL_COPY = files.WL_PASTE = "wl-test-stand-in"       # truthy: nothing is run here


class Svc:
    def __init__(self, locked):
        self.state = locked
        self.link = self

    def locked(self):
        return self.state

    def connected(self, *a):
        return True

    def option(self, name):
        return True


def place_failure():
    """The move into the folder fails after the name was reserved: no empty file is left under the name."""
    d = Path(tempfile.mkdtemp(prefix="pk-w2e-place-"))
    real_link, real_replace = os.link, os.replace
    try:
        part = d / "part.bin"
        part.write_bytes(b"made-up bytes")
        folder = d / "folder"
        folder.mkdir()

        def no_link(*a, **k):
            raise OSError(errno.EPERM, "no hard links here")

        def bad_replace(*a, **k):
            raise OSError(errno.EIO, "made-up fault")
        os.link, os.replace = no_link, bad_replace
        raised = None
        try:
            files.place(part, folder, "photo.jpg")
        except OSError as e:
            raised = e
        finally:
            os.link, os.replace = real_link, real_replace
        L.check("a move that fails leaves no empty reserved file under the name",
                raised is not None and os.listdir(folder) == [], (raised, os.listdir(folder)))
    finally:
        shutil.rmtree(d, ignore_errors=True)


async def give_is_not_sent_back():
    """A text given to the clipboard is not sent back to the phone when the copy's own hook line comes."""
    part = files.Part.__new__(files.Part)
    part.svc = Svc(False)
    clip = files.Clipboard(part)
    clip.on = True

    async def copy(data, mime):
        return True
    clip.copy = copy
    given = await clip.give("made-up text")
    clip.local(b"data " + base64.b64encode(b"made-up text"))
    L.check("a text given to the clipboard is not sent back to the phone",
            given and clip.outgoing is None, (given, clip.outgoing))


async def failed_save_is_asked_again():
    """A save that ends with an error that is not a disk fault leaves the file answerable again."""
    part = files.Part.__new__(files.Part)
    part.svc = Svc(False)
    real = files.folder_for

    async def broken(svc, kind):
        raise RuntimeError("made-up fault")
    files.folder_for = broken
    e = {"kind": "file", "value": Path(__file__), "mime": "image/jpeg", "size": 3, "name": "x.jpg", "saving": True}
    raised = None
    try:
        await part.save(1, e)
    except RuntimeError as err:
        raised = err
    finally:
        files.folder_for = real
    L.check("a save that ends with an unexpected error is answerable again",
            raised is not None and "saving" not in e, (raised, sorted(e)))


class Down(Svc):
    def connected(self, *a):
        return False


def clipboard_not_ready_while_down():
    """The clipboard is not named ready while the phone is not connected and nothing runs."""
    p = files.Part.__new__(files.Part)
    p.svc = Down(False)
    p.clip = files.Clipboard(p)
    p.clip.on = True
    names = p.names()
    L.check("the clipboard is not named ready while nothing runs", "clipboard" not in names, names)


async def missed_is_in_the_pop_up():
    """The pop-up of a share that brought fewer than it was sent says how many did not arrive, in files."""
    said = []

    class FilesStub:
        def tell(self, text, pressed=False):
            said.append(text)

        def popup(self, key, text, buttons, pressed=False):
            said.append(text)

        def keep(self, *a, **k):
            return 1

    p = share.Part.__new__(share.Part)
    p.svc = Svc(False)
    p.files = lambda: FilesStub()
    await share.Part.tell_saved(p, [], 1, 3)
    d = Path(tempfile.mkdtemp(prefix="pk-w2e-missed-"))
    try:
        kept = d / "kept.bin"
        kept.write_bytes(b"made-up bytes")
        await share.Part.tell_saved(p, [(kept, "application/octet-stream")], 1, 3)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    L.check("a share that brought fewer than sent says how many files did not arrive",
            said == ["1 of 3 files did not arrive.",
                     "Saved in your From phone folder. 1 of 3 files did not arrive."], said)


def photo_queue_limit():
    """Eight photos wait; a ninth one asked for while they wait is refused as busy, and that is said."""
    p = files.Part.__new__(files.Part)
    p.svc = Svc(False)
    p.photos = {"items": [{"id": f"img:{i}", "kind": "image", "name": f"p{i}.jpg"} for i in range(1, 11)]}
    p.queues = {"to_phone": collections.deque(), "from_phone": collections.deque()}
    p.copying, p.quiet, p.both, p.here = None, set(), set(), {}
    p.keep_awhile = lambda: None
    p.work = lambda kind, job: p.queues[kind].append(job)
    answers = [p.fetch(f"img:{i}") for i in range(1, 11)]
    taken = [a for a, _ in answers if a]
    L.check("nine photos at once: eight are taken and the ninth is refused as busy",
            len(taken) == 8 and answers[8] == (False, files.TEXT["queue_full"]), (len(taken), answers[8:9]))


def short_copy_refused():
    """A copy into a From phone folder that comes out short, with no error, is refused: no file is left under the
    name, and the part is removed."""
    d = Path(tempfile.mkdtemp(prefix="pk-w2e-short-"))
    real = shutil.copyfileobj
    try:
        src = d / "held.bin"
        src.write_bytes(b"made-up bytes" * 1000)
        folder = d / "folder"
        folder.mkdir()

        def short(inp, out, n):                  # writes a tenth of what there is, and reports no error
            out.write(inp.read(1300))
        shutil.copyfileobj = short
        raised = None
        try:
            files.copy_into(src, folder, "held.bin")
        except OSError as e:
            raised = e
        finally:
            shutil.copyfileobj = real
        L.check("a copy that comes out short is refused: no file under the name, no part left",
                raised is not None and os.listdir(folder) == [], (raised, os.listdir(folder)))
    finally:
        shutil.copyfileobj = real
        shutil.rmtree(d, ignore_errors=True)


place_failure()
asyncio.run(give_is_not_sent_back())
asyncio.run(failed_save_is_asked_again())
clipboard_not_ready_while_down()
photo_queue_limit()
short_copy_refused()
asyncio.run(missed_is_in_the_pop_up())
L.finish()
