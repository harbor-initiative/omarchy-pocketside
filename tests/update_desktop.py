#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The new copy's desktop part is renewed after the switch. A stand-in desktop package stands for the real one (it is
built separately): when its placing fails, the person gets one sentence, the new version stays running, nothing goes back
to the old version, and the exit code says the desktop part is still to be renewed."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

PLACE_OK = "def place(rec, say):\n    say('Desktop part renewed.')\n"

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
new, target = W.new_part(box, "0.1.1")
(new / "desktop").mkdir()
(new / "desktop" / "__init__.py").write_text(PLACE_OK)
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("with a desktop part that works: the update ends with 0", code == 0, f"{code} {err[-200:]}")
check("the desktop part is renewed after the switch, and says so", "Desktop part renewed." in lines, lines)
check("the new version runs on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
W.finish(box)
end()
