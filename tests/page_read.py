# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The address of a browser's page, read through the selection: the selection is emptied first, so that what is read is
what the keys selected; afterwards it is put back as it was, or emptied again when nothing was selected. Two presses
in a row on one page both open it. A selection that cannot be emptied stops the press before any key is sent. A focus
change while the address is read ends the press and still puts the selection back. The browser is a stand-in: the
keys, the window and the selection are the test's own (FAKE_DIR), not a real browser's."""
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

URL = "https://example.test/read-here"
MOVED = "The window changed. Press again."
NO_PRIMARY = "Couldn't read the page's address. Press again."
KEEPS = "Couldn't read an address from the address bar. Copy the address, then press again."


def window(b, cls="firefox", address="0x2"):
    """The active window as Hyprland's folder and the test's own window file say it is."""
    folder = b.run_dir / "hypr" / "test-session"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").touch()
    (b.fake_dir / "window.json").write_text(json.dumps({"address": address, "class": cls, "fullscreen": 0}))


def selection():
    """The selection as the test's stand-in holds it: None when nothing is selected."""
    got = _rec.read_clip("primary")
    return None if got is None else got[0].decode()


def said(b, why, sentence):
    """The press failed for this reason: the service's log says so, and the sentence was shown as a pop-up. A press
    takes a few seconds, and the command is answered when it starts, so the wait is longer than the press."""
    notes = b.fake_dir / "notify.log"
    return bool(L.until(20, lambda: f"page failed: {why}" in b.log() and notes.exists()
                        and sentence in notes.read_text()))


def key_sends(b):
    return [c["args"] for c in b.calls("hyprctl") if c["args"][:1] == ["dispatch"]]


def opened_pops(b):
    """How many pop-ups say the page is open on the phone: the last thing a press does, after its open."""
    notes = b.fake_dir / "notify.log"
    return notes.read_text().count("is open on your phone.") if notes.exists() else 0


def start(address_bar=URL):
    b = P.box()
    os.environ["FAKE_DIR"] = str(b.fake_dir)
    ph = P.connect(b)
    window(b)
    if address_bar is not None:
        (b.fake_dir / "address_bar").write_text(address_bar)
    return b, ph


# 1. two presses in a row on one page; nothing was selected beforehand
b, ph = start()
try:
    before = selection()
    ok1, _ = b.command(["page"])
    first = L.until(30, lambda: opened_pops(b) >= 1)     # the first press has ended: its pop-up is said
    time.sleep(0.3)                                      # and the press task is done, so the next press is not dropped
    after1 = selection()
    ok2, _ = b.command(["page"])
    second = L.until(30, lambda: opened_pops(b) >= 2)
    after2 = selection()
    L.check("two presses in a row on one page: both open the address", bool(ok1 and ok2 and first and second),
            ph.opened)
    L.check("with nothing selected beforehand, nothing is selected after either press (no address stays)",
            before is None and after1 is None and after2 is None, (before, after1, after2))
finally:
    b.close()

# 2. the very address selected beforehand: it is read again, and the selection is put back as it was
b, ph = start()
try:
    _rec.store("primary", URL.encode(), "text/plain", False)
    ok, _ = b.command(["page"])
    opened = L.until(30, lambda: ph.opened == [URL])
    L.check("the address selected beforehand is read: the page opens", bool(ok and opened), ph.opened)
    L.check("the address selected beforehand is put back as it was", selection() == URL, selection())
finally:
    b.close()

# 3. other text selected beforehand: it is put back, and the page still opens
b, ph = start()
try:
    _rec.store("primary", b"made-up words", "text/plain", False)
    ok, _ = b.command(["page"])
    opened = L.until(30, lambda: ph.opened == [URL])
    L.check("text selected beforehand: the page opens and the selection is put back",
            bool(ok and opened) and selection() == "made-up words", (ph.opened, selection()))
finally:
    b.close()

# 4. a focus change while the address is read: nothing opens, the selection goes back as it was
for before, label in ((b"made-up words", "text"), (None, "nothing")):
    b, ph = start()
    try:
        if before is not None:
            _rec.store("primary", before, "text/plain", False)
        (b.fake_dir / "focus_moves").write_text("1")
        ok, _ = b.command(["page"])
        logged = said(b, "moved", MOVED)                 # logged only after the selection is put back
        expect = "made-up words" if before is not None else None
        L.check(f"a focus change mid-read ({label} selected before): nothing opens, the selection is put back",
                ok and ph.opened == [] and logged and selection() == expect, (ph.opened, selection()))
    finally:
        b.close()

# 5. the selection cannot be emptied: the press stops before any key is sent, and the selection stays as it was
b, ph = start()
try:
    _rec.store("primary", b"made-up words", "text/plain", False)
    (b.fake_dir / "clear_fails").write_text("1")
    ok, _ = b.command(["page"])
    logged = said(b, "no_primary", NO_PRIMARY)
    L.check("a selection that cannot be emptied: no key is sent, nothing opens, the words stay selected",
            ok and logged and key_sends(b) == [] and ph.opened == [] and selection() == "made-up words",
            (key_sends(b)[:1], ph.opened, selection()))
finally:
    b.close()

# 6. the page keeps the keyboard: the address is not in the selection after the keys; nothing opens
b, ph = start(address_bar=None)
try:
    ok, _ = b.command(["page"])
    logged = said(b, "keeps", KEEPS)
    L.check("a page that keeps the keys: nothing opens, nothing is left selected", ok and logged and ph.opened == []
            and selection() is None, (ph.opened, selection()))
finally:
    b.close()

# 7. the very address selected beforehand, and a page that keeps the keys: that selection is not taken for the page
b, ph = start(address_bar=None)
try:
    _rec.store("primary", URL.encode(), "text/plain", False)
    ok, _ = b.command(["page"])
    logged = said(b, "keeps", KEEPS)
    L.check("the address selected beforehand, and the page keeps the keys: nothing opens, the selection stays as it was",
            ok and logged and ph.opened == [] and selection() == URL, (ph.opened, selection()))
finally:
    b.close()
L.finish()
