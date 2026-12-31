# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A second service, started while one runs, is refused before it builds anything or writes to the event log."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box().start()
try:
    before = box.log()
    r = subprocess.run([sys.executable, "-I", str(L.HERE / "_service.py"), "{}"], env=box.env,
                       capture_output=True, text=True, timeout=20)
    L.check("a second service exits 1 and says it is already running",
            r.returncode == 1 and "already running" in r.stderr, (r.returncode, r.stderr[-200:]))
    L.check("a second service writes nothing to the event log before it is refused", box.log() == before,
            box.log()[len(before):][-300:])
    L.check("the first service is still up", box.up())
finally:
    box.close()
L.finish()
