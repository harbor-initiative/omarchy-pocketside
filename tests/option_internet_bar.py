#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The internet tile, card, glyph and row on a hidden desktop: tile values Off/On · N GB/Slow/Switching.../Cancel,
the 0.7 s double-press guard, the tile disabled while an automatic switch runs (a hit sends nothing), pressing
sends internet phone/wifi/cancel, the card only while unlocked and none, the glyph stays while locked with only the
hotspot mark, the menu row sends phone/wifi and is gone while locked, and no network name or number appears."""
import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        top = quick.plugin(work)
        shutil.rmtree(top / "options" / "internet")
        shutil.copytree(HERE.parent / "options" / "internet", top / "options" / "internet")

        def internet(now="none", busy=None, auto=False, month=0, error=None):
            return {"now": now, "busy": busy, "auto": auto, "month_bytes": month, "error": error}

        def make_case(name, base, net, steps, knobs=None, ready=True, locked_state=False):
            fx = quick.load_state(base)
            fx["knobs"] = dict(fx["knobs"], **(knobs or {}))
            if base != "menu":
                fx["knobs"]["part"] = "panel"
            st = copy.deepcopy(fx["state"])
            rdy = [n for n in st["ready"] if n != "internet"]
            st["ready"] = rdy + (["internet"] if ready else [])
            st["internet"] = net
            if locked_state:
                st["locked"] = True
            fx["state"] = st
            return quick.prepare(work, desk, top, name, fx, steps=steps)

        cases = [
            make_case("tile-off", "connected-empty", internet(),
                      [("slots", "internet/Card internet/Glyph internet/Row internet/Tile"),
                       ("see", "This computer has no internet."), ("see", "Off"),
                       ("part", "internet/Glyph", "glyph", ""), ("press", "Hotspot")]),
            make_case("tile-on", "connected-empty", internet("phone", month=2_000_000_000),
                      [("see", "On \u00b7 2 GB"), ("part", "internet/Glyph", "glyph", "\U000F0003"),
                       ("gone", "This computer has no internet."), ("nowhere", "ExampleNet"),
                       ("press", "Hotspot")]),
            make_case("tile-slow", "connected-empty", internet("bluetooth"),
                      [("see", "Slow"), ("part", "internet/Glyph", "glyph", "\U000F0003"),
                       ("press", "Hotspot")]),
            make_case("busy-manual", "connected-empty", internet("none", busy="connecting", auto=False),
                      [("see", "Cancel"), ("press", "Hotspot")]),
            make_case("busy-auto", "connected-empty", internet("phone", busy="connecting", auto=True),
                      [("see", "Switching..."), ("none", "Cancel"),
                       ("part", "internet/Tile", "enabled", "false"), ("hit", "Hotspot")]),
            make_case("double-press", "connected-empty", internet(),
                      [("burst", ["Hotspot", "Hotspot"])]),
            make_case("locked-card", "connected-empty", internet(),
                      [("lock",), ("gone", "This computer has no internet."), ("see", "Off")],
                      knobs={"locked": True}, locked_state=True),
            make_case("locked-glyph", "connected-empty", internet("phone", month=2_000_000_000),
                      [("lock",), ("gone", "This computer has no internet."),
                       ("part", "internet/Glyph", "glyph", "\U000F0003"),
                       ("see", "On \u00b7 2 GB")],
                      knobs={"locked": True}, locked_state=True),
            make_case("row-off", "menu", internet(),
                      [("see", "Phone hotspot"), ("see", "Off"), ("press", "Phone hotspot")]),
            make_case("row-on", "menu", internet("phone"),
                      [("see", "Phone hotspot"), ("see", "On"), ("press", "Phone hotspot")]),
            make_case("row-locked", "menu", internet("phone"),
                      [("lock",), ("gone", "Phone hotspot"), ("gone", "On")],
                      knobs={"locked": True}, locked_state=True),
            make_case("away", "connected-empty", internet(),
                      [("gone", "Hotspot"), ("gone", "Phone hotspot")], ready=False),
        ]
        rc, log, got = quick.run_cases(work, desk, cases, locked_too=True)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("tile-off: pressing Hotspot sends internet phone",
              "pocketside [internet] [phone]" in lines("tile-off", 4), lines("tile-off", 4))
        check("tile-on: pressing Hotspot while on the phone sends internet wifi",
              "pocketside [internet] [wifi]" in lines("tile-on", 4), lines("tile-on", 4))
        check("tile-slow: pressing Hotspot sends internet wifi",
              "pocketside [internet] [wifi]" in lines("tile-slow", 2), lines("tile-slow", 2))
        check("busy-manual: pressing Cancel sends internet cancel",
              "pocketside [internet] [cancel]" in lines("busy-manual", 1), lines("busy-manual", 1))
        check("break: busy-auto: a hit on the disabled tile sends nothing (never cancels the automatic switch)",
              lines("busy-auto", 3) == [], lines("busy-auto", 3))
        check("break: a double press within 0.7 s acts once",
              lines("double-press", 0) == ["pocketside [internet] [phone]"], lines("double-press", 0))
        check("break: locked-glyph: the glyph stays while locked and the card is hidden",
              "FAIL locked-glyph" not in log and "AUDIT locked-glyph" not in log, log[-300:])
        check("row-off: pressing Phone hotspot sends internet phone",
              "pocketside [internet] [phone]" in lines("row-off", 2), lines("row-off", 2))
        check("row-on: pressing Phone hotspot while on it sends internet wifi",
              "pocketside [internet] [wifi]" in lines("row-on", 2), lines("row-on", 2))
        check("break: row-locked: the menu row is gone while locked",
              "FAIL row-locked" not in log and "AUDIT row-locked" not in log, log[-300:])
        check("away: no tile, card, glyph or row is loaded while not ready",
              "FAIL away" not in log, log[-300:])
        check("break: no network name or number in the bar log or texts",
              "ExampleNet" not in log, log[-300:])
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "internet's tile, card, glyph and row: values, busy, locked, presses and no names"))
