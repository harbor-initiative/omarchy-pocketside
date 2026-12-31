# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A child that the service starts ends when its time is over or its caller is cancelled, and with it whatever it
started (in process, quick): capture() gives "" then; setup_child() gives "failed" when the child hangs past its
limit, and the code and sentence of a child that finishes. A child that cannot start is "failed" too."""
import asyncio
import os
import signal
import sys
import tempfile
import time
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="pocketside-children-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _trace  # noqa: E402
_trace.install()
import common  # noqa: E402
import _lib as L  # noqa: E402
os.environ["PATH"] = f"{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"     # stand-in adb: never the real one

def give_up(*_):                           # a child that is never ended would hold this test for ever
    print("FAIL  a child is ended in time: the test waited for it", flush=True)
    os._exit(1)


signal.signal(signal.SIGALRM, give_up)
signal.alarm(120)
TREE = WORK / "tree.py"
TREE.write_text(
    "import subprocess, sys, time\n"
    "from pathlib import Path\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
    "Path(sys.argv[1]).write_text(str(child.pid))\n"
    "time.sleep(600)\n")


def alive(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def pid_of(path):
    return int(path.read_text()) if path.exists() else None


def gone(path):
    return L.until(5, lambda: pid_of(path) is not None and not alive(pid_of(path)))


async def cancel_after_start(path):
    task = asyncio.ensure_future(common.capture(sys.executable, "-I", str(TREE), str(path), t=60))
    await asyncio.sleep(0.2)
    while not path.exists():
        await asyncio.sleep(0.05)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return True
    return False


# capture(): the time is over, and what the command started ends with it
pid_file = WORK / "pid-time"
start = time.monotonic()
text = asyncio.run(common.capture(sys.executable, "-I", str(TREE), str(pid_file), t=1))
L.check("capture: past its time, it gives nothing", text == "" and time.monotonic() - start < 6, text)
L.check("capture: what it started is ended with it", gone(pid_file))

# capture(): the caller is cancelled, and the same happens
pid_file = WORK / "pid-cancel"
L.check("capture: a cancelled caller is cancelled, not answered", asyncio.run(cancel_after_start(pid_file)))
L.check("capture: what it started is ended when the caller is cancelled", gone(pid_file))

L.check("capture: a command's output is given", asyncio.run(common.capture(sys.executable, "-c", "print('hi')")) == "hi\n")
L.check("capture: a command that is not there gives nothing",
        asyncio.run(common.capture("/nonexistent/program")) == "")

# setup_child(): the stand-in setup program, with the mode the test chooses in its folder
fake = WORK / "fake"
fake.mkdir()
os.environ["FAKE_DIR"] = str(fake)
common.APP = L.FAKE / "setup"
ran = lambda flag: (fake / "setup.log").read_text().count(flag)  # noqa: E731


def set_mode(flag, value):
    (fake / f"{flag}.mode").write_text(value)


set_mode("auto", "code:setup")
L.check("setup_child: a code and the sentence of the last line",
        asyncio.run(common.setup_child("bridge", "--auto", 30)) == ("setup", "Sentence from setup."))
set_mode("auto", "code:")
L.check("setup_child: an empty code is success", asyncio.run(common.setup_child("bridge", "--auto", 30))[0] == "")
set_mode("auto", "die")
L.check("setup_child: a child that dies says failed",
        asyncio.run(common.setup_child("bridge", "--auto", 30)) == ("failed", ""))
set_mode("auto", "silent")
L.check("setup_child: a child that prints nothing says failed",
        asyncio.run(common.setup_child("bridge", "--auto", 30)) == ("failed", ""))
set_mode("auto", "code:")
L.check("setup_child: the step and the flag are passed on",
        asyncio.run(common.setup_child(None, "--auto")) == ("", "Sentence from setup.") and ran("--auto") >= 1)

set_mode("auto", "hang")
hang = fake / "child.pid"
start = time.monotonic()
L.check("setup_child: a child that hangs is failed at its limit",
        asyncio.run(common.setup_child("bridge", "--auto", 1)) == ("failed", "") and time.monotonic() - start < 6)
L.check("setup_child: what the hung child started is ended with it", gone(hang))

real = sys.executable
sys.executable = "/nonexistent/python"
try:
    L.check("setup_child: a child that cannot start says failed",
            asyncio.run(common.setup_child("bridge", "--auto", 30)) == ("failed", ""))
finally:
    sys.executable = real
L.finish()
