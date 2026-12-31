#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The new service does not start and the old one does not start again either: the update does not say the old version
is running again. The look after the undo says what is not running, and the sentence says the old version could not be
put back. Once the start works, the same update run again finishes the job."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
new, target = W.new_part(box, "0.1.1")
(box.run / "stand-fail").write_text("start\n")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
failed = [x for x in lines if x.startswith("The update to 0.1.1 failed: ")]
check("the update ends with 1", code == 1, code)
check("one failure sentence, and it says the old version could not all be put back",
      len(failed) == 1 and "Not all of the old version 0.1.0 could be put back: see the sentences above, then run update "
                           "again." in failed[0] and "Pocketside's service did not start with the new version" in failed[0],
      failed)
check("it never says the old version is running again", not any("is running again" in x for x in lines), lines)
check("a look names what is not running, on the computer",
      any(x.startswith("The old version 0.1.0 is not running on the computer: ") for x in lines), lines)
check("the old service is not running (the look is true)", not W.running("0.1.0"), W.service_state())

(box.run / "stand-fail").unlink()
code2, out2, err2 = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("the update run again, with the start working, ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
check("the new version runs whole on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
W.finish(box)
end()
