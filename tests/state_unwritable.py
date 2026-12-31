# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A part whose state holds a value that JSON cannot write is logged as a fault of that part and left out of the
state. The service keeps running, and the state keeps the other keys."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")})
(box.fake_dir / "bad_state").write_text("")
(box.fake_dir / "bad_phone").write_text("")
box.start(wait_up=False)
try:
    up = L.until(10, lambda: box.up())
    L.check("a part's state JSON cannot write: the service comes up", bool(up), box.log()[-200:])
    time.sleep(1)
    L.check("a part's state JSON cannot write: the service is still running", box.proc.poll() is None,
            str(box.proc.poll()))
    state = box.state() or {}
    L.check("a part's state JSON cannot write: the state is written, without that key",
            "unwritable" not in state and "ready" in state, str(sorted(state)))
    L.check("a part's state JSON cannot write: the fault is logged for that part and hook",
            "screen failed in state (TypeError)" in box.log(), box.log()[-200:])
    L.check("a part's phone keys JSON cannot write: the fault is logged, and the state keeps the phone's block",
            "screen failed in phone (TypeError)" in box.log() and "phone" in state, box.log()[-200:])
finally:
    box.close()
L.finish()
