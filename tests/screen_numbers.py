# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's numbers from its greeting are checked: a size outside 100 to 20 000 px, or a corner outside 0 to half
the shorter side, is taken as absent. Then the state keeps its keys, the window says it cannot open, and nothing
is placed with a number that cannot be right."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

CASES = [
    ("a height of 10^400", {"width": 1080, "height": 10 ** 400, "corner": 108}),
    ("a width of 1", {"width": 1, "height": 2340, "corner": 108}),
    ("a corner of a million", {"width": 1080, "height": 2340, "corner": 10 ** 6}),
]
for name, phone_kw in CASES:
    box = W.new_box()
    phone = None
    try:
        phone = W.start_phone(box, **phone_kw)
        state = box.state() or {}
        L.check(f"{name}: the state keeps its screen and sound keys", "screen" in state and "sound" in state,
                sorted(state)[:12])
        L.check(f"{name}: no overflow or internal error is logged",
                "OverflowError" not in box.log() and "internal error" not in box.log(), box.log()[-160:])
        if name.startswith("a corner"):
            box.command(["screen", "open"])
            W.wait_screen(box, "open", 15)
            L.check(f"{name}: the corner is taken as absent (the window's corner is 0)",
                    W.screen(box)["corner"] == 0.0, W.screen(box)["corner"])
        else:
            box.command(["screen", "open"])
            failed = L.until(10, lambda: W.screen(box).get("error"), 0.1)
            L.check(f"{name}: the window fails with a sentence and no scrcpy starts",
                    bool(failed) and failed["code"] == "screen_failed" and W.scrcpy_runs(box) == 0,
                    (failed, W.scrcpy_runs(box)))
    finally:
        if phone:
            phone.close()
        box.close()
L.finish()
