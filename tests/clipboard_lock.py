# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The clipboard with its switch on: text from the phone is not copied while the computer is locked, and is copied once
it is unlocked; a copy here over 100 KB is said, not dropped without a word."""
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

CLIP_MAX = 102_400
LONG = "That copy is too long to send to your phone."


def window(b):
    folder = b.run_dir / "hypr" / "test-session"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").touch()
    (b.fake_dir / "window.json").write_text(json.dumps({"address": "0x2", "class": "org.example.notes", "fullscreen": 0}))


def copies(b):
    return [c for c in b.calls("wl-copy")]


def notes(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    window(b)
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    b.cli("locked", "yes")
    time.sleep(1.0)
    before = len(copies(b))
    ph.clip_changed("made-up phone text, locked")
    time.sleep(2.0)
    L.check("locked: text from the phone is not copied to this computer",
            len(copies(b)) == before, copies(b)[before:])
    b.cli("locked", "no")
    L.until(8, lambda: (b.fake_dir / "watch.ready").exists())
    time.sleep(1.5)
    ph.clip_changed("made-up phone text, unlocked")
    L.check("unlocked: text from the phone is copied to this computer",
            bool(L.until(10, lambda: len(copies(b)) > before)), copies(b)[before:])
    _rec.store("regular", b"z" * (CLIP_MAX + 10), "text/plain;charset=utf-8", False)
    L.check("a copy here over 100 KB is said, not dropped without a word",
            bool(L.until(10, lambda: LONG in notes(b))), notes(b)[-160:])
finally:
    b.close()
L.finish()
