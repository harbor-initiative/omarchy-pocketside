#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone is out of reach and the new version speaks another protocol: this computer does not go ahead alone. One
sentence says why and what to do, and nothing is placed, switched or changed on either device."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
W.stop_helper(box)
box.stand_phone(reachable=[])
before = W.phone_files_now(box)
new, target = W.new_part(box, "0.1.1", proto=2)
code, out, err = W.run_cmd("update", new, target, {})
lines = W.sentences(out)
check("refused with 1", code == 1, code)
check("the one sentence says why, and that nothing was changed",
      lines == ["Your phone is not in reach, and this update changes how this computer and the phone talk to each other. "
                "Nothing was changed. Connect your phone to the same Wi-Fi as this computer, then run update again."], lines)
check("nothing is placed for 0.1.1", not (W.data() / "versions" / "0.1.1").exists())
check("the current link still names 0.1.0", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.0").resolve())
check("the record lists nothing of 0.1.1", "0.1.1" not in (W.state() / "placed.json").read_text())
check("the phone's files are as they were", W.phone_files_now(box) == before)
W.finish(box)
end()
