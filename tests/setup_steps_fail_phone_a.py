#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The failures on the phone before the helper runs: Tailscale off on the phone, no room on the phone, and a helper that
does not stay running."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402

C = X.Cases()
box = C.box

C.case("Tailscale off on the phone",
       lambda: box.phone_set(tailscale_on=False), "tailscale", "",
       ["Tailscale is off on your phone"], lambda: box.phone_set(tailscale_on=True), chain="tailscale")
C.case("disk full on the phone",
       lambda: box.phone_set(free_bytes=10), "bridge", "",
       ["no room left"], lambda: box.phone_set(free_bytes=10**9), chain="bridge")
C.case("the helper does not stay running",
       lambda: box.phone_set(helper_fails=True), "bridge", "",
       ["didn't stay running"], lambda: box.phone_set(helper_fails=False), chain="bridge")

box.cleanup()
import _stand as S  # noqa: E402
S.finish()
