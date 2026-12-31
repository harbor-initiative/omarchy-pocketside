# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window that does not start: a phone that refuses the server, and a picture that never comes (the state stays
opening for the limit, then the window fails and the phone is asked to sleep)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
from _window import new_box  # noqa: E402


def test_refused_and_no_picture():
    box = new_box()
    phone = W.start_phone(box, corner=108)
    try:
        phone.refuse = True
        box.command(["screen", "open"])
        failed = L.until(20, lambda: W.screen(box).get("state") == "closed" and W.screen(box).get("error"), 0.1)
        L.check("the phone refuses the server: the window fails and the state is closed",
                bool(failed) and W.screen(box)["error"]["code"] == "screen_failed", str(W.screen(box)))
        phone.refuse = False
        box.close()
        box = new_box(mode="silent")
        phone.close()
        phone = W.start_phone(box, corner=108)
        box.command(["screen", "open"])
        time.sleep(3)
        L.check("no picture yet: the state is opening", W.screen(box)["state"] == "opening", str(W.screen(box)))
        failed = L.until(25, lambda: W.screen(box).get("error") is not None, 0.2)
        L.check("no picture within the limit: the error says the screen didn't open",
                bool(failed) and W.screen(box)["error"]["code"] == "screen_failed"
                and W.screen(box)["state"] == "closed", str(W.screen(box)))
        L.check("no picture within the limit: the phone is asked to sleep",
                bool(L.until(3, lambda: any(m.get("do") == "sleep" for m in phone.seen), 0.05)))
    finally:
        phone.close()
        box.close()


def test_long_line_from_scrcpy():
    box = new_box(mode="longline")
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["screen", "open"])
        opened = W.wait_screen(box, "open", 15)
        time.sleep(1)
        L.check("a line of 200 000 characters from scrcpy: the window opens and stays open",
                bool(opened) and W.screen(box)["state"] == "open", str(W.screen(box)))
        L.check("a line too long for the reader: no internal error is logged",
                "internal error" not in box.log(), box.log()[-200:])
    finally:
        phone.close()
        box.close()


test_refused_and_no_picture()
test_long_line_from_scrcpy()
L.finish()
