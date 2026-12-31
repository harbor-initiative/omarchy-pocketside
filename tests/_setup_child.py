#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Runs setup from a copy of the repository, as a child process of a test:
  _setup_child.py SRC STEP KILL_AT [auto] [killstep=NAME] [intstep=NAME] [intat=N] [preset=phone-pairing]
STEP is empty for all steps. KILL_AT > 0 sends this process SIGKILL at that change on disk; intat=N sends SIGINT
(Ctrl+C) at that change, intstep=NAME at the start of that step. placed.STEP is the hook that setup's record calls
before each change. preset=phone-pairing writes that item to the record before the run. The pairing page wait is
shortened to PK_TEST_PAGE_WAIT and PK_TEST_PAGE_LOOK seconds. The number of changes is written to standard error.
A run stopped by Ctrl+C exits with 130, as the command does."""
import os
import signal
import sys

src, step, kill_at = sys.argv[1], sys.argv[2] or None, int(sys.argv[3])
flags = set(sys.argv[4:])


def option(name):
    return next((f.split("=", 1)[1] for f in flags if f.startswith(name + "=")), None)


kill_step = option("killstep")
int_step = option("intstep")
int_at = int(option("intat") or 0)
preset = option("preset")
sys.path[0:0] = [os.path.join(src, "service"), os.path.join(src, "setup")]
import placed  # noqa: E402

count = [0]


def hook(label):
    count[0] += 1
    if kill_at and count[0] == kill_at:
        sys.stdout.flush()
        os.kill(os.getpid(), signal.SIGKILL)
    if int_at and count[0] == int_at:
        os.kill(os.getpid(), signal.SIGINT)


placed.STEP = hook
import pair  # noqa: E402
import setup  # noqa: E402

pair.PAGE_WAIT = float(os.environ.get("PK_TEST_PAGE_WAIT", pair.PAGE_WAIT))
pair.PAGE_LOOK = float(os.environ.get("PK_TEST_PAGE_LOOK", pair.PAGE_LOOK))

if preset == "phone-pairing":
    placed.Record().add("phone-pairing", "this computer", side="phone", had=False)
    count[0] = 0


def traced(name, fn):
    def run_step(c):
        sys.stderr.write(f"step={name} changes={count[0]}\n")
        sys.stderr.flush()
        if kill_step == name:
            os.kill(os.getpid(), signal.SIGKILL)
        if int_step == name:
            os.kill(os.getpid(), signal.SIGINT)
        return fn(c)
    return run_step


setup.STEPS = tuple((n, label, traced(n, fn)) for n, label, fn in setup.STEPS)
code = setup.run(step=step, auto="auto" in flags)
print(f"code={code or ''}", flush=True)                  # the code as setup's own command prints it
print(f"changes={count[0]}", file=sys.stderr)
sys.exit(130 if code == "interrupted" else (1 if code else 0))
