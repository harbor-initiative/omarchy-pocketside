#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stop at each step of a run that places five kinds of thing, and of a run that takes them back: the second run
ends in the same state as a run that was not stopped, and nothing of the stopped run stays. The stop is an exception
raised by the step hook (placed.STEP); the real kill with SIGKILL is in placed_uninstall."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import placed  # noqa: E402

home = box.home
CONF = home / ".config/pocketside"
DATA = home / ".local/share/pocketside"
BIN = home / ".local/bin"
UNIT = home / ".config/systemd/user/pocketside.service"
TARGET = str(DATA / "current/service/pocketside")


class Crash(BaseException):
    """Stands for the stop: raised at one step, it skips every handler that is not a finally."""


def ops(r):
    r.place_file(CONF / "settings.json", b"{}\n")
    r.place_folder(CONF / "adb")
    r.place_tree(DATA / "versions/0.1.0", {"service/a.py": b"a = 1\n", "setup/b.txt": b"b"})
    r.place_link(BIN / "pocketside", TARGET)
    r.place_file(UNIT, b"[Unit]\n", 0o644, kind="unit")


def snapshot():
    out = {}
    for dirpath, dirnames, filenames in os.walk(home):
        for name in dirnames + filenames:
            p = os.path.join(dirpath, name)
            rel = os.path.relpath(p, home)
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p))
            elif os.path.isdir(p):
                out[rel] = ("dir",)
            else:
                out[rel] = ("file", Path(p).read_bytes())
    return out


def count_steps(fn):
    n = [0]

    def hook(label):
        n[0] += 1
    placed.STEP = hook
    try:
        fn()
    finally:
        placed.STEP = None
    return n[0]


def stopped_at(k, fn):
    n = [0]

    def hook(label):
        n[0] += 1
        if n[0] == k:
            raise Crash(label)
    placed.STEP = hook
    try:
        fn()
        return False
    except Crash:
        return True
    finally:
        placed.STEP = None


# reference: a run that is not stopped, then the taking back that is not stopped
box.reset()
rec = placed.Record()
ops(rec)
reference = snapshot()
box.reset()
placing_steps = count_steps(lambda: ops(placed.Record()))
S.check("placing: the reference run places five kinds", len(reference) >= 10, len(reference))

# a stop at each step of placing: the second run ends in the reference state, with no temporary file
for k in range(1, placing_steps + 1):
    box.reset()
    rec = placed.Record()
    stopped = stopped_at(k, lambda: ops(rec))
    ops(placed.Record())
    after = snapshot()
    tmp_left = [p for p in after if p.rsplit("/", 1)[-1].endswith(".tmp")]
    S.check(f"placing stop {k}/{placing_steps}: the second run ends in the same state, nothing temporary left",
            stopped and after == reference and not tmp_left, sorted(set(after) ^ set(reference))[:4])

# a stop at each step of taking back: the second take-back leaves no file of ours
box.reset()
ops(placed.Record())
taking = count_steps(lambda: placed.Record().take_back())
for k in range(1, taking + 1):
    box.reset()
    rec = placed.Record()
    ops(rec)
    stopped = stopped_at(k, lambda: rec.take_back())
    placed.Record().take_back()
    placed.Record().drop_record()
    files = [p for p, v in snapshot().items() if v[0] != "dir"]
    S.check(f"taking back stop {k}/{taking}: the second run leaves no file of ours",
            stopped and files == [] and placed.Record().items() == [], files[:4])

S.finish()
