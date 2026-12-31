#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""One lock for setup, update and uninstall, shared by the terminal and the service's own repair. A repair that finds the
lock held leaves at once and says nothing; a terminal waits a few seconds for it, then says why it stops; a terminal
that gets the lock in that time goes on."""
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

HOLD = ("import fcntl, os, sys\n"
        "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n"
        "fcntl.flock(fd, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\n"
        "sys.stdin.read()\n")
BUSY = "is already running. Wait for it to finish, then run this again."


def hold(lock):
    """A process that takes the lock and keeps it until its standard input closes."""
    p = subprocess.Popen([sys.executable, "-I", "-c", HOLD, str(lock)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    S.check("the holder has the lock", p.stdout.readline().strip() == "held")
    return p


def free(p):
    p.stdin.close()
    p.wait(10)


def sentences(text):
    return [x for x in text.splitlines() if x.strip() and not x.startswith(("code=", "changes="))]


box = B.SetupBox()
src = box.src
lock = box.run / "pocketside" / "setup.lock"          # the runtime folder of this box, not the real one
lock.parent.mkdir(mode=0o700, exist_ok=True)
try:
    holder = hold(lock)
    try:
        t0 = time.monotonic()
        code, text = B.child(src, "bridge", 0, auto=True)
        took = time.monotonic() - t0
        S.check("a repair that finds the lock held leaves at once", code != 0 and took < 4, round(took, 1))
        S.check("a repair that finds the lock held says nothing", sentences(text) == [], text.strip()[-200:])

        t0 = time.monotonic()
        code, text = B.child(src, "bridge", 0)
        took = time.monotonic() - t0
        S.check("a terminal waits a few seconds for the lock, then says it is busy",
                code != 0 and BUSY in text and 4 <= took < 30, (code, round(took, 1), text.strip()[-200:]))
    finally:
        free(holder)

    holder = hold(lock)
    timer = threading.Timer(1.0, free, args=(holder,))
    timer.start()
    t0 = time.monotonic()
    code, text = B.child(src, "bridge", 0)
    took = time.monotonic() - t0
    timer.join()
    S.check("a terminal that gets the lock within the wait goes on, and does not say it is busy",
            BUSY not in text and took < 30, (code, round(took, 1), text.strip()[-200:]))
finally:
    box.cleanup()
S.finish()
