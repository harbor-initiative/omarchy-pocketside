# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Signals and the phone connection: SIGTERM and SIGHUP close Pocketside's own adb server and exit cleanly with no
traceback, and a question is asked only after that server is ended, so nothing listens while a person types."""
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

INTERRUPTED = "Setup stopped. What is done stays."
PHONE_JSON = ".config/pocketside/phone.json"
QUESTION = b"Tailscale isn't on your phone"


def paired_box(box):
    box.fresh()
    box.phone_set(accepts_all=True)
    path = box.home / PHONE_JSON
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'{{"v": 1, "serial": "{S.SERIAL}", "model": "Example-One", "sdk": 37, "android": "17"}}\n')


def child_env():
    return dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def adb_call(box, *words):
    return [c for c in box.calls() if all(w in c["argv"] for w in words)]


box = B.SetupBox()
src = box.src
try:
    for sig, name in ((signal.SIGTERM, "SIGTERM"), (signal.SIGHUP, "SIGHUP")):
        paired_box(box)
        box.phone_set(slow_shell=5)
        proc = subprocess.Popen([sys.executable, "-I", str(B.CHILD), str(src), "tailscale", "0"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=child_env())
        deadline = time.monotonic() + 30
        shell_seen = False
        while time.monotonic() < deadline and not shell_seen:
            shell_seen = any("shell" in c["argv"] for c in box.calls())
            if not shell_seen:
                time.sleep(0.1)
        S.check(f"{name} during a phone call: the child reached the phone", shell_seen)
        proc.send_signal(sig)
        out, err = proc.communicate(timeout=30)
        both = out + err
        S.check(f"{name} during setup: exits cleanly with the stop sentence and no traceback",
                proc.returncode == 130 and INTERRUPTED in both and "Traceback" not in both,
                (proc.returncode, both.strip()[-200:]))
        calls = box.calls()
        last_shell = max((i for i, c in enumerate(calls) if "shell" in c["argv"]), default=-1)
        S.check(f"{name} during setup: Pocketside's own adb server is ended after the signal",
                last_shell >= 0 and any(c["argv"] == ["kill-server"] for c in calls[last_shell + 1:]),
                [c["argv"] for c in calls[last_shell:]])

    # the Tailscale question is asked only after the adb server is ended
    paired_box(box)
    box.phone_set(tailscale_app=False)
    proc = subprocess.Popen([sys.executable, "-I", str(B.CHILD), str(src), "tailscale", "0"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=child_env())
    seen = b""
    deadline = time.monotonic() + 30
    while QUESTION not in seen and time.monotonic() < deadline:
        ready, _, _ = select.select([proc.stdout], [], [], 0.5)
        if ready:
            chunk = os.read(proc.stdout.fileno(), 4096)
            if not chunk:
                break
            seen += chunk
    S.check("before the question: the phone was checked and adb was ended",
            QUESTION in seen and box.calls() and box.calls()[-1]["argv"] == ["kill-server"],
            (seen[-200:], [c["argv"] for c in box.calls()[-3:]]))
    proc.stdin.write(b"\n")
    proc.stdin.flush()
    proc.stdin.close()
    rest = proc.stdout.read()
    proc.wait(timeout=30)
    both = (seen + rest).decode(errors="replace")
    S.check("the question goes on to the missing-Tailscale sentence with no traceback and adb ended",
            proc.returncode == 1 and "Tailscale isn't on your phone yet" in both and "Traceback" not in both
            and box.calls()[-1]["argv"] == ["kill-server"],
            (proc.returncode, both[-300:]))
finally:
    box.cleanup()
S.finish()
