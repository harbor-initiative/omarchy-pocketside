#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The app on the phone follows setup's rule (setup.app_plan) and the alerts switch. Three cases, one box each, chosen by
the argument: "off" (the switch is off: the app is not put on the phone, and the update goes on), "newer" (the app on the
phone is newer than this version: it is kept), "absent" (no app on the phone: the update does not put one there)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

case = sys.argv[1] if len(sys.argv) > 1 else "off"
box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
app = box.stand / "apps" / W.PKG / "base.apk"
settings_file = W.config() / "settings.json"
if case == "off":
    d = json.loads(settings_file.read_text())
    d["alerts"] = False
    settings_file.write_text(json.dumps(d) + "\n")
elif case == "newer":
    app.write_bytes(W.signed_app(box, "0.1.2").read_bytes())
elif case == "absent":
    p = box.stand / "phone.json"
    d = json.loads(p.read_text())
    d["installed"] = None
    p.write_text(json.dumps(d))
    app.unlink(missing_ok=True)
before = app.read_bytes() if app.exists() else None
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
after = app.read_bytes() if app.exists() else None
check("the update ends with 0", code == 0, f"{code} {err[-200:]}")
check("0.1.1 runs on this computer and its helper is the new one",
      W.wait_for(lambda: W.running("0.1.1")) and (box.stand / "files" / "bridge.dex").read_bytes() == W.NEW_HELPER,
      W.service_state().get("version"))
check("the app on the phone is as it was (not replaced, not put on)", after == before,
      "none" if after is None else len(after))
check("the update says the phone is done, as usual", any(x.startswith("Pocketside 0.1.1 is running on this computer and on "
                                                                       "your phone.") for x in lines), lines[-3:])
W.finish(box)
end()
