# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A click that has not shown the window's picture 3 s later says "Still opening your phone…", once. Not when the
picture came in time, not while another part shows a card, and not for a window that opens again after a break."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
SAID = "Still opening your phone…"


def said(box):
    p = box.fake_dir / "popups.log"
    return [x for x in p.read_text(encoding="utf-8").splitlines() if x == SAID] if p.exists() else []


def run(mode=None, card=False, slow=None):
    box = W.new_box(mode=mode, **({"FAKE_SLOW_OPEN": str(slow)} if slow else {}))
    phone = W.start_phone(box, **PHONE)
    try:
        if card:
            box.command(["probe", "card", "on"])
        box.command(["screen", "open"])
        if slow:                                 # let the timer fire after the picture has shown
            W.wait_screen(box, "open", 15)
            time.sleep(slow + 1)
        else:
            time.sleep(4)
        first = len(said(box))
        if not slow:
            time.sleep(4)
        return first, len(said(box)), W.screen(box)["state"]
    finally:
        phone.close()
        box.close()


first, later, state = run(mode="silent")
L.check("a click with no picture after 3 s: the sentence says the phone is still opening",
        first == 1, (first, state))
L.check("the sentence is said once, not again for the same click", later == 1, later)
first, later, state = run(slow=15)
L.check("a click with the picture in time: no sentence", first == 0 and later == 0 and state == "open",
        (first, later, state))
first, later, state = run(mode="silent", card=True)
L.check("a click while another part shows a card: no sentence", first == 0 and later == 0, (first, later))

box = W.new_box(mode="silent")                   # a click, a close after 1 s, a click again: one sentence, for the second
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    time.sleep(1)
    box.command(["screen", "close"])
    time.sleep(0.5)
    box.command(["screen", "open"])
    time.sleep(6)
    L.check("a click, a close after 1 s, a click again: exactly one sentence, for the second click",
            len(said(box)) == 1, len(said(box)))
finally:
    phone.close()
    box.close()
L.finish()
