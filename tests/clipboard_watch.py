# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The clipboard both ways while its switch is on: text copied here goes to the phone; a marked copy (a password
manager's hint) never leaves; text from the phone goes to wl-copy on standard input, never as an argument, never with
-c or --clear; and the same text is not sent back and forth."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "_files_fake"))
import _rec  # noqa: E402

MADE_UP = "made-up text from the test, not anyone's"
b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    L.check("the watch runs while the switch is on and the phone is connected",
            bool(L.until(5, lambda: (b.fake_dir / "watch.ready").exists())))
    _rec.store("regular", b"first copy made here\n", "text/plain;charset=utf-8", False)
    got = L.until(10, lambda: ph.clip_got)
    L.check("text copied here reaches the phone", bool(got) and got[-1].startswith(b"first copy made here"),
            got and got[-1][:30])

    _rec.store("regular", b"marked copy, not for the phone\n", "text/plain;charset=utf-8", True)
    time.sleep(2)
    L.check("a marked copy never reaches the phone", len(ph.clip_got) == 1, len(ph.clip_got))

    ph.clip_changed(MADE_UP)
    back = L.until(10, lambda: _rec.read_clip("regular") and _rec.read_clip("regular")[0].startswith(MADE_UP.encode()))
    L.check("text from the phone is put on the computer's clipboard", bool(back))
    calls = b.calls("wl-copy")
    L.check("wl-copy gets the text on standard input, never as an argument: no call has text in it",
            calls and not any(c.get("text_as_argument") for c in calls)
            and not any(MADE_UP in " ".join(c["args"]) for c in calls), [c["args"] for c in calls])
    L.check("wl-copy is never told to clear: no -c, no --clear",
            not any(a in ("-c", "--clear") for c in calls for a in c["args"]) and not any(c.get("clear") for c in calls))

    time.sleep(3)
    L.check("the same text does not go back to the phone (no loop)", len(ph.clip_got) == 1, len(ph.clip_got))
    L.check("the phone's text is logged by its size only", MADE_UP not in b.log())
finally:
    b.close()
L.finish()
