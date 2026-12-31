#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The new version's phone part cannot be got (its release file is not there, as in the repository): the update says
so with the reason, that nothing was changed, and that the old version goes on. The real phone part is used here."""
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
new, _ = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, None, {})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("after the announcement, one sentence: the phone part could not be got; nothing was changed; the old version goes on",
      len(lines) == 2 and lines[1].startswith("The update to 0.1.1 could not get its phone part: ")
      and lines[1].endswith(". Nothing was changed, and the old version 0.1.0 goes on."), lines)
check("the old version still runs whole: 0.1.0 with its helper connected", W.running("0.1.0"))
check("nothing is placed for 0.1.1", not (W.data() / "versions" / "0.1.1").exists())
check("the phone's files are as they were", W.phone_files_now(box) == before)
W.finish(box)
end()
