#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The checks that must stand before anything is replaced or removed in placed.py and own.py: a file that the record
does not list as ours, or that the person changed, is never replaced (also when it changes between the read and the
replace); a changed file of a tree is refused, not kept; a top folder is never an item, neither when it is placed nor
when a record names it. Each section starts from an empty home."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
sys.path.insert(0, str(HERE.parent / "setup"))
import own  # noqa: E402
import placed  # noqa: E402

home = box.home
CONF = home / ".config/pocketside"
TREE = home / ".local/share/pocketside/versions/0.1.0"
rec = placed.Record()


def section():
    global rec
    box.reset()
    rec = placed.Record()


def refused(fn, part):
    try:
        fn()
    except placed.Refused as e:
        return part in e.text, e.text
    return False, "no refusal"


# ---------- the record is checked before a file is replaced
section()
f = CONF / "settings.json"
rec.place_file(f, b"{}\n")
f.write_bytes(b"the person's own\n")
ok, text = refused(lambda: rec.place_file(f, b'{"x": 1}\n'), "was changed after Pocketside placed it")
S.check("replace: a file the person changed, and the record lists as ours, is refused and kept",
        ok and f.read_bytes() == b"the person's own\n", text)

section()
by_hand = CONF / "by-hand.json"
by_hand.parent.mkdir(parents=True)
by_hand.write_bytes(b"not ours\n")
ok, text = refused(lambda: rec.place_file(by_hand, b"{}\n"), "did not put it there")
S.check("replace: a file that is not on the record is refused and kept, whatever it holds",
        ok and by_hand.read_bytes() == b"not ours\n", text)

section()
g = CONF / "settings.json"
rec.place_file(g, b"{}\n")                # ours and unchanged when the next placement reads it
hooked = []


def change_while_writing(label):
    if label == "check" and not hooked:
        hooked.append(label)
        g.write_bytes(b"changed in between\n")


placed.STEP = change_while_writing
ok, text = refused(lambda: rec.place_file(g, b'{"x": 2}\n'), "changed while Pocketside was writing")
placed.STEP = None
S.check("replace: a file changed between the read and the replace is not replaced",
        ok and g.read_bytes() == b"changed in between\n" and not any(
            n.endswith(".tmp") for n in os.listdir(CONF)), text)

# ---------- a changed file of a tree is refused, not kept
section()
files = {"service/x.py": b"print(1)\n", "service/y.txt": b"y\n"}
rec.place_tree(TREE, files)
(TREE / "service/y.txt").write_bytes(b"the person's\n")
ok, text = refused(lambda: rec.place_tree(TREE, files), "pocketside uninstall")
S.check("tree: a changed file of the tree is refused with the way out named, and kept as it is",
        ok and (TREE / "service/y.txt").read_bytes() == b"the person's\n", text)

# ---------- a top folder is never an item
section()
CONF.mkdir(parents=True)
S.check("top folder: the own rule refuses a top folder as an item, wherever it is",
        not own._allowed_folder(own._roots()["CONFIG"]) and not own._allowed_folder(str(home)), own._roots()["CONFIG"])
ok, text = refused(lambda: rec.place_folder(CONF), "top folders")
S.check("top folder: placing one as a folder is refused, and it stays as it was",
        ok and CONF.is_dir(), text)
section()
CONF.mkdir(parents=True)
listed = {"v": 1, "done": True, "plugin": None, "home": own._home(), "tmp": [], "modes": {}, "items": [
    {"n": 1, "kind": "folder", "what": "~/.config/pocketside", "had": False, "side": "computer"}]}
rec.path.parent.mkdir(parents=True, exist_ok=True)
rec.path.write_text(json.dumps(listed))
out = placed.Record().take_back()
S.check("top folder: a record that names one is not removed; the item is refused",
        CONF.is_dir() and [o["status"] for o in out] == ["failed"], out)
S.finish()
