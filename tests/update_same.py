#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update run again on a version that is already whole on both devices says so, with one sentence, and does not
restart the service or the phone's helper."""
import os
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
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("the first update ends with 0 and 0.1.1 runs", code == 0 and W.wait_for(lambda: W.running("0.1.1")), code)
pid_file = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-service.pid"
before = pid_file.read_text()
code2, out2, err2 = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out2)
check("the same update again ends with 0 and says it is already there, in one sentence",
      code2 == 0 and lines == ["Pocketside 0.1.1 is already on this computer and on your phone. Nothing to update."], lines)
check("the service is not restarted", pid_file.read_text() == before, (before, pid_file.read_text()))
check("the running version is still 0.1.1 on both devices", W.running("0.1.1"), W.service_state().get("version"))
W.finish(box)
end()
