#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""With no Hyprland running, the uninstall takes the window rules file away and asks no one to reload: nothing to do, and
no fault."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
import placed  # noqa: E402

copy = W.make_copy(box.root / "copy-hypr-none", desktop=True)
rules = Path(os.environ["XDG_STATE_HOME"]) / "omarchy/toggles/hypr/pocketside.lua"
rules.parent.mkdir(parents=True, exist_ok=True)
rules.unlink(missing_ok=True)
placed.Record().place_file(rules, b"-- rules of Pocketside\n")

code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
check("the uninstall ends with 0", code == 0, f"{code} {err[-200:]}")
check("the window rules file is taken away", not os.path.lexists(rules))
check("no reload is asked: no Hyprland runs here", not (box.stand / "hyprctl.log").exists())
check("no sentence about Hyprland", "Hyprland" not in out, out[-200:])
W.finish(box)
end()
