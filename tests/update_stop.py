#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stop in the middle of an update (Ctrl + C, SIGTERM, a closed terminal as SIGHUP, each sent while the update waits
for the new helper to connect): the old version is put back on both devices, looked at, and the update ends. Each
stop is sent to the update's own process, and the old version runs again before the next one."""
import signal
import subprocess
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
for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    name = sig.name
    import json
    patch = {"lifecycle": {"LINK_LIMIT": 5}, "helper": {"port": W.port(), "proto": 1, "bad_for": "0.1.1"}}
    child = subprocess.Popen([sys.executable, "-I", str(HERE / "_w8_run.py"), "update", str(new), str(target),
                              json.dumps(patch)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             stdin=subprocess.DEVNULL)
    seen = []
    for line in child.stdout:
        seen.append(line)
        if line.startswith("STEP ") and " link " in line:       # the new helper is waited for now
            child.send_signal(sig)
            break
    out_rest, err = child.communicate(timeout=120)
    out = "".join(seen) + out_rest
    lines = W.sentences(out)
    check(f"{name}: the update ends with 1", child.returncode == 1, child.returncode)
    check(f"{name}: one sentence says the update was stopped, the old version runs again on both devices",
          any(x == f"The update to 0.1.1 failed: the update was stopped by {name}. The old version 0.1.0 is running again on "
                   "this computer and on your phone. Run update again when the cause is fixed." for x in lines), lines[-1:])
    check(f"{name}: the old version runs whole: 0.1.0 with its helper connected", W.wait_for(lambda: W.running("0.1.0")),
          W.service_state().get("version"))
    check(f"{name}: the current link names the old copy", (W.data() / "current").resolve()
          == (W.data() / "versions" / "0.1.0").resolve())
    check(f"{name}: the phone's helper is the old one", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
    check(f"{name}: no copy is left half made on the phone",
          not any(p.name.endswith((".old", ".old.new", ".new")) for p in (box.stand / "files").iterdir()))
W.finish(box)
end()
