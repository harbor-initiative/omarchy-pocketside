#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Folders of a tree and the folders that were there before setup. A tree's folder goes after the __pycache__ of
its own files: a __pycache__ that holds only .pyc files goes first, in every folder of the tree; one that holds
anything else stays, and is named. A folder that was there before setup is set to 0700 when something of ours goes
into it, its old mode is kept in the record, and drop_record puts the mode back when the folder stays. A record made
before `modes` existed is still read. Each section starts from an empty home."""
import json
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import own  # noqa: E402
import placed  # noqa: E402

home = box.home
CONF = home / ".config/pocketside"
STATE = home / ".local/state/pocketside"
CACHE = home / ".cache/pocketside"
DATA = home / ".local/share/pocketside"
rec = placed.Record()


def section():
    global rec
    box.reset()
    rec = placed.Record()


def st(out):
    return [o["status"] for o in out]


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def saved_modes():
    return json.loads(rec.path.read_text())["modes"]


# ---------- a tree: each folder's __pycache__ goes first, deepest folder first, then the folder itself
section()
tree_dir = DATA / "versions/0.1.0"
S.check("tree: placed", rec.place_tree(tree_dir, {"service/x.py": b"print(1)\n", "data/readme.txt": b"d\n"}) == "placed")
(tree_dir / "service/__pycache__").mkdir()
(tree_dir / "service/__pycache__/x.cpython-313.pyc").write_bytes(b"pyc")
(tree_dir / "data/__pycache__").mkdir()          # a folder of the tree without any .py name
(tree_dir / "data/__pycache__/d.cpython-313.pyc").write_bytes(b"pyc")
out = rec.take_back()
S.check("tree: the __pycache__ of every folder goes first, and the folders with the tree's files go too",
        not tree_dir.exists() and set(st(out)) == {"gone"} and rec.items() == [], out)

section()
tree_dir = DATA / "versions/0.1.0"
S.check("tree: placed", rec.place_tree(tree_dir, {"service/x.py": b"print(1)\n"}) == "placed")
(tree_dir / "service/__pycache__").mkdir()
(tree_dir / "service/__pycache__/x.cpython-313.pyc").write_bytes(b"pyc")
(tree_dir / "service/__pycache__/notes.txt").write_text("the person's\n")
out = rec.take_back()
text = " ".join(o["text"] for o in out)
S.check("tree: a __pycache__ that holds something else stays with its file, the tree stays listed, and it is named",
        "failed" not in st(out) and "left" in st(out) and (tree_dir / "service/__pycache__/notes.txt").exists()
        and not (tree_dir / "service/x.py").exists() and "__pycache__" in text, out)

# ---------- folders that were there before setup: 0700 while ours is in them, the old mode back when they stay
section()
CONF.mkdir(parents=True)
os.chmod(CONF, 0o755)
(CONF / "notes.txt").write_text("the person's\n")
CACHE.mkdir(parents=True)
os.chmod(CACHE, 0o755)
(CACHE / "keep.txt").write_text("the person's\n")
S.check("modes: placed a file in the folder that was there before", rec.place_file(CONF / "settings.json", b"{}\n")
        == "placed")
S.check("modes: that folder is 0700 now, and so is the one nothing of ours went into yet",
        mode(CONF) == 0o700 and mode(CACHE) == 0o700, (oct(mode(CONF)), oct(mode(CACHE))))
S.check("modes: the old modes are in the record", saved_modes().get("~/.config/pocketside") == 0o755
        and saved_modes().get("~/.cache/pocketside") == 0o755, saved_modes())
out = rec.take_back()
kept = rec.drop_record()
S.check("modes: the file of ours is gone, and the folders stay with the person's files",
        st(out) == ["gone"] and not (CONF / "settings.json").exists() and (CONF / "notes.txt").exists()
        and (CACHE / "keep.txt").exists(), out)
S.check("modes: the record is dropped, and the folders that stay have their old mode back",
        not rec.path.exists() and mode(CONF) == 0o755 and mode(CACHE) == 0o755 and sorted(kept) == ["CACHE", "CONFIG"],
        (oct(mode(CONF)), oct(mode(CACHE)), kept))

# ---------- a record made before `modes` existed is still read and taken back
section()
CONF.mkdir(parents=True)
(CONF / "old.json").write_bytes(b"x")
rec.path.parent.mkdir(parents=True, exist_ok=True)
rec.path.write_text(json.dumps({"v": 1, "done": True, "plugin": None, "home": own._home(), "tmp": [], "items": [
    {"n": 1, "kind": "file", "what": "~/.config/pocketside/old.json", "mark": placed._sha(b"x"), "had": False,
     "side": "computer"}]}))
old = placed.Record()
S.check("modes: a record without `modes` is read", [i["what"] for i in old.items()] == ["~/.config/pocketside/old.json"])
out = old.take_back()
S.check("modes: its item is taken back", st(out) == ["gone"] and not (CONF / "old.json").exists(), out)
old.drop_record()
S.check("modes: and its record is dropped", not rec.path.exists())
S.finish()
