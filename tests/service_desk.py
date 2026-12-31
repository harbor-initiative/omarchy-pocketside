#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part of the service (service/desk.py) against a stand-in for `pocketside setup desktop --auto`: one run
at a time; a change during a run leads to exactly one more run after it; a failed run is one log line and one pop-up,
and that pop-up alone; the other switches start nothing; a run past its time limit is ended, with its processes, and
told as a failure; what a run printed for the person is one pop-up, cleaned, with the step's label taken off, and none
when it printed nothing; a run that writes more than 4 KB or closes its output early neither blocks nor hangs. The
stand-in only records each start and end, prints its folder's file "say", and waits or fails as the other files say.
Nothing here touches the desktop."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC / "service"))
import _lib as L  # noqa: E402
import common  # noqa: E402
import desk  # noqa: E402

BASE = Path(tempfile.mkdtemp(prefix="pk-service-desk-"))
APP = BASE / "app"                              # stands in for the service folder (common.APP)
CALLS = APP / "calls.log"
LOGGED = []                                     # what desk.py wrote to the events log
STAND_IN = '''#!/usr/bin/python3 -I
# Stand-in for `setup desktop --auto`: records its start and end, prints what the folder's file "say" holds, and waits or
# fails as the folder's other files say.
import os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))


def read(name, default):
    try:
        with open(os.path.join(here, name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def read_bytes(name):
    try:
        with open(os.path.join(here, name), "rb") as f:
            return f.read()
    except OSError:
        return b""


def record(text):
    with open(os.path.join(here, "calls.log"), "a", encoding="utf-8") as f:
        f.write(text + "\\n")


mode = read("mode", "ok")
record("start " + str(os.getpid()) + " " + " ".join(sys.argv[1:]))
sys.stdout.buffer.write(read_bytes("say"))
sys.stdout.flush()
if mode == "slow":
    grandchild = subprocess.Popen(["sleep", "60"])     # a process the run started: it must end with the run
    record("child " + str(grandchild.pid))
    time.sleep(60)
if mode == "closes":
    sys.stdout.close()                               # no more output; the run goes on for a moment
time.sleep(float(read("delay", "0")))
record("end " + str(os.getpid()))
sys.exit(1 if mode == "fail" else 0)
'''
LABEL_LINE = "Window and keys: These keys are already yours, so Pocketside leaves them alone: SUPER + CTRL + J."
SAID = "These keys are already yours, so Pocketside leaves them alone: SUPER + CTRL + J."


def log_stand_in(form, *values):
    """Replaces common.log: keeps the form and its values, as the events log would get them."""
    LOGGED.append((form, values))


common.log = log_stand_in


class Svc:
    """What the part calls on the service: a coroutine it starts as a task, and a pop-up it tells."""

    def __init__(self):
        self.tasks, self.told = [], []

    def spawn(self, coro):
        self.tasks.append(asyncio.ensure_future(coro))

    def tell(self, text, pressed=False):
        self.told.append((text, pressed))


async def settle(svc, limit=30):
    """Waits until every task the part started is done, or the limit (s) passes."""
    end = time.monotonic() + limit
    while any(not t.done() for t in svc.tasks) and time.monotonic() < end:
        await asyncio.sleep(0.05)


def fresh(mode, delay=0.0, say=b""):
    """A new stand-in folder with the given behaviour and output, and no log yet."""
    shutil.rmtree(APP, ignore_errors=True)
    APP.mkdir(parents=True)
    (APP / "pocketside").write_text(STAND_IN)
    (APP / "mode").write_text(mode)
    (APP / "delay").write_text(str(delay))
    (APP / "say").write_bytes(say)
    common.APP = APP
    LOGGED.clear()


def calls():
    return CALLS.read_text(encoding="utf-8").splitlines() if CALLS.exists() else []


def shape(lines):
    return [x.split()[0] for x in lines]


def alive(pid):
    """True while the process runs. One that has ended but is not yet reaped (a zombie) counts as ended."""
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii") as f:
            state = f.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")


async def one_change():
    fresh("ok", 0.2)
    svc = Svc()
    desk.Part(svc).option_changed("keys")
    await settle(svc)
    lines = calls()
    L.check("one change: one run starts and ends, with the setup desktop --auto arguments",
            shape(lines) == ["start", "end"] and lines[0].split()[2:] == ["setup", "desktop", "--auto"], lines)
    L.check("one change, a run that works and printed nothing: nothing is told and nothing is logged",
            svc.told == [] and LOGGED == [], (svc.told, LOGGED))


async def change_during_run():
    fresh("ok", 0.6)
    svc = Svc()
    part = desk.Part(svc)
    part.option_changed("keys")
    await asyncio.sleep(0.2)
    part.option_changed("dock")                 # while the first run is still going
    await settle(svc)
    L.check("a change during a run: exactly one more run, and only after the first has ended",
            shape(calls()) == ["start", "end", "start", "end"], calls())


async def changes_during_run():
    fresh("ok", 0.6)
    svc = Svc()
    part = desk.Part(svc)
    part.option_changed("keys")
    await asyncio.sleep(0.2)
    for name in ("keys", "dock", "keys"):       # three more changes while it runs: still one more run
        part.option_changed(name)
    await settle(svc)
    L.check("several changes during a run: still exactly one more run",
            shape(calls()) == ["start", "end", "start", "end"], calls())


async def failure():
    fresh("fail", 0.1)
    svc = Svc()
    desk.Part(svc).option_changed("keys")
    await settle(svc)
    L.check("a failed run: one line in the log, of the part's fault form",
            [form for form, _ in LOGGED] == ["part_fault"], LOGGED)
    L.check("a failed run: one pop-up, which answers the switch that was pressed",
            svc.told == [(desk.FAILED, True)], svc.told)


async def failure_alone():
    fresh("fail", 0.1, say=LABEL_LINE.encode() + b"\n")
    svc = Svc()
    desk.Part(svc).option_changed("keys")
    await settle(svc)
    L.check("a failed run that printed a sentence: the failure pop-up alone, the sentence is not shown",
            svc.told == [(desk.FAILED, True)], svc.told)


async def other_switches():
    fresh("ok", 0.0)
    svc = Svc()
    part = desk.Part(svc)
    for name in ("screen", "bar", "keyboard"):
        part.option_changed(name)
    await asyncio.sleep(0.5)
    L.check("other switches start nothing: no run, no task, and the part is idle",
            calls() == [] and svc.tasks == [] and not part.running and svc.told == [], (calls(), svc.told))


async def time_limit():
    fresh("slow")
    svc = Svc()
    old = desk.LIMIT
    desk.LIMIT = 2
    try:
        started = time.monotonic()
        desk.Part(svc).option_changed("keys")
        await settle(svc, 20)
        took = time.monotonic() - started
    finally:
        desk.LIMIT = old
    lines = calls()
    pid = int(lines[0].split()[1]) if lines else 0
    child = next((int(x.split()[1]) for x in lines if x.startswith("child ")), 0)
    L.check("time limit: the run is ended at the limit, not waited out", shape(lines) == ["start", "child"]
            and took < 10, (lines, round(took, 2)))
    L.check("time limit: the run's process is gone", pid > 0 and not alive(pid), pid)
    end = time.monotonic() + 3          # the orphan is reaped by its new parent, which may take a moment
    while child and alive(child) and time.monotonic() < end:
        await asyncio.sleep(0.05)
    L.check("time limit: a process the run started is gone too, not left running", child > 0 and not alive(child),
            child)
    L.check("time limit: a run that did not finish is one log line and one pop-up",
            [form for form, _ in LOGGED] == ["part_fault"] and svc.told == [(desk.FAILED, True)],
            (LOGGED, svc.told))


async def said_as_one_pop_up():
    fresh("ok", 0.0, say=(LABEL_LINE + "\nWindow and keys: Hyprland is not answering here.\n").encode())
    svc = Svc()
    desk.Part(svc).option_changed("keys")
    await settle(svc)
    want = SAID + " Hyprland is not answering here."
    L.check("what the run printed: one pop-up with both lines, the label taken off, shown as a pop-up that answers",
            svc.told == [(want, True)], svc.told)


async def said_is_cleaned():
    fresh("ok", 0.0, say="Window and keys: Dock \x1b[31mred\u202e back\n".encode())
    svc = Svc()
    desk.Part(svc).option_changed("keys")
    await settle(svc)
    text = svc.told[0][0] if len(svc.told) == 1 else ""
    L.check("what the run printed is cleaned as foreign text: no control character, no direction override",
            "\x1b" not in text and "\u202e" not in text and "red" in text and "Window and keys" not in text,
            svc.told)


async def big_output():
    fresh("ok", 0.0, say=b"a" * 20000 + b"\nWindow and keys: LATE LINE\n")
    svc = Svc()
    started = time.monotonic()
    desk.Part(svc).option_changed("keys")
    await settle(svc, 20)
    took = time.monotonic() - started
    text = svc.told[0][0] if len(svc.told) == 1 else ""
    L.check("a run that writes more than 4 KB: it ends at once, one pop-up of at most 4 KB, the rest dropped",
            shape(calls()) == ["start", "end"] and took < 10 and 0 < len(text.encode()) <= desk.CHARS
            and "LATE" not in text, (round(took, 2), len(text), len(svc.told)))


async def closes_early():
    fresh("closes", 0.3, say=LABEL_LINE.encode() + b"\n")
    svc = Svc()
    started = time.monotonic()
    desk.Part(svc).option_changed("keys")
    await settle(svc, 20)
    took = time.monotonic() - started
    L.check("a run that closes its output early: the run ends on time, and what it printed is one pop-up",
            shape(calls()) == ["start", "end"] and took < 10 and svc.told == [(SAID, True)],
            (round(took, 2), svc.told))


async def main():
    await one_change()
    await change_during_run()
    await changes_during_run()
    await failure()
    await failure_alone()
    await other_switches()
    await time_limit()
    await said_as_one_pop_up()
    await said_is_cleaned()
    await big_output()
    await closes_early()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        shutil.rmtree(BASE, ignore_errors=True)
    L.finish()
