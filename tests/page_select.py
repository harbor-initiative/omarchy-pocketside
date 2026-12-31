# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The selection the person made and the page's address, on the test's browser stand-in: a selection of 20,000 characters
comes back whole; a selection over 1 MB stops the press before any key is sent; no window at all and nothing
copied says "copy the page's address", not a fault; a copy older than the copy's window of two minutes does not
open (the window here is one second); a press stopped in the middle puts the selection back."""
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
COPY_FIRST = "page failed: copy_first"
SELECTION_LONG = "page failed: selection_long"
LONG_SAID = "That selection is too long. Select the address alone, then press again."


def window(b, cls="firefox", address="0x2", raw=None):
    folder = b.run_dir / "hypr" / "test-session"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").touch()
    body = raw if raw is not None else json.dumps({"address": address, "class": cls, "fullscreen": 0})
    (b.fake_dir / "window.json").write_text(body)


def selection():
    got = _rec.read_clip("primary")
    return None if got is None else got[0].decode()


def key_sends(b):
    return [c["args"] for c in b.calls("hyprctl") if c["args"][:1] == ["dispatch"]]


def start(address_bar=URL, **kw):
    b = P.box(**kw)
    os.environ["FAKE_DIR"] = str(b.fake_dir)
    ph = P.connect(b)
    window(b)
    if address_bar is not None:
        (b.fake_dir / "address_bar").write_text(address_bar)
    return b, ph


# a selection of 20,000 characters is put back whole
big = "made-up words " * 1538 + "end"
b, ph = start()
try:
    _rec.store("primary", big.encode(), "text/plain", False)
    ok, _ = b.command(["page"])
    opened = L.until(30, lambda: ph.opened == [URL])
    time.sleep(0.5)
    L.check("a selection of 20,000 characters comes back whole after the press",
            bool(ok and opened and selection() == big), (len(selection() or ""), len(big)))
finally:
    b.close()

# a selection of 210 KB, more than one read of the pipe, comes back whole too
medium = "made-up words " * 15000
b, ph = start()
try:
    _rec.store("primary", medium.encode(), "text/plain", False)
    ok, _ = b.command(["page"])
    opened = L.until(20, lambda: ph.opened == [URL])
    time.sleep(0.5)
    L.check("a selection of 210 KB comes back whole after the press",
            bool(ok and opened and selection() == medium), (len(selection() or ""), len(medium)))
finally:
    b.close()

# a selection over 1 MB: the press stops before any key, and the selection is not touched
huge = "m" * ((1 << 20) + 10)
b, ph = start()
try:
    _rec.store("primary", huge.encode(), "text/plain", False)
    ok, _ = b.command(["page"])
    L.until(20, lambda: SELECTION_LONG in b.log())
    time.sleep(0.5)
    said = (b.fake_dir / "notify.log").read_text() if (b.fake_dir / "notify.log").exists() else ""
    L.check("a selection over 1 MB: no key is sent, nothing opens, the selection stays as it was",
            ok and key_sends(b) == [] and ph.opened == [] and selection() == huge and SELECTION_LONG in b.log(),
            (len(key_sends(b)), len(selection() or "")))
    L.check("a selection over 1 MB is said to be too long, not to be a copy problem",
            LONG_SAID in said and "Copy the page's address" not in said, said[-300:])
finally:
    b.close()

# no window at all, nothing copied: the person is asked to copy the address, not told it failed
b, ph = start(address_bar=None)
try:
    window(b, raw="null")
    _rec.store("regular", b"", "text/plain", False)
    ok, _ = b.command(["page"])
    L.until(20, lambda: "page failed:" in b.log())
    log = b.log()
    L.check("no window and nothing copied: the press says to copy the address",
            ok and COPY_FIRST in log and "page failed: failed" not in log, log[-200:])
finally:
    b.close()

# a copy older than the copy's window does not open, here with a one-second window
b = P.box(options=("clipboard",), stand_ins={"page": str(HERE / "_files_limits.py")},
          env={"PK_LIMITS": json.dumps({"RECENT_COPY": 1})})
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b, "org.example.notes")
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    _rec.store("regular", (URL + "\n").encode(), "text/plain;charset=utf-8", False)
    L.until(10, lambda: ph.clip_got)                        # the watcher has seen the copy
    time.sleep(1.5)                                        # and it is older than the one-second window
    b.command(["page"])
    L.check("a copy older than the copy's window does not open",
            bool(L.until(20, lambda: COPY_FIRST in b.log())) and ph.opened == [], (ph.opened, b.log()[-160:]))
finally:
    b.close()

# a press stopped in the middle puts the selection back
b, ph = start(address_bar=None)
try:
    _rec.store("primary", b"made-up words", "text/plain", False)
    ok, _ = b.command(["page"])
    L.until(5, lambda: len(key_sends(b)) >= 1)
    time.sleep(0.2)
    b.stop()
    L.check("a press stopped in the middle puts the selection back",
            ok and selection() == "made-up words", selection())
finally:
    b.close()

# the selection is put back as the bytes it was, even when they are not valid text
raw = b"made-up \xff words"
b, ph = start(address_bar=None)
try:
    _rec.store("primary", raw, "text/plain", False)
    ok, _ = b.command(["page"])
    L.until(5, lambda: len(key_sends(b)) >= 1)
    time.sleep(0.2)
    b.stop()
    got = _rec.read_clip("primary")
    L.check("a selection that is not valid text is put back as the same bytes",
            ok and got is not None and got[0] == raw, got)
finally:
    b.close()
L.finish()
