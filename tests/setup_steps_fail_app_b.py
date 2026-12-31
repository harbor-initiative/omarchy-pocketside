#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app on the phone that was set up with another key: the run stops and names it; once the app is removed
a second run goes on."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("the app is there with another key",
       lambda: X.other_key_app(C), "app", "", ["another key"],
       lambda: box.phone_set(installed=None), chain="app")
box.cleanup()
S.finish()
