#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop step run alone with `--auto`, as the service runs it when the switches keys or dock change: no question,
no terminal, no phone, a second or two, and the same result when it runs again. A busy setup refuses it at once. The
desktop module is a stand made in the test's copy only; the real one is built separately."""
import fcntl
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

STUB = '''# test stand for the desktop step: one file, placed through the record
import os
from pathlib import Path


def place(rec, say):
    path = Path(os.environ["HOME"]) / ".local/share/applications/pocketside.desktop"
    rec.place_file(path, b"[Desktop Entry]\\nName=Pocketside\\n", mode=0o644)
'''
QUESTION = "Check that this is your phone, then type the six digits"
box = B.SetupBox()
src = box.src
desk = src / "desktop"
desk.mkdir(exist_ok=True)
(desk / "__init__.py").write_text(STUB)
placed_file = box.home / ".local/share/applications/pocketside.desktop"


def digests():
    return (hashlib.sha256(placed_file.read_bytes()).hexdigest(), placed_file.stat().st_mtime_ns)


box.fresh()
box.phone_set(announced=[], pairing=[], reachable=[])          # the phone is away: nothing announces it

HARNESS = ("code=", "step=", "changes=")


def said(text):
    """The lines setup itself printed: the test's own lines (the code, the step, the count of changes) are left out."""
    return [line for line in text.splitlines() if not line.startswith(HARNESS)]


start = time.monotonic()
code, text = B.child(src, "desktop", 0, auto=True, stdin="123456\n")
took = time.monotonic() - start
S.check("desktop --auto with nothing to tell: finishes and prints nothing at all",
        code == 0 and not said(text), said(text))
S.check("desktop --auto: asks no question, though a line is on its input", QUESTION not in text, text.strip()[-200:])
S.check("desktop --auto: the phone is not touched at all", not box.calls(), box.calls()[:2])
S.check(f"desktop --auto: a second or two (took {took:.2f} s)", took < 3.0, round(took, 2))
S.check("desktop --auto: the file is placed and listed in the record", placed_file.is_file() and any(
    it["kind"] == "file" and it["what"] == "~/.local/share/applications/pocketside.desktop"
    for it in json.loads((box.home / ".local/state/pocketside/placed.json").read_text())["items"]))

before = digests()
code2, text2 = B.child(src, "desktop", 0, auto=True, stdin="")
S.check("desktop --auto again: finishes, and changes nothing (sha256 and mtime)",
        code2 == 0 and digests() == before, text2.strip()[-200:])

code3, text3 = B.child(src, "pair", 0, auto=True, stdin="")
S.check("--auto names only bridge, connected and desktop: pair is refused and nothing is paired",
        code3 != 0 and "only runs: bridge, connected, desktop" in text3 and not box.calls(), text3.strip()[-200:])

lock_path = box.run / "pocketside" / "setup.lock"
lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
with open(lock_path, "w") as held:
    fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    start = time.monotonic()
    code4, text4 = B.child(src, "desktop", 0, auto=True, stdin="")
    busy_took = time.monotonic() - start
S.check("a busy setup: desktop --auto is refused at once, quietly and with no question",
        code4 != 0 and not said(text4) and busy_took < 3.0 and QUESTION not in text4, text4.strip()[-200:])

(desk / "__init__.py").unlink()
code5, text5 = B.child(src, "desktop", 0, auto=True, stdin="")
S.check("no desktop module in this copy, under --auto: the one thing to tell is said as one line",
        code5 == 0 and said(text5) == ["Window rules and keys aren't in this copy yet. The phone's window works anyway."],
        said(text5))

TALK = '''# test stand for the desktop step: two sentences for the person
def place(rec, say):
    say("First thing.")
    say("Second thing.")
'''
(desk / "__init__.py").write_text(TALK)
code6, text6 = B.child(src, "desktop", 0, auto=True, stdin="")
S.check("desktop --auto: all its sentences come out as one line, and the run still exits 0",
        code6 == 0 and said(text6) == ["First thing. Second thing."], (code6, said(text6)))

box.cleanup()
S.finish()
