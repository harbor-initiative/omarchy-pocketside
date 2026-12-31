#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An update from a copy older than the one that runs: refused with one sentence, and nothing on either device changes."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
before = W.phone_files_now(box)
older = W.make_copy(box.root / "copy-0.0.9", version="0.0.9")
target = box.root / "phone-part-0.0.9"
target.mkdir()
(target / "bridge.dex").write_bytes(W.NEW_HELPER)
code, out, err = W.run_cmd("update", older, target)
lines = W.sentences(out)
check("refused with 1", code == 1, code)
check("the one sentence says what is older and what to do",
      lines == ["This copy is version 0.0.9, older than the 0.1.0 that is running, so nothing was changed. Run update "
                "from the newer plugin folder."], lines)
check("the old version still runs whole: 0.1.0 with its helper connected", W.running("0.1.0"))
check("the current link still names the old copy", (W.data() / "current").resolve() == (W.data() / "versions" / "0.1.0").resolve())
check("nothing is placed for 0.0.9", not (W.data() / "versions" / "0.0.9").exists())
check("the phone's files are as they were", W.phone_files_now(box) == before)
W.finish(box)
end()
