#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update that goes through: the new copy takes over on this computer, the phone's helper and app are replaced, and
the new helper dials the new service. Afterwards the new version runs whole on both devices, the old copy and its
phone parts are taken away, and the person sees the sentences that say so."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402
import _w8 as W  # noqa: E402

box = W.world()
W.heavy()
FAILED = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


W.old_world(box, "0.1.0")
check("the old version 0.1.0 runs, its helper connected", W.running("0.1.0"))
old_app = box.phone_state().get("installed")

new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 0", code == 0, f"{code} {err[-200:]}")
check("the sentence before says what changes, and that the bar restarts",
      any(x == "Updating Pocketside from 0.1.0 to 0.1.1: this computer's copy, your phone's helper and app are replaced, "
              "and the bar restarts at the end." for x in lines), lines[:1])
check("the sentence at the end says the new version runs on both devices",
      "Pocketside 0.1.1 is running on this computer and on your phone." in lines)
check("the bar restarts now", "The bar restarts now, so it shows the new version." in lines)
check("nothing printed names the phone's serial or this computer's key", S.SERIAL not in out + err and W.TEST_PUB not in out + err)
check("the new version 0.1.1 runs whole: service and its helper connected", W.wait_for(lambda: W.running("0.1.1")),
      W.service_state().get("version"))
check("the current link names the new copy", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.1").resolve())
check("the old copy is taken away", not (W.data() / "versions" / "0.1.0").exists())
check("the phone's helper is the new one", (box.stand / "files" / "bridge.dex").read_bytes() == W.NEW_HELPER)
check("the phone's app is installed, and the same one", box.phone_state().get("installed") == old_app,
      box.phone_state().get("installed"))
check("the app on the phone is the new one", (box.stand / "apps" / W.PKG / "base.apk").read_bytes()
      == (target / "app.apk").read_bytes())
check("no .old copy is left on the phone", not any(p.name.endswith(".old") for p in (box.stand / "files").iterdir()))
check("the phone keeps its link files", all((box.stand / "files" / n).exists()
                                             for n in ("bridge.key", "bridge.crt", "computer.crt")))
rec = W.state() / "placed.json"
check("the record is done and lists no item of the old copy",
      '"done": true' in rec.read_text() and "versions/0.1.0" not in rec.read_text())
check("the command still runs the current copy", (W.command_path()).resolve() == (W.data() / "versions" / "0.1.1" / "service" / "pocketside").resolve())

W.stop_helper(box)
W.finish(box)
print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
