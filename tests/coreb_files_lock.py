#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""files.send and files.choose refuse while the computer is locked or its lock is unknown; after the unlock a
send is accepted and arrives on the phone."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="coreb-files-lock-"))
try:
    src = work / "send.bin"
    src.write_bytes(b"made-up bytes\n")
    b = P.box(locked="yes", options=("photos",))
    try:
        ph = P.connect(b)
        ok, text = b.command(["send", str(src)])
        L.check("send with a file is refused while the computer is locked", not ok and text == "Unlock this computer first.",
                (ok, text))
        ok, text = b.command(["send"])
        L.check("choose is refused while the computer is locked", not ok and text == "Unlock this computer first.",
                (ok, text))
        (b.pocketside_run / "locked").unlink(missing_ok=True)
        ok, text = b.command(["send", str(src)])
        L.check("an unknown lock counts as locked for send", not ok and text == "Unlock this computer first.",
                (ok, text))
        ok, text = b.command(["send"])
        L.check("an unknown lock counts as locked for choose", not ok and text == "Unlock this computer first.",
                (ok, text))
        b.command(["locked", "no"])
        ok, text = b.command(["send", str(src)])
        L.check("after the unlock send is accepted", ok and text == "", (ok, text))
        L.until(15, lambda: src.name in ph.received)
        L.check("the unlocked send arrives on the phone", src.name in ph.received, list(ph.received))
    finally:
        b.close()
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
