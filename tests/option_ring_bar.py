# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The ring tile and row in the bar on a hidden desktop: shown only while ready; Ring/Find phone sends ring on and
Stop ringing sends ring off; while the computer is locked the tile still shows its public words (the bar sends no
command) and the menu row is gone; when the phone is away neither place is shown."""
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
        shutil.rmtree(top / "options" / "ring")
        shutil.copytree(HERE.parent / "options" / "ring", top / "options" / "ring")

        def make_case(name, base, ringing, steps, knobs=None, ready=None, locked_state=False):
            fx = quick.load_state(base)
            fx["knobs"] = dict(fx["knobs"], **(knobs or {}))
            if base != "menu":
                fx["knobs"]["part"] = "panel"
            st = copy.deepcopy(fx["state"])
            if ready is not None:
                st["ready"] = list(ready)
            else:
                st["ready"] = [n for n in st["ready"] if n != "ring"] + ["ring"]
            st["ring"] = {"ringing": ringing}
            if locked_state:
                st["locked"] = True
            fx["state"] = st
            return quick.prepare(work, desk, top, name, fx, steps=steps)

        cases = [
            make_case("tile-off", "one-option", False,
                      [("slots", "ring/Row ring/Tile"), ("see", "Ring"), ("see", "Find phone"),
                       ("gone", "Stop ringing"), ("press", "Ring")]),
            make_case("tile-on", "one-option", True,
                      [("see", "Ring"), ("see", "Stop"), ("press", "Stop ringing")]),
            make_case("row-off", "menu", False,
                      [("see", "Ring phone"), ("press", "Ring phone")]),
            make_case("row-on", "menu", True,
                      [("see", "Stop ringing"), ("press", "Stop ringing")]),
            make_case("tile-locked", "one-option", False,
                      [("lock",), ("see", "Ring"), ("see", "Find phone"), ("press", "Ring")],
                      knobs={"locked": True}, locked_state=True),
            make_case("row-locked", "menu", False,
                      [("lock",), ("gone", "Ring phone"), ("gone", "Stop ringing")],
                      knobs={"locked": True}, locked_state=True),
            make_case("away", "one-option", False,
                      [("gone", "Ring"), ("gone", "Find phone"), ("gone", "Ring phone")],
                      ready=[n for n in ["screen", "sound", "alerts", "pause", "send", "page"]], knobs={}),
        ]
        rc, log, got = quick.run_cases(work, desk, cases, locked_too=True)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("tile-off: pressing Ring sends ring on",
              "pocketside [ring] [on]" in lines("tile-off", 4), lines("tile-off", 4))
        check("tile-on: pressing Stop ringing sends ring off",
              "pocketside [ring] [off]" in lines("tile-on", 2), lines("tile-on", 2))
        check("row-off: pressing Ring phone sends ring on",
              "pocketside [ring] [on]" in lines("row-off", 1), lines("row-off", 1))
        check("row-on: pressing Stop ringing sends ring off",
              "pocketside [ring] [off]" in lines("row-on", 1), lines("row-on", 1))
        check("tile-locked: the locked bar sends no command from the tile",
              lines("tile-locked", 3) == [], lines("tile-locked", 3))
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "ring's tile and row send ring on/off, hide when away, and show no private words"))
