#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Another scrcpy than the tested 5.0.1 on this computer: the update goes through as usual, and the new service says so in
its log (scrcpy_other). The update's sentences do not talk about scrcpy."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
os.symlink(HERE / "_fake" / "scrcpy", box.bin / "scrcpy")
os.environ["FAKE_SCRCPY"] = "scrcpy 5.0.2 <https://example.org/scrcpy>"
W.old_world(box, "0.1.0")
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 0 with another scrcpy", code == 0, f"{code} {err[-200:]}")
check("0.1.1 runs whole on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
log = W.state() / "events.log"
text = log.read_text() if log.exists() else ""
check("the new service logs its scrcpy form (not the tested version)",
      "scrcpy is not the tested version (5.0.1), the window may not work" in text, text[-200:])
check("the update's sentences do not talk about scrcpy", not any("scrcpy" in x for x in lines), lines)
W.finish(box)
end()
