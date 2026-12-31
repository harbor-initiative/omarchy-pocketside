#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The disk of this computer is full while the new copy is written beside the old one. Nothing is switched, the old
version runs as before, and one sentence says there is no room and that nothing was switched."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
before = W.phone_files_now(box)
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"enospc_at": 4, "helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("the update says what it is about to do, then one sentence: no room, and nothing was switched",
      lines[1:] == ["This computer has no room left for Pocketside. Free some space, then run this again. Nothing was switched: "
                    "the old version 0.1.0 runs as before."] and len(lines) == 2, lines)
check("the old version still runs whole: 0.1.0 with its helper connected", W.running("0.1.0"))
check("the current link still names the old copy", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.0").resolve())
check("the phone's files are as they were", W.phone_files_now(box) == before)
W.finish(box)
end()
