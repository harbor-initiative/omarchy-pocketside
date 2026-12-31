#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The new helper arrives on the phone with the wrong checksum. The phone's own check refuses it before it replaces
anything, the copy that arrived is taken away, the old helper keeps running, and the sentence says the old version runs."""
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
W.shim(box, "sha256sum", 'case "$*" in *bridge.dex.new*) if [ -f "$STAND/sha-bad" ]; then '
                         'echo "0000000000000000000000000000000000000000000000000000000000000000  $2"; exit 0; fi;; esac\n'
                         'exec /usr/bin/sha256sum "$@"\n')
(box.stand / "sha-bad").write_text("bad\n")
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
lines = W.sentences(out)
check("the update ends with 1", code == 1, code)
check("one sentence: the copy on the phone is not the one sent, and the old version runs on both devices",
      any(x.startswith("The update to 0.1.1 failed: The copy on your phone is not the one this computer sent.")
          and "The old version 0.1.0 is running again on this computer and on your phone." in x for x in lines),
      lines[-1][:200] if lines else "no output")
check("the phone's helper is the old one", (box.stand / "files" / "bridge.dex").read_bytes() == W.OLD_HELPER)
check("the copy that arrived with the wrong checksum is taken away",
      not (box.stand / "files" / "bridge.dex.new").exists())
check("the old helper was not stopped: the same process runs", (box.stand / "files" / "pid").read_text() == pid_before)
W.finish(box)
end()
