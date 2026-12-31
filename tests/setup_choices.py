#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The switches step: the numbers typed are the switches that go on, and the others stay off."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
src = box.src
try:
    box.fresh()
    code, text = B.child(src, "choices", 0, stdin="1 4\n")
    listed = re.findall(r"^  (\d+)\. ([a-z-]+): ", text, re.M)
    names = {int(n): name for n, name in listed}
    picked = {names.get(1), names.get(4)}
    data = json.loads((box.home / ".config/pocketside/settings.json").read_text())
    on = {name for name, value in data["on"].items() if value is True}
    S.check("switches: the numbers typed go on, and only those", len(listed) == 8 and on == picked,
            (sorted(on), sorted(picked), code))
finally:
    box.cleanup()
S.finish()
