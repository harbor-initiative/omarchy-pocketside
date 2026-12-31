#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Setup was interrupted (its record is not marked done): update refuses with one sentence that says setup did not finish,
and changes nothing, on either device."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
import placed  # noqa: E402

placed.Record().set_done(False)
phone_before = W.phone_files_now(box)
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("refused with 1", code == 1, code)
check("one sentence: setup did not finish, and what to run",
      lines == ["Pocketside's setup did not finish. Run pocketside setup, then update."], lines)
check("nothing is placed for 0.1.1", not (W.data() / "versions" / "0.1.1").exists())
check("the old version still runs whole: 0.1.0 with its helper connected", W.running("0.1.0"))
check("the phone's files are as they were", W.phone_files_now(box) == phone_before)
W.finish(box)
end()
