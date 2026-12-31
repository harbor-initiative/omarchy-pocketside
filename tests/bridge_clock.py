# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A healthy link idle for 22 s keeps its one link and logs no stall: a completed write does not start the
stall clock for the next one."""
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

h = hub.Hub().start()
try:
    r = h.ask("ping")
    L.check("ping is answered ok", r and r.get("ok") is True, r)
    time.sleep(22)
    L.check("after 22 s idle the link is still the first one", h.links == 1, h.links)
    L.check("no stall is logged", "write stalled" not in h.log(), h.log()[-200:])
    r = h.ask("ping")
    L.check("ping still answered on that link", r and r.get("ok") is True, r)
finally:
    h.close()
L.finish()
