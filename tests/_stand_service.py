#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The service of one copy, started as the unit starts it (tests/_stand_systemctl.py): the copy's own front end runs
`serve`, with the copy's own modules, and with the test's timers and address rule (the sealed box has no tailnet).
The argument is the path of the copy's service/pocketside."""
import ipaddress
import runpy
import sys
from pathlib import Path

front = Path(sys.argv[1]).resolve()
service_dir = front.parent
sys.path[0:0] = [str(service_dir), str(service_dir.parent / "setup")]
import common  # noqa: E402
import link  # noqa: E402

common.ALLOWED_NETS = [ipaddress.ip_network("127.0.0.0/8")]
for name, value in {"PING_OPEN": 1, "PING_KIT": 1, "PING_REST": 1, "FIRST_TRY": 1, "START_WAIT": 1, "NUDGE_AFTER": 1,
                    "RETRY": [1, 1, 1], "MISSES": 2, "OPEN_MISSES": 2, "TICKET_LIFE": 3, "COMMAND_LIMIT": 2,
                    "HELLO_LIMIT": 3}.items():
    setattr(link, name, value)
sys.argv = [str(front), "serve"]
runpy.run_path(str(front), run_name="__main__")
