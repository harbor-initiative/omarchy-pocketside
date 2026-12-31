#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app on the phone that was set up for another computer: the run stops and names it; the second run goes on
once the app is fixed."""
import os
import select
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("the app belongs to another computer: answered no",
       lambda: box.phone_set(app_cert="QUFBQQ=="), "app", "\n",
       ["another computer"], lambda: box.phone_set(app_cert=None), fix_stdin="y\n", chain="app")

# the take-over question is asked only after Pocketside's own adb server is ended
box.phone_set(app_cert="QUFBQQ==")
prompt = b"Type y to set it up for this computer instead"
proc = subprocess.Popen([sys.executable, "-I", str(X.B.CHILD), str(C.src), "app", "0"],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
seen = b""
deadline = time.monotonic() + 60
while prompt not in seen and time.monotonic() < deadline:
    ready, _, _ = select.select([proc.stdout], [], [], 0.5)
    if ready:
        chunk = os.read(proc.stdout.fileno(), 4096)
        if not chunk:
            break
        seen += chunk
S.check("before the take-over question: Pocketside's adb server is ended",
        prompt in seen and box.calls() and box.calls()[-1]["argv"] == ["kill-server"],
        (seen[-200:], [c["argv"] for c in box.calls()[-3:]]))
proc.stdin.write(b"n\n")
proc.stdin.flush()
proc.stdin.close()
rest = proc.stdout.read()
proc.wait(timeout=60)
both = (seen + rest).decode(errors="replace")
S.check("answered no: stops with the another-computer sentence, no traceback, adb still ended",
        proc.returncode != 0 and "another computer" in both and "Traceback" not in both
        and box.calls()[-1]["argv"] == ["kill-server"], (proc.returncode, both[-300:]))
box.cleanup()
S.finish()
