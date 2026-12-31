#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update whose new helper does not connect to the new service within the link limit. The old version must run
whole again on this computer and on the phone: its service, its helper connected to that service, its files as they
were, and its app. One sentence says what happened and what to do; it says the old version runs only after it was seen."""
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
check("the old version 0.1.0 runs, its helper connected", W.running("0.1.0"), W.service_state().get("version"))

new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"lifecycle": {"LINK_LIMIT": 2},
                                                  "helper": {"port": W.port(), "proto": 1, "bad_for": "0.1.1"}})
lines = W.sentences(out)
check("the update ends with 1: it did not go through", code == 1, code)
check("one sentence: the update failed, why, and that the old version runs again on both devices",
      any(x.startswith("The update to 0.1.1 failed: your phone's helper did not connect to the new service within 2 seconds.")
          and "The old version 0.1.0 is running again on this computer and on your phone." in x for x in lines),
      lines[-1][:200] if lines else "no output")
check("nothing printed names the phone's serial or this computer's key", S.SERIAL not in out + err and W.TEST_PUB not in out + err)
check("the old version runs whole again: 0.1.0 with its helper connected", W.wait_for(lambda: W.running("0.1.0")),
      W.service_state().get("version"))
link = Path(W.data() / "current").resolve()
check("the current link names the old copy again", link == (W.data() / "versions" / "0.1.0").resolve(), link)
check("the old helper is back in the phone's folder", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
check("no .old copy is left on the phone", not any(p.name.endswith(".old") for p in (box.stand / "files").iterdir()))
check("the app on the phone is still installed", box.phone_state().get("installed") == W.PKG,
      box.phone_state().get("installed"))

W.finish(box)
print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
