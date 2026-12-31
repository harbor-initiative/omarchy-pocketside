#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone shows its lock screen when the update would replace its helper and app: the update does not start, says
so, and nothing is changed on either device."""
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
box.stand_phone(locked=True)
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("the one sentence says the phone is locked, nothing was changed, and what to do",
      lines == ["Your phone is locked, so its helper and app cannot be replaced. Nothing was changed. Unlock your phone, "
                "then run update again."], lines)
check("the old version still runs whole: 0.1.0 with its helper connected", W.running("0.1.0"))
check("nothing is placed for 0.1.1", not (W.data() / "versions" / "0.1.1").exists())
check("the phone's files are as they were", W.phone_files_now(box) == before)
W.finish(box)
end()
