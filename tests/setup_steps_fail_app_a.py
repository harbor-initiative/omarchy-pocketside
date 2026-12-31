#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app on the phone when the phone is locked, and when the install is blocked by the phone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("the phone is locked when the app is installed",
       lambda: box.phone_set(locked=True), "app", "", ["Your phone is locked"],
       lambda: box.phone_set(locked=False), chain="app")
C.case("the install is blocked by the phone",
       lambda: box.phone_set(install_result="INSTALL_FAILED_VERIFICATION_FAILURE"), "app", "\n",
       ["blocked the install"], lambda: box.phone_set(install_result="Success"), chain="app")
box.cleanup()
S.finish()
