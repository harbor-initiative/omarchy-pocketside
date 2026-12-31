#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone goes out of reach at the moment its old helper is copied aside. The update stops before anything is
replaced and says so; the old version is still there and runs; when the phone is back, the next update goes on."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _stand import ADDRESS  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
W.shim(box, "cp", 'if [ -f "$STAND/cp-gone" ]; then rm -f "$STAND/cp-gone"; /usr/bin/cp "$@"; '
                  'python3 -I -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d[\'reachable\']=[]; '
                  'd[\'connected\']=[]; json.dump(d, open(p, \'w\'))" "$STAND/phone.json"; exit 0; fi\n'
                  'exec /usr/bin/cp "$@"\n')
(box.stand / "cp-gone").write_text("gone\n")
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("the sentence says the phone was lost, and that the update failed",
      any(x.startswith("The update to 0.1.1 failed: Lost the connection to your phone.") for x in lines), lines[-1:])
check("the old version runs on this computer", W.running("0.1.0") or W.wait_for(lambda: W.service_state().get("version") == "0.1.0"),
      W.service_state().get("version"))
check("the phone's helper is still the old one (nothing replaced)", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
box.stand_phone(reachable=[ADDRESS])                          # the phone is back in reach
code2, out2, err2 = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("the next update goes on and ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
check("the new version runs on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
check("no copy of the old helper is left on the phone", not any(p.name.endswith((".old", ".old.new", ".new"))
                                                               for p in (box.stand / "files").iterdir()))
W.finish(box)
end()
