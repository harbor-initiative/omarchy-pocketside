# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Only one service runs on this computer (quick): a second one says so and ends with 1, and the first goes on."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box().start()
try:
    second = subprocess.run([sys.executable, "-I", str(L.HERE / "_service.py"), "{}"], env=box.env,
                            capture_output=True, text=True, timeout=30)
    L.check("a second service ends with 1", second.returncode == 1, second.returncode)
    L.check("a second service says that Pocketside is already running", "Pocketside is already running."
            in second.stderr, second.stderr)
    L.check("the first is still running and answers", box.proc.poll() is None and box.command(["status"])[0])
finally:
    box.close()
L.finish()
