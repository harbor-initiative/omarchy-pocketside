#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The real service's events log: the real program runs inside the sealed box, writes its start line, and the log holds no
serial, no key and no file name of the person's. The service is started by this test and stopped by this test."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_person as P  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
SERVICE = HERE.parent / "service" / "pocketside"
proc = subprocess.Popen([sys.executable, "-B", str(SERVICE), "serve"], env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
log = W.state() / "events.log"
try:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (log.exists() and "service started" in log.read_text()):
        time.sleep(0.3)
    time.sleep(1)
finally:
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
text = log.read_text(errors="replace") if log.exists() else ""
check("the real service writes its start line to the events log", "service started" in text, text[-200:])
names = [Path(x).name for x in P.PERSON_ALL]
leaks = [x for x in [W.S.SERIAL, W.TEST_PUB.split()[0]] + names if x in text]
check("the log holds no serial, no key and no file name of the person's", not leaks, leaks[:3])
check("the log holds no private key text", "PRIVATE KEY" not in text)
W.finish(box)
end()
