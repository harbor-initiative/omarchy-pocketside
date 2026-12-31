#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window rules file is taken away, and the running Hyprland's reload fails: one sentence says the rules stay on until
the next login and names the command; nothing left on the computer, so the exit code is 0."""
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

copy = W.make_copy(box.root / "copy-hypr-fails", desktop=True)
rules = Path(os.environ["XDG_STATE_HOME"]) / "omarchy/toggles/hypr/pocketside.lua"
rules.parent.mkdir(parents=True, exist_ok=True)
rules.unlink(missing_ok=True)
placed.Record().place_file(rules, b"-- rules of Pocketside\n")
(box.run / "hypr" / "sig-two").mkdir(parents=True)
(box.run / "hypr" / "sig-two" / ".socket.sock").write_text("")
(box.run / "stand-hypr-fail").write_text("reload\n")

code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
lines = W.sentences(out)
check("the uninstall ends with 0: nothing is left on the computer", code == 0, f"{code} {err[-200:]}")
check("the window rules file is taken away", not os.path.lexists(rules))
check("one sentence: Hyprland did not reload, the rules stay on until the next login, and the command",
      [x for x in lines if "Hyprland" in x] == [
          "Hyprland did not reload after its window rules were taken away, so the rules stay on until you log in again. "
          "Run: hyprctl reload"], lines)
W.finish(box)
end()
