# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The service's run folder removed by hand: the next write of the state ends the service with exit 1, so systemd
starts it again; it does not rebuild a folder that is not there any more."""
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box()
box.start()
try:
    for _ in range(40):                  # the service may still be writing into it: removed until it is gone
        shutil.rmtree(box.pocketside_run, ignore_errors=True)
        if not box.pocketside_run.exists():
            break
        time.sleep(0.05)
    # the next state write is the clock's, within 20 s; the command socket went with the folder
    ended = L.until(30, lambda: box.proc.poll() is not None, 0.2)
    L.check("the run folder removed: the service ends", bool(ended), str(box.proc.poll()))
    L.check("the run folder removed: it ends with exit 1", box.proc.poll() == 1, str(box.proc.poll()))
    L.check("the run folder removed: the folder is not rebuilt", not box.pocketside_run.exists(), "")
    L.check("the run folder removed: the reason is logged", "state_file is gone, leaving to be started again"
            in box.log(), box.log()[-200:])
finally:
    box.close()
L.finish()
