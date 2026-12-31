# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The restore of the selection after a press (MUST-1): a copy refused once is made again and the selection comes back
as it was; a copy refused twice is said in the log, with no pop-up, and the page still opens; a copy that runs out of
time is ended, so that it cannot copy later over a newer selection."""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
sys.path.insert(0, str(HERE / "_files_fake"))
import _rec  # noqa: E402

URL = "https://example.test/read-here"
ORIGINAL = "made-up words kept"
RESTORE = "page failed: restore"


def window(b, cls="firefox", address="0x2"):
    folder = b.run_dir / "hypr" / "test-session"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").touch()
    (b.fake_dir / "window.json").write_text(json.dumps({"address": address, "class": cls, "fullscreen": 0}))


def start():
    b = P.box()
    os.environ["FAKE_DIR"] = str(b.fake_dir)
    ph = P.connect(b)
    window(b)
    (b.fake_dir / "address_bar").write_text(URL)
    _rec.store("primary", ORIGINAL.encode(), "text/plain", False)
    return b, ph


def fault(b, mode):
    (b.fake_dir / "wl-copy.fault").write_text(mode)


def restores(b):
    """The copies made to the selection by the restore (not the emptying of it)."""
    return [c for c in b.calls("wl-copy") if "--type" in c["args"]]


def selection():
    got = _rec.read_clip("primary")
    return None if got is None else got[0].decode(errors="replace")


def pids(b):
    p = b.fake_dir / "wl-copy.pids"
    return [int(x) for x in p.read_text().split()] if p.exists() else []


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def notes(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


# refused once: the second copy restores the selection
b, ph = start()
try:
    fault(b, "refuse-once")
    ok, _ = b.command(["page"])
    opened = L.until(60, lambda: ph.opened == [URL])
    L.until(10, lambda: len(restores(b)) >= 2)
    time.sleep(0.5)
    L.check("a restore refused once is made again, and the selection comes back as it was (MUST-1)",
            bool(ok and opened and len(restores(b)) == 2 and selection() == ORIGINAL and RESTORE not in b.log()),
            (len(restores(b)), selection(), RESTORE in b.log()))
finally:
    b.close()

# refused always: said once in the log, no pop-up, and the page still opens
b, ph = start()
try:
    fault(b, "refuse")
    ok, _ = b.command(["page"])
    opened = L.until(60, lambda: ph.opened == [URL])
    L.until(30, lambda: RESTORE in b.log())
    time.sleep(0.5)
    L.check("a restore refused twice is said in the log and nowhere else, and the page still opens (MUST-1)",
            bool(ok and opened and len(restores(b)) == 2 and RESTORE in b.log() and "restore" not in notes(b).lower()),
            (len(restores(b)), RESTORE in b.log(), notes(b)[-160:]))
finally:
    b.close()

# hangs: each copy is ended at its limit, and none copies later over the selection
b, ph = start()
try:
    fault(b, "hang")
    ok, _ = b.command(["page"])
    opened = L.until(60, lambda: ph.opened == [URL])
    L.until(40, lambda: RESTORE in b.log())
    time.sleep(9)                                   # a copy that is not ended would copy at its 8 s
    ended = [pid for pid in pids(b) if not alive(pid)]
    L.check("a restore that runs out of time is ended, and nothing is copied late over the selection (MUST-1)",
            bool(ok and opened and pids(b) and len(ended) == len(pids(b)) and selection() != ORIGINAL),
            (pids(b), [alive(p) for p in pids(b)], selection()))
finally:
    b.close()

# nothing was selected before the press: the emptying after it is refused once, and then made again
b, ph = start()
try:
    _rec.empty("primary")
    fault(b, "clear-later")
    ok, _ = b.command(["page"])
    opened = L.until(60, lambda: ph.opened == [URL])
    L.until(30, lambda: not (b.fake_dir / "wl-copy.fault").exists())
    time.sleep(0.5)
    L.check("nothing selected before: an emptying refused once is made again, and the address is not left selected (MUST-1)",
            bool(ok and opened and selection() is None and RESTORE not in b.log()), (selection(), RESTORE in b.log()))
finally:
    b.close()
L.finish()
