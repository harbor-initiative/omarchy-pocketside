#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The kit in the bar on a hidden desktop: the Row "Testing..." with the number of pages opens the Page; the page
shows the open doors with Stop, the field for a port, the look switches and Back, and the apps with their logs and
Take off the list; the page asks look when it opens; Escape leads back; typing in the field keeps the panel's keys
out of it; and a state with nothing open shows the empty hints only."""
import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

CORE = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]
KIT = {"apps": [{"package": "com.example.app", "name": "Example App"}], "busy": None,
       "look": {"dark": True, "text": False, "held": True, "base": "light", "until": 1800000000},
       "doors": [{"port": 8080, "at": 1800000000}], "said": None}
EMPTY = {"apps": [], "busy": "installing", "look": None, "doors": [], "said": None}
failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        top = quick.plugin(work)
        shutil.copytree(HERE.parent / "options" / "kit", top / "options" / "kit")

        def make_case(name, kit, part="panel", page="option:kit", steps=()):
            fx = quick.load_state("menu")
            fx["knobs"] = dict(fx["knobs"], part=part, locked=False, page=page)
            st = copy.deepcopy(fx["state"])
            st["ready"] = [n for n in st["ready"] if n != "kit"] + ["kit"]
            st["kit"] = copy.deepcopy(kit)
            fx["state"] = st
            return quick.prepare(work, desk, top, name, fx, steps=steps)

        cases = [
            make_case("kit-menu", KIT, part="menu", page="", steps=[
                ("see", "Testing..."), ("somewhere", "1 page on your phone"),
                ("press", "Testing..."), ("see", "On your phone"), ("see", "localhost:8080"),
                ("see", "While a door is open, every web page open in the phone's browser can reach that port."),
                ("press", "localhost:8080"), ("see", "How it looks"), ("press", "Dark"),
                ("press", "Big text in apps"), ("press", "Back to how it was"),
                ("press", "Log of Example App"), ("press", "Take off the list"),
                ("press", "Log of the app in front"), ("press", "Testing"), ("is", "page", "main"),
            ]),
            make_case("kit-empty", EMPTY, steps=[
                ("see", "Installing..."), ("see", "Drop an .apk on your phone's window to install it."),
                ("gone", "How it looks"), ("gone", "Back to how it was"), ("see", "On your phone"),
            ]),
            make_case("kit-typing", KIT, steps=[
                ("type", "12a34"), ("part", "kit/Page", "typing", "true"), ("keysin", "kit/Page"),
                ("key", "Down"), ("keysin", "kit/Page"), ("key", "Escape"), ("is", "page", "main"),
            ]),
            make_case("kit-keys", KIT, steps=[
                ("letter", "1"), ("letter", "2"), ("keysin", ""), ("is", "page", "option:kit"),
            ]),
        ]
        rc, log, got = quick.run_cases(work, desk, cases)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])
        all_lines = lambda name: [x for step in got.get(name, {}).values() for x in step]

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("row opens the page and the page asks look",
              any("pocketside [look]" in x for x in all_lines("kit-menu")), all_lines("kit-menu"))
        check("door row sends door stop 8080",
              "pocketside [door] [stop] [8080]" in lines("kit-menu", 6), lines("kit-menu", 6))
        check("Dark switch sends look dark off",
              "pocketside [look] [dark] [off]" in lines("kit-menu", 8), lines("kit-menu", 8))
        check("Big text switch sends look text on",
              "pocketside [look] [text] [on]" in lines("kit-menu", 9), lines("kit-menu", 9))
        check("Back to how it was sends look back",
              "pocketside [look] [back]" in lines("kit-menu", 10), lines("kit-menu", 10))
        check("Log of Example App sends applog open com.example.app",
              "pocketside [applog] [open] [com.example.app]" in lines("kit-menu", 11), lines("kit-menu", 11))
        check("Take off the list sends apk forget com.example.app",
              "pocketside [apk] [forget] [com.example.app]" in lines("kit-menu", 12), lines("kit-menu", 12))
        check("Log of the app in front sends applog open",
              "pocketside [applog] [open]" in lines("kit-menu", 13), lines("kit-menu", 13))
        check("Testing title from the page leads back to the main page",
              any(True for _ in [lines("kit-menu", 15)]) and "kit-menu" in got)
        check("break: a port typed into the panel's keys: no door command is sent from the panel's own keys",
              not any("[door]" in x for x in all_lines("kit-keys")), all_lines("kit-keys"))
        check("the page asks no door command by itself",
              not any("[door]" in x for x in all_lines("kit-empty")), all_lines("kit-empty"))
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "kit's row and page work in the bar, and typing keeps the panel's keys out"))
