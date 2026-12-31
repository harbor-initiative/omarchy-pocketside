# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option's take runs on the options' own thread: the link answers ping meanwhile, and each request gets exactly one
answer, also when the option answers and returns false, or answers twice."""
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
    h.send({"id": rid, "do": "slow"})                 # its take takes 15 s
    t0 = time.monotonic()
    r = h.ask("ping", limit=3)
    took = time.monotonic() - t0
    L.check("ping is answered ok within 1 s while a take takes 15 s", r and r.get("ok") is True and took < 1.0,
            (r, round(took, 2)))
    r = h.answer(rid, limit=20)
    L.check("the slow take is answered ok once it is done", r and r.get("ok") is True, r)

    rid = secrets.token_hex(16)
    h.send({"id": rid, "do": "okfalse"})              # answers ok, then returns false: the program must not answer again
    h.answer(rid, limit=5)
    time.sleep(1)
    L.check("an option that answers and returns false gets exactly one reply",
            len(replies(h, rid)) == 1 and replies(h, rid)[0].get("ok") is True, replies(h, rid))

    rid = secrets.token_hex(16)
    h.send({"id": rid, "do": "twice"})                # answers twice: the second is dropped
    h.answer(rid, limit=5)
    time.sleep(1)
    L.check("an option that answers twice gets exactly one reply", len(replies(h, rid)) == 1, replies(h, rid))

    rid = secrets.token_hex(16)
    h.send({"id": rid, "do": "nobody"})               # no option takes it: unknown_verb, once
    r = h.answer(rid, limit=5)
    time.sleep(1)
    L.check("a verb no option takes is unknown_verb, and answered once",
            r and r.get("error") == "unknown_verb" and len(replies(h, rid)) == 1, replies(h, rid))
finally:
    h.close()
L.finish()
