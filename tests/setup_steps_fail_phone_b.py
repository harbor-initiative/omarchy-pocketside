#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The failures after the helper: the scrcpy server file missing beside its program, and this computer's service that
does not start."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402

C = X.Cases()
box = C.box

C.case("the scrcpy server file is missing",
       lambda: (box.share / "scrcpy-server").unlink(), "bridge", "",
       ["is missing a file it needs"], lambda: (box.share / "scrcpy-server").write_bytes(b"x"), chain="bridge")
C.case("the service does not start on this computer",
       lambda: box.computer(systemctl_fails=True), "connected", "",
       ["couldn't start on this computer"], lambda: box.computer(systemctl_fails=False), chain="connected")

box.cleanup()
import _stand as S  # noqa: E402
S.finish()
