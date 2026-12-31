# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option whose window question never returns (hangup) holds nothing else: after the question is over 10 s it counts
as not up and is named once; ping is still answered within 1 s; another option's window (upopt) still counts, so the
silence ends the link."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
NAMED = "has not answered up() for more than 10 s"


def ping_time(h):
    t = time.monotonic()
    r = h.ask("ping", limit=5)
    return bool(r and r.get("ok") is True), time.monotonic() - t


h = hub.Hub().start(options=["hangup", "upopt"], lost=3)           # the silence limit is raised to 10 s
try:
    r = h.ask("hello", options=["hangup", "upopt"])
    L.check("both options load", r and r.get("failed") == [], r)
    ok, s = ping_time(h)
    L.check("ping is answered within 1 s at the start", ok and s < 1, s)
    L.check("the stuck question is named once it is over 10 s", h.wait(lambda: NAMED in h.log(), 30) is not None,
            h.log()[-200:])
    ok, s = ping_time(h)
    L.check("ping is answered within 1 s while the question is stuck", ok and s < 1, s)
    L.check("the other option's window still counts: the silence ends the link",
            h.wait(lambda: "watchdog: nothing from the computer for 10 s" in h.log(), 40) is not None, h.log()[-200:])
    L.check("the stuck question is named exactly once", h.log().count(NAMED) == 1, h.log().count(NAMED))
finally:
    h.close()
L.finish()
