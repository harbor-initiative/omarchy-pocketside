#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""When the uninstall takes back the window rules file, the running Hyprland is asked to reload, once, so that its rules
and shortcuts go too. A stand-in hyprctl and a fake Hyprland instance stand for the real ones."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
import common  # noqa: E402
import placed  # noqa: E402

copy = W.make_copy(box.root / "copy-hypr", desktop=True)
rules = Path(os.environ["XDG_STATE_HOME"]) / "omarchy/toggles/hypr/pocketside.lua"
rules.parent.mkdir(parents=True, exist_ok=True)
rules.unlink(missing_ok=True)
rec = placed.Record()
rec.place_file(rules, b"-- rules of Pocketside\n")
(box.run / "hypr" / "sig-one").mkdir(parents=True)
(box.run / "hypr" / "sig-one" / ".socket.sock").write_text("")

code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
calls = [x for x in (box.stand / "hyprctl.log").read_text().splitlines()] if (box.stand / "hyprctl.log").exists() else []
check("the uninstall ends with 0", code == 0, f"{code} {err[-200:]}")
check("the window rules file is taken away", not rules.exists() and not os.path.lexists(rules))
reloads = [x for x in calls if x == '["-i", "sig-one", "reload"]']
check("Hyprland is asked to reload once, on its instance", reloads == ['["-i", "sig-one", "reload"]'], calls)
check("no sentence about a reload that failed", "did not reload" not in out, out[-200:])
check("nothing printed names the phone's serial or this computer's key", W.S.SERIAL not in out + err)
W.finish(box)
end()
