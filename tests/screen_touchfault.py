# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A fault in the touch translator, while a window runs: the control messages pass on unchanged, one line says so,
and the next window tries the translator again (the fault is kept for one window only). Any kind of fault, not only
a ValueError, counts."""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
KEY = struct.pack(">BBIII", 0, 0, 4, 0, 0)            # one key message, as scrcpy sends it: 14 bytes
box = W.new_box(FAKE_CONTROL=KEY.hex())
phone = W.start_phone(box, **PHONE)
try:
    (box.fake_dir / "touch_break").write_text("")
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    L.until(5, lambda: phone.received, 0.05)
    L.check("the translator fails: the control message reaches the phone unchanged", phone.received == KEY,
            phone.received.hex())
    L.check("the translator fails: one line says so, with the kind of fault",
            box.log().count("touch gestures failed (IndexError), input passes unchanged") == 1, box.log()[-120:])
    (box.fake_dir / "touch_break").unlink()
    box.command(["screen", "close"])
    W.wait_screen(box, "closed")
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    calls = (box.fake_dir / "touch_calls").read_text().count("1") if (box.fake_dir / "touch_calls").exists() else 0
    L.check("the next window tries the translator again", calls == 2, calls)
finally:
    phone.close()
    box.close()
L.finish()
