# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A burst of lock changes reads the lock at most twice: the lock checks wait 50 ms and take the last look, so a storm
of 30 looks in a row costs one or two reads of the device, not thirty."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

h = hub.Hub().start(options=["stormopt"])
try:
    r = h.ask("hello", options=["stormopt"])
    L.check("stormopt loads", r and r.get("failed") == [], r)
    r = h.ask("storm")
    reads = r.get("reads") if r else None
    L.check("30 lock looks in a burst read the lock at most twice", r and r.get("ok") is True
            and reads is not None and reads <= 2, r)
finally:
    h.close()
L.finish()
