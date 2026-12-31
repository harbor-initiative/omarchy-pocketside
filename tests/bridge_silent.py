# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A data stream whose computer goes silent is closed after STALL and the request answers; it is not held forever."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
STALL = 60.0

h = hub.Hub().start()
try:
    h.phone_file("lock.json", {"locked": False, "secure": True})
    rid, sock = h.stream("put", name="silent.bin", size=10, to="downloads", limit=10)
    L.check("the data stream is opened for the put", sock is not None, sock)
    t0 = time.monotonic()
    r = h.answer(rid, limit=STALL + 8)
    took = time.monotonic() - t0
    L.check("a silent data stream ends the put with cut after about STALL seconds",
            r is not None and r.get("error") in ("cut", "failed") and STALL - 2 <= took <= STALL + 5,
            (r, round(took, 1)))
finally:
    h.close()
L.finish()
