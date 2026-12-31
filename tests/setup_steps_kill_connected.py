#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Setup killed with SIGKILL as the connected step starts, then run again. See _setup_kill.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_kill as K  # noqa: E402
import _stand as S  # noqa: E402

K.check_kill("connected")
S.finish()
