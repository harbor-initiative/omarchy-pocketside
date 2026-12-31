# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window's place, as pure arithmetic (no process): which monitor holds the window, what the place depends on,
the Lua calls' quoting, a monitor too small for a window (float only), and a monitor without its bars."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import placing  # noqa: E402

LEFT = {"name": "DP-1", "id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080, "scale": 1, "transform": 0,
        "reserved": [0, 0, 0, 0]}
RIGHT = {"name": "DP-2", "id": 1, "x": 1920, "y": 0, "width": 1920, "height": 1080, "scale": 1, "transform": 0,
         "reserved": [0, 0, 0, 0]}
PHONE = {"width": 1080, "height": 2340, "corner": 108}

# a window at the left edge of the right monitor, though its monitor field names the left one
edge = {"at": [1920, 40], "monitor": 0}
got = placing.monitor_of([LEFT, RIGHT], edge)
L.check("a window at the left edge of a monitor is on that monitor, whatever the monitor field says",
        got is RIGHT, got and got["name"])
inside = {"at": [1919, 40], "monitor": 1}
got = placing.monitor_of([LEFT, RIGHT], inside)
L.check("a window one pixel left of the edge is on the monitor before it", got is LEFT, got and got["name"])

k = placing.setup_key(LEFT, PHONE, "auto", 1344)
L.check("the phone's corner is part of the place: a new corner is placed again",
        k != placing.setup_key(LEFT, dict(PHONE, corner=200), "auto", 1344), "corner")
barred = dict(LEFT, reserved=[0, 40, 0, 0])
L.check("the monitor's bars are part of the place: a bar moved is placed again",
        k != placing.setup_key(barred, PHONE, "auto", 1344), "bars")
L.check("a window moved by hand is not part of the place",
        placing.setup_key(LEFT, PHONE, "auto", 1344) == placing.setup_key(dict(LEFT), PHONE, "auto", 1344), "same")

calls = placing.lua_calls({"w": 436, "h": 944, "x": 996, "y": 8, "rounding": 44}, "pocketside")
L.check("the rounding is sent as a quoted whole number, as Hyprland reads it",
        'value = "44"' in calls["rounding"], calls["rounding"])

tiny = dict(LEFT, height=400, reserved=[0, 300, 0, 0])
L.check("a monitor with less than 200 px of room for the window: no size and place (None)",
        placing.window_box(tiny, 1080, 2340, 108, "auto", 1344) is None, "room")
narrow = dict(LEFT, width=200)
L.check("a monitor with less than 200 px free across: no size and place (None)",
        placing.window_box(narrow, 1080, 2340, 108, "auto", 1344) is None, "free")

no_bars = {k2: v for k2, v in LEFT.items() if k2 != "reserved"}
L.check("a monitor without its bars counts as four zeros: the same place as with zeros",
        placing.window_box(no_bars, 1080, 2340, 108, "auto", 1344)
        == placing.window_box(LEFT, 1080, 2340, 108, "auto", 1344), "reserved")
L.finish()
