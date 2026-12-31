#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone has no room when the old helper is copied aside. Nothing on the phone is replaced, the old helper keeps
running, the service is not stopped, and the sentence says the old version runs."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
pid_before = (box.stand / "files" / "pid").read_text()
W.shim(box, "cp", 'if [ -f "$STAND/cp-full" ]; then echo "cp: No space left on device" >&2; exit 1; fi\n'
                  'exec /usr/bin/cp "$@"\n')
(box.stand / "cp-full").write_text("full\n")
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("one sentence: the phone could not keep its old helper, nothing was replaced, the old version runs on both devices",
      any(x.startswith("The update to 0.1.1 failed: your phone could not keep a copy of its old bridge.dex before "
                       "replacing it, so nothing on it was replaced; check that the phone has room.")
          and "The old version 0.1.0 is running again on this computer and on your phone." in x for x in lines),
      lines[-1][:200] if lines else "no output")
check("the phone's helper is the old one", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
check("no copy of the old helper is left half made on the phone",
      not any(p.name.endswith((".old", ".old.new", ".new")) for p in (box.stand / "files").iterdir()))
check("the old helper was never stopped: the same process runs", (box.stand / "files" / "pid").read_text() == pid_before)
check("this computer's service was never stopped: 0.1.0 runs with its helper connected", W.running("0.1.0"))
W.finish(box)
end()
