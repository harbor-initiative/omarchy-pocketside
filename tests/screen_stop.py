# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A window that is closed while its scrcpy ignores the stop signal: the process is killed 2 s after the stop, and
it is gone within a few seconds of the close."""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
box = W.new_box(mode="stubborn")
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    pid = int((box.fake_dir / "window.pid").read_text())
    box.command(["screen", "close"])
    start = time.monotonic()
    gone = None
    while time.monotonic() - start < 8:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            gone = time.monotonic() - start
            break
        time.sleep(0.05)
    L.check("the window closed while scrcpy ignores the stop: it is gone within 5 s", gone is not None and gone < 5,
            f"{gone and round(gone, 2)} s")
finally:
    phone.close()
    box.close()
L.finish()
