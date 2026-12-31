# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A window that Hyprland does not list at the first look is not settled by that look: the watch looks again soon,
and the window is floated and placed once it is listed. A size change re-places it at once."""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
MON = [{"id": 0, "name": "DP-1", "x": 0, "y": 0, "scale": 1.0, "focused": True, "width": 2560, "height": 1600,
        "reserved": [0, 26, 0, 0]}]
WIN = [{"class": "pocketside", "monitor": 0, "at": [100, 40], "size": [1, 1]}]
PLACING = re.compile(r"hl\.dsp\.window\.(resize|move|float|set_prop)")


def placing_calls(box):
    return [c[-1] for c in box.calls("hyprctl") if c and PLACING.search(c[-1])]


box = W.new_box()
phone = W.start_phone(box, **PHONE)
try:
    (box.fake_dir / "monitors.json").write_text(json.dumps(MON))
    (box.fake_dir / "clients.json").write_text("[]")
    box.command(["screen", "open"])
    opened = W.wait_screen(box, "open", 15)
    picture = time.monotonic()
    L.check("the picture comes; the window is not listed yet", bool(opened) and placing_calls(box) == [],
            placing_calls(box))
    time.sleep(0.5)
    (box.fake_dir / "clients.json").write_text(json.dumps(WIN))
    L.until(5, lambda: len(placing_calls(box)) >= 1)
    first_call = time.monotonic() - picture          # a look every 5 s would place it later than this
    L.until(5, lambda: len(placing_calls(box)) >= 4)
    calls = placing_calls(box)
    L.check("listed soon after the picture: floated, then placed (float, resize, move, rounding), before the 5 s look",
            len(calls) == 4 and "float" in calls[0] and first_call < 4.5, (len(calls), round(first_call, 2)))
    time.sleep(6)
    L.check("and placed once: the later looks change nothing", placing_calls(box) == calls, len(placing_calls(box)))
    changed = time.monotonic()
    box.command(["set", "size", "small"])
    L.until(5, lambda: len(placing_calls(box)) > len(calls))
    soon = time.monotonic() - changed
    L.until(5, lambda: len(placing_calls(box)) >= len(calls) + 3)
    again = placing_calls(box)[len(calls):]
    L.check("a size change re-places the window at once, not at the next 5 s look (resize, move, rounding)",
            len(again) == 3 and soon < 3, (len(again), round(soon, 2)))
    L.check("and a size change raises no fault in the log", box.log().count("option_changed") == 0,
            box.log().count("option_changed"))
finally:
    phone.close()
    box.close()
L.finish()
