#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app on the phone that has lost its key."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("the app has lost its key",
       lambda: box.phone_set(app_cert=X.our_certificate(C), app_key_lost=True), "app", "\n",
       ["lost its key"], lambda: box.phone_set(app_cert=None, app_key_lost=False), chain="app")
C.case("a right the phone refuses is named with its taps",
       lambda: box.phone_set(refuse=["listener"]), "app", "\n",
       ["Settings > Notifications > Notification access"], fails=False, chain="app")
box.cleanup()
S.finish()
