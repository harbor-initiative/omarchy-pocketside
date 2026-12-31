# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""From a window that is not a browser, the page is the address copied just before, and only while the clipboard
switch is on. With the switch off, a press reads the clipboard once, on the person's own press, and nothing is read on
its own: a copy made since the press that found nothing opens on the next press; a copy marked as a password's is
never read.
In a browser the page in front comes first: with the switch off, a press that finds no address takes the copy only when the
second press reads no address either, and a copy made before a press that failed does not win over the page in front.
A copy from another window never opens. The browser's keys and selection are the test stand-ins'."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "_files_fake"))
import _rec  # noqa: E402

URL = "https://example.test/copied-just-now"
OLD = "https://example.test/copied-before"
PAGE = "https://example.test/read-here"


def window(b, cls, address="0x2"):
    """The active window as Hyprland's folder and the test's own window file say it is."""
    folder = b.run_dir / "hypr" / "test-session"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").touch()
    (b.fake_dir / "window.json").write_text(json.dumps({"address": address, "class": cls, "fullscreen": 0}))


b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes")
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    L.until(10, lambda: ph.clip_got)                        # the watcher has seen the copy
    b.command(["page"])
    L.check("from a window that is not a browser: the address copied just before opens on the phone",
            bool(L.until(10, lambda: ph.opened == [URL])), ph.opened)
finally:
    b.close()

b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes")
    _rec.store("regular", b"made-up words, not an address\n", "text/plain;charset=utf-8", False)
    time.sleep(1)
    ok, _ = b.command(["page"])
    time.sleep(3)
    reads = [c["args"] for c in b.calls("wl-paste")]
    L.check("switch off: the first press reads the clipboard once, nothing else, and nothing is opened",
            ok and ph.opened == [] and len(reads) == 2 and reads[0] == ["--list-types"]
            and not any("--watch" in a for a in reads), (ph.opened, reads))
    L.check("switch off: the press says to copy the address, then press again (logged as copy_first)",
            "page failed: copy_first" in b.log(), b.log()[-200:])
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)      # copied after that press
    time.sleep(1)
    b.command(["page"])
    L.check("switch off: a copy made since that press opens on the next press (within two minutes)",
            bool(L.until(10, lambda: ph.opened == [URL])), ph.opened)
finally:
    b.close()


# the address was on the clipboard at the press that found nothing; copied again, the next press opens it
b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes")
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    time.sleep(1)
    b.command(["page"])
    L.until(10, lambda: "page failed: copy_first" in b.log())
    L.check("switch off: the address already copied at the press that found nothing does not open (copy_first)",
            ph.opened == [], (ph.opened, b.log()[-120:]))
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)     # the same address, copied again
    time.sleep(1)
    b.command(["page"])
    L.check("the same address copied again after that press opens on the next press (no hash, no salt)",
            bool(L.until(10, lambda: ph.opened == [URL])), ph.opened)
finally:
    b.close()

b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes")
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", True)
    time.sleep(1)
    b.command(["page"])
    time.sleep(2)
    b.command(["page"])
    time.sleep(3)
    reads = [c["args"] for c in b.calls("wl-paste")]
    L.check("switch off: a copy marked as a password is never read, and nothing opens",
            ph.opened == [] and not any("--no-newline" in a for a in reads), (ph.opened, reads))
finally:
    b.close()

# in a browser with the switch off, an address copied before a press that failed does not win over the page in front
b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "firefox")
    _rec.store("regular", (OLD + "\n").encode(), "text/plain;charset=utf-8", False)
    time.sleep(1)
    b.command(["page"])                                        # no address in the address bar: this press fails
    L.until(40, lambda: "page failed:" in b.log())
    (b.fake_dir / "address_bar").write_text(PAGE)
    b.command(["page"])
    L.until(40, lambda: ph.opened != [])
    time.sleep(1)
    L.check("in a browser with the switch off, the page in front opens before an address copied before the failed press",
            ph.opened == [PAGE], ph.opened)
finally:
    b.close()

# in a browser with the switch off, the copy is taken when the second press reads no address either
b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "firefox")
    b.command(["page"])                                        # no address in the address bar: this press fails
    L.until(40, lambda: "page failed:" in b.log())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)     # copied after that press
    time.sleep(1)
    b.command(["page"])
    L.check("in a browser with the switch off, the copy made after the failed press opens when the page gives no address",
            bool(L.until(40, lambda: ph.opened == [URL])), ph.opened)
finally:
    b.close()

# a press in another window does not take the copy made after a failed press in this window
b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "firefox", address="0x2")
    b.command(["page"])
    L.until(40, lambda: "page failed:" in b.log())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    time.sleep(1)
    window(b, "firefox", address="0x3")
    b.command(["page"])
    time.sleep(10)
    L.check("a press in another window does not take the copy made after a failed press in this window",
            ph.opened == [], ph.opened)
finally:
    b.close()

# outside a browser: a press in another window does not take a copy made after a failed press in this window
b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes", address="0x2")
    _rec.store("regular", b"made-up words, not an address\n", "text/plain;charset=utf-8", False)
    time.sleep(1)
    b.command(["page"])
    L.until(40, lambda: "page failed: copy_first" in b.log())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    time.sleep(1)
    window(b, "org.example.notes", address="0x3")
    b.command(["page"])
    time.sleep(6)
    L.check("outside a browser, a press in another window does not take the copy made after a failed press",
            ph.opened == [], ph.opened)
finally:
    b.close()

# with the switch on: a press in another window does not take a copy made after a failed press in this window
b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "firefox", address="0x2")
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    b.command(["page"])                                        # no address in the address bar: this press fails
    L.until(40, lambda: "page failed:" in b.log())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    L.until(10, lambda: ph.clip_got)                        # the watcher has seen the copy
    window(b, "firefox", address="0x3")
    b.command(["page"])
    time.sleep(10)
    L.check("with the switch on, a press in another window does not take the copy made after a failed press",
            ph.opened == [], ph.opened)
finally:
    b.close()

# with the switch on, an address copied before a press that failed is not taken by the next press
b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "firefox")
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    _rec.store("regular", (OLD + "\n").encode(), "text/plain;charset=utf-8", False)
    L.until(10, lambda: ph.clip_got)                        # the watcher has seen the copy, before the press fails
    b.command(["page"])                                        # no address in the address bar: this press fails
    L.until(40, lambda: "page failed:" in b.log())
    time.sleep(1)
    b.command(["page"])
    time.sleep(10)
    L.check("with the switch on, an address copied before a press that failed is not taken by the next press",
            ph.opened == [], ph.opened)
finally:
    b.close()
L.finish()
