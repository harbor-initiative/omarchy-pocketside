#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The bridge sleeper that the stand-in starts for a phone's bridge is the box's own: the box ends each one it started,
by its pid, only while that pid still has the start time it had and is still a bridge sleeper. This runs a child test
that starts one and then fails (or passes) on purpose, and checks that the sleeper is gone when the child has ended."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()

CHILD = """
import subprocess, sys
sys.path.insert(0, {tests!r})
import _stand as S
box = S.Box()
box.stand_phone()
subprocess.run([str(box.phonebin / "app_process"), "Bridge", "run"], check=True, timeout=60, cwd=str(box.root))
pid = (box.stand / "started.txt").read_text().split()[0]
print(pid, S._running(pid), flush=True)
sys.exit({code})
"""


def child(code):
    """Run a child test that starts a sleeper and ends with `code`. Returns (exit code, pid, running when it began
    to end)."""
    res = subprocess.run([sys.executable, "-I", "-c", CHILD.format(tests=str(HERE), code=code)],
                         capture_output=True, text=True, timeout=200, cwd=str(box.root))
    pid, running = res.stdout.split()[:2]
    return res.returncode, pid, running == "True"


code, pid, was_running = child(1)
S.check("a child that fails (on purpose) ends with 1, and its sleeper was running", code == 1 and was_running,
        (code, pid, was_running))
S.check("the sleeper of that failing child is gone after it ended", not S._running(pid), pid)

code, pid, was_running = child(0)
S.check("a child that passes ends with 0, and its sleeper was running", code == 0 and was_running, (code, pid))
S.check("the sleeper of that passing child is gone too", not S._running(pid), pid)
# the box ends only what is still the bridge sleeper it started: a process with another first argument, or with
# another start time (a pid that was taken again), is left running
other = subprocess.Popen(["sleep", "30"])
reg = box.stand / "started.txt"
reg.write_text(f"{other.pid} {S._proc_field(other.pid, 19)}\n")
box.end_started()
S.check("a process that is not the bridge's sleeper, with the same start time, is left running", other.poll() is None)
reg.write_text(f"{other.pid} 0\n")
box.end_started()
S.check("a process with another start time than the one written is left running", other.poll() is None)
other.kill()
other.wait()
S.finish()
