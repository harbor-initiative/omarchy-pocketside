#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""XDG folders outside the home folder. The data folder is named by XDG_DATA_HOME, an absolute path outside home; when
that base folder is not there yet, setup makes it, records it as a folder of ours, and a walk takes it back only when
it is empty. A base folder that was there before is not an item and is left alone. Nothing above the base is made:
a base whose own parent is missing is refused."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
OUTSIDE = box.root / "elsewhere" / "share"           # absolute, outside the home folder, not made yet
os.environ["XDG_DATA_HOME"] = str(OUTSIDE)
SETUP = HERE.parent / "setup"
sys.path.insert(0, str(SETUP))
import own  # noqa: E402
import placed  # noqa: E402

DATA = OUTSIDE / "pocketside"
rec = placed.Record()


def section():
    global rec
    box.reset()
    rec = placed.Record()


def st(out):
    return [o["status"] for o in out]


def placed_or_text(fn):
    try:
        return fn()
    except placed.Refused as e:
        return "refused: " + e.text


section()
(box.root / "elsewhere").mkdir(exist_ok=True)     # the base's parent is there; setup makes the base only
S.check("xdg outside: the data folder's base is the folder XDG_DATA_HOME names",
        os.path.dirname(own._roots()["DATA"]) == os.path.realpath(OUTSIDE))
got = placed_or_text(lambda: rec.place_file(DATA / "versions/0.1.0/service/x.py", b"print(1)\n"))
S.check("xdg outside: a file in the data folder is placed, and the missing base folder is made",
        got == "placed" and OUTSIDE.is_dir(), got)
S.check("xdg outside: the base is recorded as a folder of ours, under its absolute name",
        str(OUTSIDE) in [i["what"] for i in rec.items() if i["kind"] == "folder"],
        [i["what"] for i in rec.items()])
out = rec.take_back()
rec.drop_record()
S.check("xdg outside: the walk takes the file and the base back, the base being empty",
        set(st(out)) == {"gone"} and not OUTSIDE.exists() and not rec.path.exists(), out)

section()
OUTSIDE.mkdir(parents=True)
(OUTSIDE / "person.txt").write_text("the person's\n")
placed_or_text(lambda: rec.place_file(DATA / "settings.json", b"{}\n"))
S.check("xdg outside: a base that was there before is not recorded as an item",
        str(OUTSIDE) not in [i["what"] for i in rec.items()], [i["what"] for i in rec.items()])
out = rec.take_back()
kept = rec.drop_record()
S.check("xdg outside: the walk leaves the base with the person's file in it, and names nothing of theirs as ours",
        OUTSIDE.is_dir() and (OUTSIDE / "person.txt").exists() and not (DATA / "settings.json").exists()
        and not rec.path.exists(), (out, kept))

# a base whose own parent is missing is refused, in a process of its own (the environment is read once)
PROBE = """
import os, sys
sys.path.insert(0, {setup!r})
import placed
try:
    placed.Record().place_file({data!r}, b"{{}}\\n")
    print("placed")
except placed.Refused as e:
    print("refused", e.text)
"""
missing = box.root / "nowhere" / "elsewhere" / "share"
env = dict(os.environ, XDG_DATA_HOME=str(missing))
res = subprocess.run([sys.executable, "-I", "-c", PROBE.format(setup=str(SETUP), data=str(missing / "pocketside/settings.json"))],
                     capture_output=True, text=True, env=env, timeout=120, cwd=str(box.root))
S.check("xdg outside: a base whose own parent is missing is refused, and nothing above it is made",
        res.stdout.startswith("refused") and "does not write to" in res.stdout and not (box.root / "nowhere").exists(),
        res.stdout[:160] + res.stderr[-160:])
S.finish()
