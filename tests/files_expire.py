# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A held file waits for WAIT seconds, and after that it is gone with its bytes: the wait is shortened here."""
import json
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(HERE / "_files_limits.py")
BUS = str(HERE / "_alerts_bus.py")

b = P.box(stand_ins={"files": LIMITS, "bus": BUS}, env={"PK_LIMITS": json.dumps({"WAIT": 2})})
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    data = b"made-up bytes that wait\n"
    app.items = [({"name": "waits.bin", "mime": "application/octet-stream", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "files", 1)
    held = b.dir / "cache" / "pocketside" / "held"
    L.until(10, lambda: held.exists() and any(held.glob("*.held")))
    held_then = [p.name for p in held.glob("*.held")]
    time.sleep(3.2)
    left = [p.name for p in held.glob("*.held")] if held.exists() else []
    L.check("a held file is there while it waits", len(held_then) == 1, held_then)
    L.check("after its wait the held file, and its bytes, are gone",
            left == [] and (b.state() or {}).get("ask") == [], (left, (b.state() or {}).get("ask")))
finally:
    b.close()
L.finish()
