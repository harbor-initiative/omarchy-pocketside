#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone is out of reach and the protocol number is the same: this computer goes ahead to the new version, says that
the phone still runs the old one and what to do, and the phone's files and app are not touched."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
W.stop_helper(box)                                           # the phone is away: its helper is not dialling
box.stand_phone(reachable=[])
before = W.phone_files_now(box)
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {})
lines = W.sentences(out)
check("the update ends with 0: this computer went ahead", code == 0, code)
check("the sentence at the end says the phone still runs 0.1.0 and what to do",
      lines[-1:] == ["Pocketside 0.1.1 is running on this computer. Your phone still runs 0.1.0, which works with it: connect "
                     "it to the same Wi-Fi as this computer, then run update again."], lines[-1:])
check("this computer runs 0.1.1 (service up, no phone needed)", W.wait_for(lambda: W.service_state().get("version") == "0.1.1"))
check("the current link names 0.1.1", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.1").resolve())
check("the phone's files are as they were", W.phone_files_now(box) == before)
check("the phone's app is the one that was there", box.phone_state().get("installed") == W.PKG)
W.finish(box)
end()
