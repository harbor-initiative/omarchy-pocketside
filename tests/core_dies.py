# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Which core tasks may end the service. A look that fails (the plugin's version) never does: it is logged once and
looked at again. Listening and reconnecting do: a task that dies is logged as stopped working, and the service goes
down with code 1 so that systemd starts it again."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(patch={"common.plugin_place": {"returns": 5}}).start()
try:
    time.sleep(4)
    L.check("a plugin look that fails: the service stays up", box.proc.poll() is None, str(box.proc.poll()))
    n = box.log().count("plugin check failed (TypeError)")
    L.check("a plugin look that fails: it is logged once", n == 1, n)
finally:
    box.close()

box = L.Box(patch={"common.tailnet_status": {"raises": "RuntimeError"}}).start(wait_up=False)
try:
    code = None
    try:
        code = box.proc.wait(20)
    except subprocess.TimeoutExpired:
        pass
    L.check("a listening task that dies: the service goes down with code 1", code == 1, str(code))
    said = "listening stopped working (RuntimeError), leaving to be started again" in box.log()
    L.check("the death is logged with its task and its kind", said, "" if said else box.log()[-300:])
finally:
    box.close()
L.finish()
