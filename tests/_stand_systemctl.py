#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for `systemctl --user` for the pocketside unit. start and restart run the service of the copy that the
data folder's `current` names, as the unit does, with the test's patches (tests/_stand_service.py); stop ends it and
removes its state file, as ExecStopPost does. is-active says whether it runs. The other verbs succeed and are
written to calls.log. A verb named in the file RUN/stand-fail makes systemctl fail, and a start is refused while the
file RUN/stand-no-start exists, as a unit that crashes at once would be. RUN/stand-fail-once makes the next call of
the verbs it names fail, once. The service is started with the flags of the ExecStart line of the unit that is installed
(read from $HOME/.config/systemd/user), so that the stand-in and the unit cannot drift apart."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RUN = Path(os.environ["XDG_RUNTIME_DIR"]) / "pocketside"
DATA = Path(os.environ["XDG_DATA_HOME"]) / "pocketside"
PIDFILE = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-service.pid"
HERE = Path(__file__).resolve().parent


def log(args):
    with open(Path(os.environ["FAKE_DIR"]) / "systemctl.log", "a") as f:
        f.write(json.dumps(args) + "\n")


def alive():
    try:
        pid = int(PIDFILE.read_text())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def stop():
    pid = alive()
    if pid:
        os.killpg(pid, signal.SIGTERM)
        end = time.monotonic() + 10
        while alive() and time.monotonic() < end:
            time.sleep(0.1)
        if alive():
            os.killpg(pid, signal.SIGKILL)
    PIDFILE.unlink(missing_ok=True)
    (RUN / "state.json").unlink(missing_ok=True)
    return 0


def unit_flags():
    """The interpreter flags that the installed unit's ExecStart gives before the script: the words between the
    interpreter and the first word that is not a flag. The unit's own default is -B -I."""
    unit = Path(os.environ["HOME"]) / ".config/systemd/user/pocketside.service"
    try:
        line = next(x for x in unit.read_text().splitlines() if x.startswith("ExecStart="))
    except (OSError, StopIteration):
        return ["-B", "-I"]
    words = line.split("=", 1)[1].split()[1:]
    flags = [w for w in words if w.startswith("-")]
    return flags or ["-B", "-I"]


def start():
    if (Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-no-start").exists():
        return 1
    service = DATA / "current" / "service" / "pocketside"
    if not service.exists():
        return 1
    stop()
    flags = unit_flags()
    proc = subprocess.Popen([sys.executable, *flags, str(HERE / "_stand_service.py"), str(service)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=open(Path(os.environ["FAKE_DIR"]) / "service.err", "a"), start_new_session=True)
    PIDFILE.write_text(str(proc.pid))
    return 0


def main(args):
    args = [a for a in args if a != "--user"]
    log(args)
    verb = args[0] if args else ""
    fail = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-fail"
    if fail.exists() and verb in fail.read_text().split():
        return 1
    once = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-fail-once"     # the next call of the verb fails, then the file goes
    if once.exists() and verb in once.read_text().split():
        once.unlink()
        return 1
    if verb == "start" or verb == "restart":
        code = stop() if verb == "restart" else 0
        return code or start()
    if verb == "stop":
        return stop()
    if verb == "is-active":
        return 0 if alive() else 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
