# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What is typed in the phone's window reaches the phone: Escape is Back with the keys switch off; Ctrl and Super
with a key is a chord (Home) only with the keys switch on. The window's stand-in sends the key report it is given."""
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import touch  # noqa: E402
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

CTRL_SUPER = 0x99


def report(mods, *keys):
    ks = (list(keys) + [0] * 6)[:6]
    return bytes([13, 0, 0]) + struct.pack(">H", 8) + bytes([mods, 0, *ks])


def run(keys_on, typed):
    box = L.Box(env={"FAKE_SCREEN": "1", "FAKE_CONTROL": typed.hex()}, settings={"on": {"keys": keys_on}})
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["screen", "open"])
        L.until(5, lambda: len(phone.received) > 0, 0.05)
        time.sleep(0.3)
        return phone.received
    finally:
        phone.close()
        box.close()


def press(code):
    return struct.pack(">BBIII", 0, touch.DOWN, code, 0, 0)


esc = run(False, report(0, 0x29))
L.check("Escape in the window is Back on the phone", press(touch.BACK) in esc, esc[:40].hex())
off = run(False, report(CTRL_SUPER, 0x1E))
L.check("with the keys switch off, Ctrl and Super with a key send no Home", press(3) not in off, off[:40].hex())
on = run(True, report(CTRL_SUPER, 0x1E))
L.check("with the keys switch on, Ctrl and Super with a key send Home", press(3) in on, on[:40].hex())
L.finish()
