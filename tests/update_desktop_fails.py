#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The new copy's desktop part fails after the switch: one sentence says the new version runs and its desktop part could
not be renewed, with the reason; nothing goes back to the old version, and the exit code is 1."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

PLACE_FAIL = ("from placed import Refused\n"
              "def place(rec, say):\n    raise Refused('the rules file is read-only.')\n")

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
new, target = W.new_part(box, "0.1.1")
(new / "desktop").mkdir()
(new / "desktop" / "__init__.py").write_text(PLACE_FAIL)
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("with a desktop part that fails: the update ends with 1", code == 1, code)
check("one sentence says the new version runs but its desktop part could not be renewed, and why",
      [x for x in lines if "desktop part" in x] == ["Pocketside 0.1.1 runs, but its desktop part (window rules, icon and entry) "
                                                   "could not be renewed: the rules file is read-only. Run update again when the "
                                                   "cause is fixed."], lines)
check("no rollback: the new version runs whole on both devices", W.wait_for(lambda: W.running("0.1.1")),
      W.service_state().get("version"))
check("the old copy is not back", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.1").resolve())
W.finish(box)
end()
