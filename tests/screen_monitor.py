# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""With two monitors: the window opens on the focused one; after that it stays on the monitor it is on, and nothing
moves it while that monitor, its scale and its bar are as they were. A Lua call that Hyprland refuses is logged once
for each window. The monitors and the window come from the hyprctl stand-in's files."""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
import placing  # noqa: E402
import settings  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
LONGEST = min(settings.picture("medium", True)[0], PHONE["height"])
FLOAT = "hl.dsp.window.float"


def monitors(focused, scale2=1.0):
    """DP-1 at the origin and DP-2 to its right; the focused one is named by its id."""
    common = {"width": 2560, "height": 1600, "reserved": [0, 26, 0, 0]}
    return [{"id": 0, "name": "DP-1", "x": 0, "y": 0, "scale": 1.0, "focused": focused == 0, **common},
            {"id": 1, "name": "DP-2", "x": 2560, "y": 0, "scale": scale2, "focused": focused == 1, **common}]


def write(box, mons, on, field=None):
    """The monitors, and the window in the top-left of the monitor with this id (None: no window yet). Its monitor
    field says `field` when given (Hyprland's field can lag behind a window a program moved), else `on`."""
    (box.fake_dir / "monitors.json").write_text(json.dumps(mons))
    if on is None:
        wins = []
    else:
        at = next(m["x"] for m in mons if m["id"] == on) + 100
        wins = [{"class": "pocketside", "monitor": on if field is None else field, "at": [at, 40], "size": [1, 1]}]
    (box.fake_dir / "clients.json").write_text(json.dumps(wins))


def calls(box):
    return [c[-1] for c in box.calls("hyprctl") if c]


def moves(box):
    """Every window move the service made, as (x, y), in order."""
    return [(int(m[1]), int(m[2])) for m in (re.search(r"hl\.dsp\.window\.move\(\{ x = (\d+), y = (\d+), ", t)
                                             for t in calls(box)) if m]


def place_on(mon):
    """The (x, y) the formula gives on this monitor for the medium picture at home, auto size."""
    box = placing.window_box(mon, PHONE["width"], PHONE["height"], PHONE["corner"], "auto", LONGEST)
    return (box["x"], box["y"])


def start(**extra):
    box = L.Box(env={"FAKE_SCREEN": "1"}, settings={"quality": "medium", "size": "auto", **extra}, network="wifi")
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    return box


def quiet(box, seconds=6):
    """Lets the watch look at least once (it looks every WATCH seconds, 5) and returns True when it moved nothing."""
    before = len(moves(box))
    time.sleep(seconds)
    return len(moves(box)) == before


box = start()
phone = None
try:
    write(box, monitors(focused=1), on=1)
    phone = W.start_phone(box, **PHONE)
    box.command(["screen", "open"])
    W.wait_screen(box, "open")
    L.until(8, lambda: moves(box), 0.05)
    first = moves(box)
    L.check("opening: the window goes to the focused monitor, DP-2",
            first == [place_on(monitors(1)[1])], f"{first} wanted {[place_on(monitors(1)[1])]}")
    L.check("opening: the window is made floating before it is placed", any(FLOAT in t for t in calls(box)))

    write(box, monitors(focused=0), on=1)
    L.check("the focus moves to DP-1: the window on DP-2 is not moved", quiet(box), moves(box))

    write(box, monitors(focused=0), on=0)
    L.check("moved by hand to DP-1: the window is not moved back while the monitors are unchanged", quiet(box),
            moves(box))

    before = len(moves(box))
    write(box, monitors(focused=0, scale2=1.5), on=0, field=1)
    quiet_scale = quiet(box, 7)
    L.check("DP-2's scale changes while the window is on DP-1: the window stays where it was put",
            quiet_scale and len(moves(box)) == before, moves(box)[before:])

    bars = monitors(focused=0, scale2=1.5)
    bars[0]["reserved"] = [0, 60, 0, 0]
    before = len(moves(box))
    write(box, bars, on=0)
    L.until(8, lambda: len(moves(box)) > before, 0.05)
    got = moves(box)[before:]
    L.check("the bar of DP-1, the monitor the window is on, moves: the window is placed again on DP-1",
            got[-1:] == [place_on(bars[0])] if got else False, f"{got} wanted {place_on(bars[0])}")

    write(box, bars, on=1)
    L.check("moved by hand to DP-2 again: the window stays", quiet(box), moves(box))
    taller = [dict(bars[0], reserved=[0, 90, 0, 0]), bars[1]]
    write(box, taller, on=1)
    L.check("the bar of DP-1 moves while the window is on DP-2: the window stays", quiet(box), moves(box))
    write(box, taller, on=0)
    L.check("then moved by hand to DP-1: the window stays where it was put", quiet(box), moves(box))
    write(box, bars, on=1)
    L.check("and back to DP-2: the window stays", quiet(box), moves(box))
    left = [dict(bars[0], focused=True)]
    before = len(moves(box))
    write(box, left, on=0)                  # DP-2 is unplugged: Hyprland puts its window on DP-1
    L.until(8, lambda: len(moves(box)) > before, 0.05)
    got = moves(box)[before:]
    L.check("the monitor with the window is unplugged: the window is placed on the one that is left",
            got == [place_on(left[0])], f"{got} wanted {place_on(left[0])}")
    L.check("and only once", quiet(box), moves(box)[before:])
finally:
    if phone:
        phone.close()
    box.close()

box = start()
phone = None
try:
    write(box, monitors(focused=0), on=0)
    phone = W.start_phone(box, **PHONE)
    (box.fake_dir / "lua_refused").write_text("")
    box.command(["screen", "open"])
    W.wait_screen(box, "open")
    L.until(8, lambda: any("hl.dsp.window.rounding" not in t and "set_prop" in t for t in calls(box)), 0.05)
    n = len(calls(box))
    box.command(["set", "size", "small"])
    L.until(8, lambda: len(calls(box)) >= n + 3, 0.05)
    counts = {v: box.log().count(f"Hyprland refused the window's {v}") for v in ("float", "resize", "move", "rounding")}
    L.check("a Lua call that Hyprland refuses is logged once for each window, though the window is placed twice",
            len(calls(box)) >= n + 3 and all(k == 1 for k in counts.values()), counts)
finally:
    if phone:
        phone.close()
    box.close()
L.finish()
