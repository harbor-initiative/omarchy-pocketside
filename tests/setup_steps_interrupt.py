#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Ctrl+C anywhere: the one sentence, exit code 130, no traceback, nothing half written, and the next run finishes,
which shows the lock is free. Covered: at the start of two steps, at the third change on disk, and while the pairing
page is waited for."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _setup_kill as K  # noqa: E402
import _stand as S  # noqa: E402

INTERRUPTED = ("Setup stopped. What is done stays. Run pocketside setup to go on, or pocketside uninstall to take it "
               "back.")

K.check_kill("pair", "interrupt")
K.check_kill("choices", "interrupt")

box = B.SetupBox()
src = box.src

box.fresh()
box.phone_set(**K.PAIRING)
code, text = B.child(src, "", 0, stdin="123456\n\n", intat=3)
S.check("Ctrl+C at the third change: exit code 130, the sentence, no traceback",
        code == 130 and INTERRUPTED in text and "Traceback" not in text, (code, text.strip()[-200:]))
S.check("after that stop nothing on disk is unlisted or missing",
        not K.unlisted(box.home) and not K.missing(box.home),
        (K.unlisted(box.home)[:3], K.missing(box.home)[:3]))
code, text = B.child(src, "", 0, stdin="123456\n\n")
S.check("the run after the stop at the third change finishes",
        code == 0 and "Pocketside is ready" in text, text.strip()[-200:])

box.fresh()
box.phone_set(pairing=[])
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PK_TEST_PAGE_WAIT="60", PK_TEST_PAGE_LOOK="0.3")
proc = subprocess.Popen([sys.executable, "-I", str(B.CHILD), str(src), "pair", "0", ""],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
deadline = time.monotonic() + 60
while box.phone_state().get("pair_looks", 0) < 2 and time.monotonic() < deadline:
    time.sleep(0.2)
proc.send_signal(signal.SIGINT)
out, err = proc.communicate(timeout=60)
both = out + err
S.check("Ctrl+C while the pairing page is waited for: exit code 130, the sentence, no traceback",
        proc.returncode == 130 and INTERRUPTED in both and "Traceback" not in both,
        (proc.returncode, both.strip()[-200:]))
S.check("after that stop nothing on disk is unlisted or missing",
        not K.unlisted(box.home) and not K.missing(box.home))
box.phone_set(**K.PAIRING)
code, text = B.child(src, "", 0, stdin="123456\n\n")
S.check("the run after the stop during the wait finishes", code == 0 and "Pocketside is ready" in text,
        text.strip()[-200:])

box.cleanup()
S.finish()
