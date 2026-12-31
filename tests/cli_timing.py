# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The command line answers at once where it can: `start` asks systemd for the unit and does not wait for it; `say`
takes the first line of what is typed and does not wait for the end of input; a closed standard input and a log with
bytes that are not text are answered with a sentence, not a traceback."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

PK = str(L.SERVICE / "pocketside")


def start_does_not_wait():
    box = L.Box(env={"FAKE_SYSTEMCTL_SLOW": "5", "FAKE_TS_IP": "100.64.0.9"}).start(wait_up=False)
    try:
        t0 = time.monotonic()
        r = box.cli("start")
        took = time.monotonic() - t0
        L.check("start: the unit is asked for without waiting for it (about a second)", r.returncode == 0 and took < 2,
                (r.returncode, round(took, 2)))
        calls = box.calls("tailscale")
        L.check("start: Tailscale is not turned on again while it has an address",
                not any(c[:1] == ["up"] for c in calls), calls)
    finally:
        box.close()


def say_takes_the_first_line():
    box = L.Box().start()
    try:
        p = subprocess.Popen([sys.executable, "-I", PK, "say"], env=box.env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p.stdin.write("hello\n")
        p.stdin.flush()
        t0 = time.monotonic()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            pass
        took = time.monotonic() - t0
        L.check("say: the first line is enough: the answer comes within a second, with input still open",
                p.poll() == 0 and took < 2, (p.poll(), round(took, 2)))
        if p.poll() is None:
            p.kill()
        p.communicate()
    finally:
        box.close()


def closed_standard_input():
    box = L.Box().start()
    try:
        r = subprocess.run([sys.executable, "-I", PK, "say"], env=box.env, capture_output=True, text=True,
                           timeout=20, preexec_fn=lambda: os.close(0))
        L.check("say with standard input closed: one sentence and exit 1, no traceback",
                r.returncode == 1 and "No text came on standard input." in r.stdout and "Traceback" not in r.stderr,
                (r.returncode, r.stdout[:120], r.stderr[-120:]))
    finally:
        box.close()


def log_with_bytes_that_are_not_text():
    box = L.Box().start()
    try:
        box.state_dir.mkdir(parents=True, exist_ok=True)
        with open(box.state_dir / "events.log", "ab") as f:
            f.write(b"2026-12-30 00:00:00 service started \xff\xfe\n")
        r = box.cli("log")
        L.check("log with a byte that is not text: exit 0, the line is shown with a replacement",
                r.returncode == 0 and "service started" in r.stdout and "Traceback" not in r.stderr,
                (r.returncode, r.stderr[-160:]))
    finally:
        box.close()


start_does_not_wait()
say_takes_the_first_line()
closed_standard_input()
log_with_bytes_that_are_not_text()
L.finish()
