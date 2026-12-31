#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update waits while the phone's picture is on this computer's screen. If that does not end in time, nothing is changed
and the person is told to run update again. If it ends, the update goes on."""
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
W.systemctl(box, "stop", W.UNIT)                              # the state file is the test's, not the service's
state = box.run / "pocketside" / "state.json"
state.parent.mkdir(parents=True, exist_ok=True)
busy = {"time": time.time(), "screen": {"state": "open"}, "version": "0.1.0"}
state.write_text(json.dumps(busy))
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"lifecycle": {"BUSY_LIMIT": 2}, "helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the phone's picture is open: the update says it waits for it, then ends with 1", code == 1 and
      "Waiting until the phone's picture on this computer's screen is closed. Nothing is changed meanwhile." in lines
      and "Updating Pocketside from 0.1.0 to 0.1.1" not in out, lines[:3])
check("the sentence says nothing was changed, and to run update again",
      "Still waiting: the phone's picture is on this computer's screen. Nothing was changed. Run update again when it is "
      "done." in lines, lines[-1:])
check("nothing is placed for 0.1.1", not (W.data() / "versions" / "0.1.1").exists())
check("the current link still names 0.1.0", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.0").resolve())


def clear_later():
    time.sleep(1.5)                                           # the file ends while the update waits
    state.write_text(json.dumps({"time": time.time(), "screen": {"state": "closed"}, "version": "0.1.0"}))


threading.Thread(target=clear_later, daemon=True).start()
code2, out2, err2 = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("the update goes on once the picture is closed, and ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
check("the new version runs on this computer and on the phone", W.wait_for(lambda: W.running("0.1.1")),
      W.service_state().get("version"))
W.finish(box)
end()
