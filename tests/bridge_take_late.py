# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A take that is not over after 20 s is answered failed; the answer the option gives later is dropped, so the
computer gets one answer for the request."""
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



def replies(h, rid):
    return [m for m in h.messages if m.get("re") == rid]


h = hub.Hub().start(options=["takeopt"])
try:
    r = h.ask("hello", options=["takeopt"])
    L.check("takeopt loads", r and r.get("failed") == [], r)
    rid = secrets.token_hex(16)
    h.send({"id": rid, "do": "late"})                 # the option answers 22 s after the request
    t0 = time.monotonic()
    r = h.answer(rid, limit=25)
    took = time.monotonic() - t0
    L.check("a take not over after 20 s is answered failed, at about 20 s",
            r and r.get("ok") is False and r.get("error") == "failed" and 19 <= took <= 23, (r, round(took, 1)))
    time.sleep(4)                                     # the option's own answer comes at 22 s
    L.check("the late answer is dropped: exactly one reply for the request", len(replies(h, rid)) == 1,
            replies(h, rid))
    L.check("the program names the take that is over the limit", "did not answer within 20 s" in h.log(),
            h.log()[-200:])
finally:
    h.close()
L.finish()
