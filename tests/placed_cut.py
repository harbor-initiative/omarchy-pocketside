#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A tree is placed one file at a time under a temporary name, then renamed. A cut write is a SIGKILL in a child, at
each step of the placement and after the last one. Then a second run places the tree again without a refusal, with
the right bytes and no temporary name left; and a walk without a second run takes the tree back, the temporary names
it left included, which are never reported as the person's own. A tree file that is really different is still refused,
and its sentence names the way out. Each section starts from an empty home."""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
SETUP = HERE.parent / "setup"
sys.path.insert(0, str(SETUP))
import placed  # noqa: E402

TREE = box.home / ".local/share/pocketside/versions/0.1.0"
FILES = {"service/x.py": b"print(1)\n" * 40, "service/y.txt": b"y\n", "setup/z.py": b"z\n"}

# Every call that writes to disk counts as one step: the open, the write, the fsync, the rename, the folder's own
# fsync, the mkdir, the chmod and the unlink. A kill is sent before the call that is the cut.
WATCH = ("open", "write", "fsync", "replace", "rename", "mkdir", "chmod", "unlink")
CHILD = """
import json, os, signal, sys
sys.path.insert(0, {setup!r})
import placed
args = json.loads(sys.argv[1])
count = [0]
WATCH = {watch!r}
def hook(frame, event, arg):
    if event == "c_call" and getattr(arg, "__name__", "") in WATCH:
        count[0] += 1
        if args["cut"] is not None and count[0] == args["cut"]:
            os.kill(os.getpid(), signal.SIGKILL)
placed.default_path()                    # loads common.py now, so that its import is not one of the counted steps
sys.setprofile(hook)
placed.Record().place_tree({tree!r}, {{k: v.encode("latin-1") for k, v in args["files"].items()}})
sys.setprofile(None)
print("COUNT", count[0], file=sys.stderr, flush=True)
os.kill(os.getpid(), signal.SIGKILL)     # reached only with no cut: a cut after the last step
"""


def child(cut):
    """Place the tree in a child that is killed at step `cut` (or after the last step when `cut` is past the end).
    Returns the exit code and, when the child got to its end, the number of steps it counted."""
    payload = json.dumps({"cut": cut, "files": {k: v.decode("latin-1") for k, v in FILES.items()}})
    code = CHILD.format(setup=str(SETUP), tree=str(TREE), watch=WATCH)
    res = subprocess.run([sys.executable, "-I", "-c", code, payload],
                         capture_output=True, text=True, timeout=120, cwd=str(box.root))
    counted_in_child = int(res.stderr.split()[-1]) if res.stderr.startswith("COUNT") else None
    return res.returncode, counted_in_child


def temp_names(folder):
    return [n for _, _, names in os.walk(folder) for n in names if n.endswith(".tmp")]


def refused(fn, part):
    try:
        fn()
    except placed.Refused as e:
        return part in e.text, e.text
    return False, "no refusal"


# ---------- how many steps a placement has
box.reset()
counted = [0]


def count(frame, event, arg):
    if event == "c_call" and getattr(arg, "__name__", "") in WATCH:
        counted[0] += 1


placed.default_path()                    # the same warm-up as in the child: common.py is loaded before counting
sys.setprofile(count)
placed.Record().place_tree(TREE, FILES)
sys.setprofile(None)
total = counted[0]
box.reset()
code, in_child = child(None)
S.check("cut: the steps counted here are the steps of a child that is not cut, so each cut point is a real one",
        code == -signal.SIGKILL and in_child == total, (total, in_child))
box.reset()

# ---------- a cut at every step, and after the last one
bad_second, bad_walk = [], []
for cut in range(1, total + 2):
    box.reset()
    code, _ = child(cut)
    if code != -signal.SIGKILL:
        bad_second.append((cut, "child not killed", code))
        continue
    rec = placed.Record()
    try:
        result = rec.place_tree(TREE, FILES)
    except placed.Refused as e:
        bad_second.append((cut, "refused", e.text[:80]))
        continue
    right = all((TREE / name).read_bytes() == data for name, data in FILES.items())
    if result not in ("placed", "same") or not right or temp_names(TREE):
        bad_second.append((cut, result, right, temp_names(TREE)))
    out = rec.take_back()
    if not all(o["status"] == "gone" for o in out) or TREE.exists():
        bad_second.append((cut, "walk after the second run", [o["status"] for o in out]))

    box.reset()
    code, _ = child(cut)
    rec = placed.Record()
    out = rec.take_back()
    statuses = [o["status"] for o in out]
    if statuses and any(s != "gone" for s in statuses) or TREE.exists() or temp_names(TREE):
        bad_walk.append((cut, statuses, temp_names(TREE)))
S.check(f"cut: after a kill at each of the {total + 1} points, a second run places the tree again, with the right "
        "bytes and no refusal, and no temporary name is left", not bad_second, bad_second[:4])
S.check("cut: after a kill at each point, a walk takes the tree back and reports nothing as the person's own",
        not bad_walk, bad_walk[:4])

# ---------- a tree file that is really different is refused, and the sentence names the way out
box.reset()
rec = placed.Record()
rec.place_tree(TREE, FILES)
(TREE / "service/y.txt").write_bytes(b"the person's\n")
ok, text = refused(lambda: rec.place_tree(TREE, FILES), "pocketside uninstall")
S.check("tree: a changed file is refused, and the sentence names `pocketside uninstall`, then setup",
        ok and "set Pocketside up again" in text and (TREE / "service/y.txt").read_bytes() == b"the person's\n", text)
box.reset()
rec = placed.Record()
rec.place_tree(TREE, FILES)
(TREE / "service/x.py").write_bytes(FILES["service/x.py"][:10])
ok, text = refused(lambda: rec.place_tree(TREE, FILES), "pocketside uninstall")
S.check("tree: a file cut short, as an older write could leave it, is refused the same way", ok, text)

# ---------- the tree and its top folder are gone, the item stays in the record: placing again makes them
import shutil  # noqa: E402

box.reset()
rec = placed.Record()
PHONE = box.home / ".local/share/pocketside/phone/0.1.0"
rec.place_tree(PHONE, FILES)
shutil.rmtree(PHONE.parent)
try:
    result = rec.place_tree(PHONE, FILES)
except placed.Refused as e:
    result = "refused: " + e.text
right = all((PHONE / name).read_bytes() == data for name, data in FILES.items())
S.check("tree: after the whole phone folder is deleted, placing the tree again makes it with the right bytes",
        result in ("placed", "same") and right, result)
out = rec.take_back()
S.check("tree: and a walk then takes the re-placed tree back",
        all(o["status"] == "gone" for o in out) and not (box.home / ".local/share/pocketside").exists(),
        out)
S.finish()
