# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Where the window goes and how scrcpy is asked for the picture: three phone shapes on three monitor scales, the
sizes auto, small and large, and the qualities low, medium and high at home and away. The expected numbers are
written out here; they follow from the documented formula and were checked by hand for the
first row."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

# (name, width, height, corner) of the phone; the corner is in the phone's own pixels
SHAPES = [("19.5:9", 1080, 2340, 108), ("20:9", 1080, 2400, 108), ("square", 1000, 1000, 60)]
# (scale, expected box for medium, auto, 19.5:9 is a plain window) per monitor, a 2560 x 1600 panel at each scale
SCALES = [1.0, 1.5, 2.0]
# expected [w, h, x, y, rounding] of the window for auto (medium, at home), by shape and scale
AUTO = {
    ("19.5:9", 1.0): [620, 1344, 1932, 34, 62],
    ("19.5:9", 1.5): [414, 896, 1285, 34, 41],
    ("19.5:9", 2.0): [310, 672, 962, 34, 31],
    ("20:9", 1.0): [605, 1344, 1947, 34, 60],
    ("20:9", 1.5): [403, 896, 1295, 34, 40],
    ("20:9", 2.0): [302, 672, 970, 34, 30],
    ("square", 1.0): [1246, 1246, 1306, 34, 75],
    ("square", 1.5): [820, 820, 879, 34, 49],
    ("square", 2.0): [606, 606, 666, 34, 36],
}
# the sizes for one phone (19.5:9) on the 1.5 monitor
SIZES = {"auto": [414, 896, 1285, 34, 41], "small": [289, 627, 1409, 34, 29], "large": [473, 1025, 1226, 34, 47]}
# what scrcpy is asked for: (longest, fps, bit rate) at home and away, and the sound (bit/s, buffer ms)
QUALITY = {
    ("low", True): (1024, 30, 3_000_000), ("low", False): (960, 30, 1_500_000),
    ("medium", True): (1344, 60, 8_000_000), ("medium", False): (1344, 30, 3_000_000),
    ("high", True): (1920, 60, 16_000_000), ("high", False): (1344, 30, 3_000_000),
}
SOUND = {True: ("128000", "80"), False: ("64000", "160")}
MON = {"name": "DP-1", "width": 2560, "height": 1600, "reserved": [0, 26, 0, 0]}


# a bar on each side of the 1.5 monitor (40 px; reserved is left, top, right, bottom), and the monitor turned upright
SIDES = {
    "left": ({"reserved": [40, 0, 0, 0]}, [414, 896, 1285, 8, 41]),
    "right": ({"reserved": [0, 0, 40, 0]}, [414, 896, 1245, 8, 41]),
    "bottom": ({"reserved": [0, 0, 0, 40]}, [414, 896, 1285, 8, 41]),
    "a high bottom one": ({"reserved": [0, 0, 0, 240]}, [374, 811, 1325, 8, 37]),
    "top, turned upright": ({"reserved": [0, 40, 0, 0], "transform": 1}, [525, 1138, 533, 48, 53]),
}


def sides():
    """No program runs here: the numbers are the formula's, worked out by hand."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "service"))
    import placing
    for name, (change, want) in SIDES.items():
        got = placing.window_box({**MON, "scale": 1.5, **change}, 1080, 2340, 108, "auto", 1344)
        L.check(f"bar {name}: the window is {want[0]} x {want[1]} at {want[2]},{want[3]}", list(got[k] for k in (
            "w", "h", "x", "y", "rounding")) == want, f"got {got}")
    upright = {**MON, "scale": 1.5, "transform": 3, "x": 0, "y": 0, "id": 0}
    beside = {**MON, "scale": 1.5, "x": 1067, "y": 0, "id": 1}
    square = placing.window_box(upright, 2000, 1800, 0, "large", 1344)
    L.check("a phone wider than the free width becomes smaller as a whole", square["w"] == 1051 and square["x"] == 8
            and abs(square["w"] / square["h"] - 2000 / 1800) < 0.01, str(square))
    at = placing.monitor_of([upright, beside], {"at": [1200, 100], "monitor": 0})
    L.check("a window beside a turned monitor is on the other one", at is beside)
    low = placing.monitor_of([upright, beside], {"at": [500, 1500], "monitor": 1})
    L.check("a window low on a turned monitor is on it", low is upright)
    L.check("a turn of the monitor places the window anew", placing.setup_key(upright, {"width": 1, "height": 2}, "auto", 9)
            != placing.setup_key({**upright, "transform": 0}, {"width": 1, "height": 2}, "auto", 9))


def write_monitor(box, scale):
    (box.fake_dir / "monitors.json").write_text(json.dumps([{**MON, "scale": scale, "focused": True}]))
    (box.fake_dir / "clients.json").write_text(json.dumps(
        [{"class": "pocketside", "monitor": 0, "at": [100, 40], "size": [1, 1]}]))


def window_values(box, since=0):
    """[w, h, x, y, rounding] that the dispatches made since call `since` set, or None when one is missing."""
    vals = {}
    for c in box.calls("hyprctl")[since:]:
        text = c[-1] if c else ""
        m = re.search(r"hl\.dsp\.window\.resize\(\{ x = (\d+), y = (\d+), ", text)
        if m:
            vals["size"] = (int(m[1]), int(m[2]))
        m = re.search(r"hl\.dsp\.window\.move\(\{ x = (\d+), y = (\d+), ", text)
        if m:
            vals["at"] = (int(m[1]), int(m[2]))
        m = re.search(r'set_prop\(\{ prop = "rounding", value = "(\d+)", ', text)
        if m:
            vals["rounding"] = int(m[1])
    if len(vals) < 3:
        return None
    return [*vals["size"], *vals["at"], vals["rounding"]]


def shapes_and_scales():
    box = L.Box(env={"FAKE_SCREEN": "1"}, network="wifi")
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    phone = None
    try:
        for scale in SCALES:
            write_monitor(box, scale)
            for name, w, h, corner in SHAPES:
                if phone:
                    phone = W.reconnect(box, phone, width=w, height=h, corner=corner)
                else:
                    phone = W.start_phone(box, width=w, height=h, corner=corner)
                before = len(box.calls("hyprctl"))
                box.command(["screen", "open"])
                opened = W.wait_screen(box, "open")
                L.until(10, lambda: window_values(box, before) is not None, 0.05)
                got = window_values(box, before)
                want = AUTO[(name, scale)]
                L.check(f"{name} on scale {scale}: the window is {want[0]} x {want[1]} at {want[2]},{want[3]}, "
                        f"rounding {want[4]}", bool(opened) and got == want,
                        f"got {got}" if opened else f"the window did not open: {W.screen(box)['state']}")
                box.command(["screen", "close"])
                W.wait_screen(box, "closed")
    finally:
        if phone:
            phone.close()
        box.close()


def sizes():
    for size, want in SIZES.items():
        box = L.Box(env={"FAKE_SCREEN": "1"}, settings={"size": size}, network="wifi")
        W.hypr_folder(box)
        box.start()
        (box.pocketside_run / "locked").write_text("no")
        write_monitor(box, 1.5)
        phone = W.start_phone(box, corner=108)
        try:
            box.command(["screen", "open"])
            opened = W.wait_screen(box, "open")
            L.until(10, lambda: window_values(box) is not None, 0.05)
            got = window_values(box)
            L.check(f"size {size}: the window is {want[0]} x {want[1]} at {want[2]},{want[3]}, rounding {want[4]}",
                    bool(opened) and got == want, f"got {got}" if opened else f"the window did not open")
        finally:
            phone.close()
            box.close()


def qualities():
    for quality in ("low", "medium", "high"):
        box = L.Box(env={"FAKE_SCREEN": "1"}, settings={"quality": quality}, network="wifi")
        W.hypr_folder(box)
        box.start()
        (box.pocketside_run / "locked").write_text("no")
        phone = None
        try:
            for home in (True, False):
                if phone:
                    phone = W.reconnect(box, phone, corner=108, net="wifi" if home else "cell")
                else:
                    phone = W.start_phone(box, corner=108, net="wifi")
                box.command(["screen", "open"])
                W.wait_screen(box, "open")
                args = (W.window(box) or {}).get("args", [])
                longest, fps, rate = QUALITY[(quality, home)]
                want = ["--max-size=%d" % longest, "--video-bit-rate=%d" % rate, "--max-fps=%d" % fps]
                where = "at home" if home else "away"
                L.check(f"{quality} {where}: scrcpy is asked for {longest} px, {fps} pictures a second, "
                        f"{rate} bit/s", all(a in args for a in want), str([a for a in args if a.startswith("--m")
                                                                             or a.startswith("--v")]))
                bits, buffer_ms = SOUND[home]
                L.check(f"{quality} {where}: the sound is {bits} bit/s with a {buffer_ms} ms buffer",
                        f"--audio-bit-rate={bits}" in args and f"--audio-buffer={buffer_ms}" in args, str(args[-3:]))
                box.command(["screen", "close"])
                W.wait_screen(box, "closed")
        finally:
            if phone:
                phone.close()
            box.close()


sides()
shapes_and_scales()
sizes()
qualities()
L.finish()
