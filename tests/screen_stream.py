# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A data stream that the phone never opens: after the wait of 8 s the window's side closes it, and says so in one
log line. A stream that comes in time says nothing."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
NO_STREAM = "window ended (no_stream)"

box = W.new_box()
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    time.sleep(10)
    L.check("every stream comes in time: no line about a stream", box.log().count(NO_STREAM) == 0,
            box.log().count(NO_STREAM))
finally:
    phone.close()
    box.close()

box = W.new_box()
phone = W.start_phone(box, skip_stream="control", **PHONE)
try:
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    time.sleep(11)
    L.check("the control stream never opens: one line after its 8 s wait", box.log().count(NO_STREAM) == 1,
            box.log().count(NO_STREAM))
finally:
    phone.close()
    box.close()
L.finish()
