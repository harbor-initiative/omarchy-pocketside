# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A lock that comes after a click was accepted, and before the window starts, means no window: nothing is opened,
nothing is said, and the window is not asked for again. The same holds for a window that would come back after a
break of its picture."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
LOCKED = "window ended (locked)"

box = W.new_box()
phone = W.start_phone(box, **PHONE)
try:
    box.command(["probe", "lock_on_gate"])
    ok, text = box.command(["screen", "open"])
    L.check("the click is accepted (the lock is not known yet)", ok is True, (ok, text))
    L.until(5, lambda: W.screen(box)["state"] == "closed")
    time.sleep(1)
    state = W.screen(box)
    L.check("a lock between the click and the start: no window, no error, nothing said",
            state["state"] == "closed" and state["error"] is None and W.scrcpy_runs(box) == 0,
            (state["state"], state["error"], W.scrcpy_runs(box)))
    L.check("and the refusal is one log line", box.log().count(LOCKED) == 1, box.log().count(LOCKED))
finally:
    phone.close()
    box.close()

box = W.new_box()
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    L.check("a window opens while the computer is not locked", bool(W.wait_screen(box, "open", 15)), "")
    box.command(["probe", "lock_on_gate"])
    box.command(["probe", "woke"])                  # a break of an open window: the next opening follows it
    L.until(8, lambda: W.screen(box)["state"] == "closed" and W.scrcpy_runs(box) == 1)
    time.sleep(2)
    state = W.screen(box)
    L.check("a window that would come back after a break, locked meanwhile: it is not opened again",
            state["state"] == "closed" and state["error"] is None and W.scrcpy_runs(box) == 1,
            (state["state"], state["error"], W.scrcpy_runs(box)))
finally:
    phone.close()
    box.close()

box = W.new_box(patch={"link.HELLO_LIMIT": 15})
phone = W.start_phone(box, hello_wait=3, **PHONE)
try:
    ok, text = box.command(["screen", "open"])
    L.check("a click before the greeting has given the size is accepted", ok is True, (ok, text))
    time.sleep(1)
    box.command(["locked", "yes"])
    L.until(5, lambda: W.screen(box)["state"] == "closed")
    time.sleep(3)
    state = W.screen(box)
    p = box.fake_dir / "popups.log"
    said = p.read_text(encoding="utf-8") if p.exists() else ""
    L.check("a lock while the phone's size is awaited: no window, no error, nothing said",
            state["state"] == "closed" and state["error"] is None and W.scrcpy_runs(box) == 0 and said == "",
            (state["state"], state["error"], W.scrcpy_runs(box), said))
    L.check("and the refusal is one log line", box.log().count(LOCKED) == 1, box.log().count(LOCKED))
finally:
    phone.close()
    box.close()
L.finish()
