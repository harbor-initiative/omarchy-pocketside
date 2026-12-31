# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A click before the phone's greeting has given its size waits for it, 5 s at most. Then the window opens; or it says
the screen did not open; or a close during the wait ends it without a sentence."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
DIDNT = "The phone's screen didn't open. Try again."
GREETING = {"link.HELLO_LIMIT": 15}        # the greeting's own limit, as in the service: a held-back greeting is waited for


def said(box, text):
    p = box.fake_dir / "popups.log"
    return [x for x in p.read_text(encoding="utf-8").splitlines() if x == text] if p.exists() else []


box = W.new_box(patch=GREETING)
phone = W.start_phone(box, hello_wait=3, **PHONE)
try:
    box.command(["screen", "open"])
    time.sleep(1)
    state = W.screen(box)
    L.check("a click before the greeting: the phase says opening, and no window yet",
            state["state"] == "opening" and W.scrcpy_runs(box) == 0, (state["state"], W.scrcpy_runs(box)))
    L.check("the click waits for the size, then the window opens", bool(W.wait_screen(box, "open", 10)), "")
    L.check("and it is one window", W.scrcpy_runs(box) == 1, W.scrcpy_runs(box))
finally:
    phone.close()
    box.close()

box = W.new_box(patch=GREETING)
phone = W.start_phone(box, hello_wait=9, **PHONE)
try:
    t0 = time.monotonic()
    box.command(["screen", "open"])
    L.until(12, lambda: W.screen(box)["state"] == "closed")
    took = time.monotonic() - t0
    L.until(3, lambda: said(box, DIDNT))
    state = W.screen(box)
    L.check("no size within 5 s: the screen did not open, once, with the sentence",
            4 <= took < 8 and state["error"] and state["error"]["code"] == "screen_failed"
            and len(said(box, DIDNT)) == 1 and W.scrcpy_runs(box) == 0,
            (round(took, 1), state["error"], len(said(box, DIDNT)), W.scrcpy_runs(box)))
    L.check("the failure is logged with its reason", box.log().count("window ended (no_size)") == 1,
            box.log().count("window ended (no_size)"))
finally:
    phone.close()
    box.close()

box = W.new_box(patch=GREETING)
phone = W.start_phone(box, hello_wait=9, **PHONE)
try:
    box.command(["screen", "open"])
    time.sleep(1)
    box.command(["screen", "close"])
    L.until(3, lambda: W.screen(box)["state"] == "closed")
    time.sleep(1)
    state = W.screen(box)
    L.check("a close during the wait ends it: closed, no error, no sentence, no window",
            state["state"] == "closed" and state["error"] is None and not said(box, DIDNT)
            and W.scrcpy_runs(box) == 0, (state["state"], state["error"], W.scrcpy_runs(box)))
    L.check("and the close is logged as asked", box.log().count("window ended (asked)") == 1, "")
finally:
    phone.close()
    box.close()
L.finish()
