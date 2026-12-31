#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The wording of what is left on the phone: names with spaces stay whole, and the count of files is in the right
form."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
copy = W.make_copy(box.root / "copy")
W.install_copy(copy, "0.1.0")
(W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
(W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
W.fake_phone(box, pub_line=W.TEST_PUB)
(box.stand / "files" / "my notes.txt").write_text("a file of the person's, put there by hand\n")
code, out, err = W.run_cmd("uninstall", copy, None, {"yes": True})
lines = W.sentences(out)
check("the phone folder that stays names the file with its space whole, as one name",
      "Still here: " in " ".join(lines) and any(x.startswith("Still here: ") and "my notes.txt" in x for x in lines), lines)
check("the reason is the phone's folder, in one sentence",
      any("Your phone's Pocketside folder still holds my notes.txt, which Pocketside did not make." in x for x in lines), lines)
check("the uninstall ends with 1, since one thing stays", code == 1, code)
W.finish(box)
end()
