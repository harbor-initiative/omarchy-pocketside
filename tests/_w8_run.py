#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Runs `pocketside update` or `pocketside uninstall` of the copy named by the second argument, through its own front
end, with the seams a sealed box cannot give. The first argument is the command. The third is the folder of the phone's
new part (the release archive is downloaded in a real run), or "-". The fourth is a JSON of what the test changes:
  "lifecycle": {NAME: value}       timings of lifecycle.py, for example LINK_LIMIT or BUSY_LIMIT
  "helper": {"port", "proto", "bad_for"}   the phone's helper is started as tests/_stand_helper.py dials, not as a sleeper;
                                   while the copy named by "bad_for" is current, it dials a port that nothing listens on
  "kill_at": N                     SIGKILL at the Nth step (a power cut at that point)
  "yes": true                      uninstall --yes
  "answers": [...]                 what is typed at each question of uninstall, in order (null for no answer)
  "service_only": true             place only the service files of the copy (the kill cases' slim copy)
Every step is printed as "STEP <n> <label> <seconds since start>" on standard output, before it is taken."""
import json
import os
import runpy
import signal
import sys
import time
from pathlib import Path

command, new_arg, target_arg = sys.argv[1], sys.argv[2], sys.argv[3]
patch = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
new = Path(new_arg).resolve()
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(new / "service"), str(new / "setup")]
import common  # noqa: E402
import lifecycle  # noqa: E402
import phone  # noqa: E402
import placed  # noqa: E402
import setup  # noqa: E402

if target_arg != "-":
    setup.phone_part = lambda c, target=Path(target_arg).resolve(): target
if patch.get("service_only"):
    _copied = setup.copied_files
    setup.copied_files = lambda: {k: v for k, v in _copied().items() if k.startswith("service/")}
for name, value in patch.get("lifecycle", {}).items():
    setattr(lifecycle, name, value)
T0 = time.monotonic()


def helper_start():
    """The shell line that starts the phone's helper: the helper announces the version of the copy that is current, and
    dials this box's service, or nothing when the test says the copy current now cannot be reached."""
    h = patch["helper"]
    current = Path(os.path.realpath(common.DATA / "current")).name
    port = 1 if current == h.get("bad_for") else h["port"]
    return (f"{sys.executable} -I {HERE / '_stand_helper.py'} launch {phone.PDIR} {port} {current} {h['proto']} "
            "</dev/null >/dev/null 2>&1")


if "helper" in patch:
    phone._start_line = helper_start

steps = {"n": 0}
kill_at = patch.get("kill_at")


def trace(label):
    steps["n"] += 1
    print(f"STEP {steps['n']} {label} {time.monotonic() - T0:.2f}", flush=True)
    if kill_at is not None and steps["n"] == kill_at:
        os.kill(os.getpid(), signal.SIGKILL)


placed.STEP = trace
if "enospc_at" in patch:                         # the disk is full at that step: the write fails with no space
    import errno

    def full(label, inner=trace):
        inner(label)
        if steps["n"] == patch["enospc_at"]:
            raise OSError(errno.ENOSPC, "No space left on device")
    placed.STEP = full
if "answers" in patch:                           # what the person types at each question, in order; None for no answer
    import uninstall
    answers = list(patch["answers"])

    def typed(question):                         # as the real question: printed, then the answer read
        print(question, flush=True)
        return answers.pop(0) if answers else None
    uninstall.ask = typed
sys.argv = [str(new / "service" / "pocketside"), command, *(["--yes"] if patch.get("yes") else [])]
runpy.run_path(str(new / "service" / "pocketside"), run_name="__main__")
