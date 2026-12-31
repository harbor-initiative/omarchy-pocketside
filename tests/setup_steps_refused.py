#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A right the phone refuses: setup names it with its taps, goes on, and the summary lists it."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

def refuse_listener():
    box.phone_set(refuse=["listener"])


C.start()
refuse_listener()
code, text = C.run("", "123456\n\n\n")
S.check("a refused right: its taps are named", "Settings > Notifications > Notification access" in text,
        text.strip()[-300:])
S.check("a refused right: the run finishes", code == 0 and "Pocketside is ready" in text, code)
S.check("a refused right: the summary lists it, and the taps are named above",
        "Refused on your phone: listener. The taps are named above." in text, text.strip()[-300:])
box.cleanup()
S.finish()
