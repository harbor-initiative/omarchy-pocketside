# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A plugin look that fails does not end the service: placed.json names a folder that cannot be read (a user that
does not exist), the look fails, the failure is logged once, and the service stays up and keeps answering."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box()
box.state_dir.mkdir(parents=True, exist_ok=True)
(box.state_dir / "placed.json").write_text(json.dumps({"plugin": "~nosuchuser_probe/pocketside"}))
box.start()
try:
    L.check("a plugin look that fails: the service comes up", box.up(), box.log()[-200:])
    time.sleep(4)
    L.check("a plugin look that fails: the service is still running", box.proc.poll() is None,
            str(box.proc.poll()))
    L.check("a plugin look that fails: the state is still written and answers", box.state() is not None, "")
    count = box.log().count("plugin check failed (RuntimeError)")
    L.check("a plugin look that fails: the failure is logged once", count == 1, str(count))
finally:
    box.close()
L.finish()
