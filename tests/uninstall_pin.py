#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dock's pin is an item of the record, taken back with `omarchy dock unpin`. When Omarchy refuses, one plain sentence
says the dock still shows Pocketside and gives the command, and the item stays listed; the next run takes it back."""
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

copy = W.make_copy(box.root / "copy-pin")
rec = placed.Record()
rec.add("pin", "pocketside")
(box.run / "stand-dock-fail").write_text("dock\n")

code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
lines = W.sentences(out)
check("a refused unpin ends with 1", code == 1, f"{code} {err[-200:]}")
check("one plain sentence says the dock still shows Pocketside, with the command",
      lines.count("The dock still shows Pocketside. Run: omarchy dock unpin pocketside") == 1 and
      not any(x.startswith("Still here: pocketside") for x in lines), lines)
check("the pin stays on the record", [it["kind"] for it in placed.Record().items()] == ["pin"])

(box.run / "stand-dock-fail").unlink()
code2, out2, err2 = W.run_cmd("uninstall", copy, "-", {"yes": True})
check("the next run takes the pin back and ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
check("the pin is gone from the record", placed.Record().items() == [])
log = [x for x in (box.stand / "omarchy.log").read_text().splitlines()] if (box.stand / "omarchy.log").exists() else []
check("Omarchy was asked to unpin, twice", log.count('["dock", "unpin", "pocketside"]') == 2, log)
W.finish(box)
end()
