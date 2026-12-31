# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A fault in one window does not end the window part. A fault while placing is one log line for the window, and the
next look goes on (the window is placed again once the fault is gone). A fault while a window starts fails that
window with a sentence, and the next click opens it again."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}


def monitors(scale):
    common = {"width": 2560, "height": 1600, "reserved": [0, 26, 0, 0]}
    return [{"id": 0, "name": "DP-1", "x": 0, "y": 0, "scale": 1.0, "focused": True, **common},
            {"id": 1, "name": "DP-2", "x": 2560, "y": 0, "scale": scale, "focused": False, **common}]


def write(box, scale):
    """The monitors with DP-2 at this scale, and the window on DP-2 (its monitor field agrees)."""
    (box.fake_dir / "monitors.json").write_text(json.dumps(monitors(scale)))
    (box.fake_dir / "clients.json").write_text(json.dumps(
        [{"class": "pocketside", "monitor": 1, "at": [2660, 40], "size": [1, 1]}]))


def moves(box):
    return [c for c in (x[-1] for x in box.calls("hyprctl") if x) if "hl.dsp.window.move" in c]


def test_placing_fault():
    box = W.new_box()
    write(box, 1.0)
    phone = W.start_phone(box, **PHONE)
    try:
        box.command(["probe", "place", "on"])
        box.command(["screen", "open"])
        W.wait_screen(box, "open", 15)
        time.sleep(0.5)
        write(box, 1.25)
        time.sleep(6)
        write(box, 1.5)
        time.sleep(6)
        write(box, 1.75)
        time.sleep(6)
        lines = box.log().count("screen failed in place (RuntimeError)")
        L.check("a placing fault over three looks: one log line, and the window stays open",
                lines == 1 and W.screen(box)["state"] == "open", (lines, W.screen(box)["state"]))
        before = len(moves(box))
        box.command(["probe", "place", "off"])
        write(box, 2.0)
        L.until(8, lambda: len(moves(box)) > before, 0.05)
        L.check("the fault is gone: the next look places the window again", len(moves(box)) > before,
                len(moves(box)) - before)
    finally:
        phone.close()
        box.close()


def test_window_fault_then_click():
    box = W.new_box()
    phone = W.start_phone(box, **PHONE)
    try:
        box.command(["probe", "fault"])
        box.command(["screen", "open"])
        failed = L.until(10, lambda: W.screen(box).get("error"), 0.1)
        L.check("a fault while the window starts: the state says it failed, with a sentence",
                bool(failed) and failed["code"] == "screen_failed" and W.screen(box)["state"] == "closed",
                (failed, W.screen(box)["state"]))
        L.check("a fault while the window starts: it is one log line, naming the window",
                box.log().count("screen failed in window (RuntimeError)") == 1, box.log()[-160:])
        box.command(["screen", "open"])
        opened = W.wait_screen(box, "open", 15)
        L.check("the next click opens the window again", bool(opened) and W.scrcpy_runs(box) == 1,
                (opened, W.scrcpy_runs(box)))
    finally:
        phone.close()
        box.close()


test_placing_fault()
test_window_fault_then_click()
L.finish()
