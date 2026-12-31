# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A state over its size gives up its oldest alerts quickly: the newest are kept, and the text fits."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import service as S  # noqa: E402

stub = type("Stub", (), {"over_logged": True})()
alerts = [{"when": t, "id": str(t), "text": "x" * 1000} for t in range(1, 1501)]
t0 = time.monotonic()
text = S.Service.shrink(stub, {"v": 1, "alerts": alerts})
took = time.monotonic() - t0
kept = [a["when"] for a in json.loads(text)["alerts"]]
L.check("a state of 1500 alerts over its size is shrunk in under two seconds", took < 2, round(took, 2))
L.check("the newest alerts are kept, the oldest go, and the text fits",
        kept == list(range(kept[0], 1501)) and len(text) <= S.STATE_MAX and kept[-1] == 1500, (kept[:2], len(kept)))
L.finish()
