#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update whose new service does not start. The old version must run whole again on this computer and on the phone,
its helper connected to it, and one sentence must say what happened and what to do. The start is refused once (the
stand-in's fail-once switch), so the rollback's own start goes through."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
check("the old version 0.1.0 runs, its helper connected", W.running("0.1.0"))
(box.run / "stand-fail-once").write_text("start\n")          # the new service's start is refused once
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("the refused start was the one injected", not (box.run / "stand-fail-once").exists())
check("one sentence: the update failed, why, and that the old version runs again on both devices",
      any(x.startswith("The update to 0.1.1 failed: Pocketside's service did not start with the new version.")
          and "The old version 0.1.0 is running again on this computer and on your phone." in x for x in lines),
      lines[-1][:200] if lines else "no output")
check("nothing printed names the phone's serial or this computer's key", W.S.SERIAL not in out + err and W.TEST_PUB not in out + err)
check("the old version runs whole again: 0.1.0 with its helper connected", W.wait_for(lambda: W.running("0.1.0")))
check("the current link names the old copy again", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.0").resolve())
check("the old helper is back in the phone's folder", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
check("no .old copy is left on the phone", not any(p.name.endswith(".old") for p in (box.stand / "files").iterdir()))
check("the app on the phone is still installed", box.phone_state().get("installed") == W.PKG)
W.finish(box)
end()
