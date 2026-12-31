#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Each kind of placed.json: placed, placed again, changed by the person, taken back; folders that are removed only
when empty; trees; the places outside Pocketside's folders that are named; the home folder kept in the record; a
newer record; a hand-edited item; the running program's own entries. Each section starts from an empty home."""
import json
import os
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


def refused(fn, part):
    try:
        fn()
    except placed.Refused as e:
        return part in e.text, e.text
    return False, "no refusal"


def st(out):
    return [o["status"] for o in out]


# ---------- file: changed by the person is never written over, nor removed
section()
f = CONF / "settings.json"
S.check("file: placed", rec.place_file(f, b"{}\n") == "placed")
S.check("file: placed again says same", rec.place_file(f, b"{}\n") == "same")
S.check("file: check says same", rec.check(rec.items()[0]) == "same")
f.write_text("changed by the person")
ok, text = refused(lambda: rec.place_file(f, b"{}\n"), "changed after Pocketside placed it")
S.check("file: changed by the person is not written over, in a sentence", ok, text)
out = rec.take_back()
S.check("file: changed by the person is left and named, the file stays",
        "left" in st(out) and f.read_text() == "changed by the person", out)
S.check("file: a file left by the person comes off the list", not [i for i in rec.items() if i["kind"] == "file"])

# ---------- unit and link: the named places outside our folders
section()
unit = home / ".config/systemd/user/pocketside.service"
S.check("unit: placed", rec.place_file(unit, b"[Unit]\n", 0o644, kind="unit") == "placed")
bindir = home / ".local/bin"
link = bindir / "pocketside"
target = str(DATA / "current/service/pocketside")
S.check("link: placed", rec.place_link(link, target) == "placed" and os.readlink(link) == target)
S.check("link: placed again says same", rec.place_link(link, target) == "same")
wants = home / ".config/systemd/user/graphical-session.target.wants/pocketside.service"
S.check("link: the systemd wants link is a named place", rec.place_link(wants, target) == "placed")
ok, text = refused(lambda: rec.place_file(bindir / "other", b"x"), "does not write to")
S.check("outside: another file in the bin folder is refused in a sentence", ok, text)
ok, text = refused(lambda: rec.place_file(home / "notes.txt", b"x"), "does not write to")
S.check("outside: a file in the home folder is refused", ok, text)
ok, text = refused(lambda: rec.place_file(home / "Documents/x", b"x"), "does not write to")
S.check("outside: a file under Documents is refused", ok, text)
os.unlink(link)
os.symlink("/elsewhere", link)
ok, text = refused(lambda: rec.place_link(link, target), "was changed after")
S.check("link: a link of the person's in the way is not replaced", ok, text)
os.unlink(link)
out = rec.take_back()
S.check("link: taken back, the unit, the links and the folders made for them all gone",
        set(st(out)) == {"gone"} and not unit.exists() and not wants.exists() and not link.exists()
        and not (home / ".config/systemd").exists() and not (home / ".local/bin").exists(), out)

# ---------- folder: a top folder is never an item; an existing folder that is not ours is left alone
section()
ok, text = refused(lambda: rec.place_folder(STATE), "top folders")
S.check("folder: a top folder is never an item", ok, text)
ok, text = refused(lambda: rec.place_folder(home / "Documents"), "does not write to")
S.check("folder: a folder outside Pocketside's own is refused", ok, text)
held = CACHE / "held"
S.check("folder: placed", rec.place_folder(held) == "placed" and held.is_dir())
S.check("folder: placed again says same", rec.place_folder(held) == "same")
(held / "shared.jpg").write_bytes(b"photo")
out = rec.take_back()
S.check("folder: a folder with the person's file is kept and named, the file stays",
        "left" in st(out) and (held / "shared.jpg").exists() and held.is_dir(), out)
S.check("folder: a folder left stays on the list for the next run", any(i["kind"] == "folder" for i in rec.items()))
(held / "shared.jpg").unlink()
out = rec.take_back()
S.check("folder: once empty, the next run takes it back", "gone" in st(out) and not held.exists(), out)
section()
existing = CONF / "held-elsewhere"
existing.mkdir(parents=True)
ok, text = refused(lambda: rec.place_folder(existing), "did not put it there")
S.check("folder: an existing folder that is not an item is left alone", ok and existing.is_dir(), text)

# ---------- tree: the list of names is removed; a file the list does not name keeps its folder
section()
tree_dir = DATA / "versions/0.1.0"
names = {"service/x.py": b"print(1)\n", "service/y.txt": b"y", "setup/z.py": b"z"}
S.check("tree: placed", rec.place_tree(tree_dir, names) == "placed")
S.check("tree: placed again says same", rec.place_tree(tree_dir, names) == "same")
tree = [i for i in rec.items() if i["kind"] == "tree"][0]
S.check("tree: the item lists its names, folders with a /", tree["names"] == sorted(
    ["service/", "service/x.py", "service/y.txt", "setup/", "setup/z.py"]), tree.get("names"))
pyc = tree_dir / "service/__pycache__"
pyc.mkdir()
(pyc / "x.cpython-313.pyc").write_bytes(b"pyc")
(tree_dir / "service/keep.txt").write_text("the person's")
out = rec.take_back()
S.check("tree: the names and the __pycache__ go; the unlisted file stays and the folder is kept",
        (not (tree_dir / "setup/z.py").exists()) and (tree_dir / "service/keep.txt").exists() and not pyc.exists()
        and "left" in st(out), out)
(tree_dir / "service/keep.txt").unlink()
out = rec.take_back()
S.check("tree: the next run takes the empty folders back, the top folders too",
        not tree_dir.exists() and not (home / ".local/share/pocketside").exists() and rec.items() == [], out)
section()
try:
    rec.place_tree(DATA / "bad", {"../x": b"x"})
    S.check("tree: a name that climbs out is refused", False)
except ValueError as e:
    S.check("tree: a name that climbs out is refused, nothing made", "plain names" in str(e)
            and not (DATA / "bad").exists())

# ---------- made on the way: each folder made is an item, written before it is made
section()
deep = CONF / "a/b/c.txt"
S.check("made on the way: placed", rec.place_file(deep, b"deep") == "placed")
kinds = [i["kind"] for i in rec.items()]
S.check("made on the way: the folders are items, written before the file", kinds[-1] == "file"
        and kinds.count("folder") >= 2, kinds)
(CONF / "a/b/someone.txt").write_text("the person's")
out = rec.take_back()
S.check("made on the way: c.txt gone, b and a kept for the person's file",
        not deep.exists() and (CONF / "a/b/someone.txt").exists() and st(out).count("left") == 3, out)
(CONF / "a/b/someone.txt").unlink()
out = rec.take_back()
S.check("made on the way: b and a go once empty", not (CONF / "a").exists() and "gone" in st(out), out)

# ---------- the record keeps the home folder: another home changes nothing
section()
rec.place_file(CONF / "phone.json", b"{}\n")
data = json.loads(rec.path.read_text())
data["home"] = "/somewhere/else"
rec.path.write_text(json.dumps(data))
ok, text = refused(lambda: rec.take_back(), "another home folder")
S.check("home: a record from another home folder changes nothing", ok and (CONF / "phone.json").exists(), text)
data["home"] = own._home()
rec.path.write_text(json.dumps(data))
rec.take_back()
S.check("home: the same home takes back again", not (CONF / "phone.json").exists())

# ---------- a newer record is named as newer and kept
section()
rec.path.parent.mkdir(parents=True, exist_ok=True)
rec.path.write_text(json.dumps({"v": 2, "done": False, "items": []}))
ok, text = refused(lambda: rec.items(), "newer Pocketside")
S.check("newer: its own sentence, record kept", ok and rec.path.exists(), text)

# ---------- a hand-edited item cannot reach a file of the person's
section()
bashrc = home / ".bashrc"
bashrc.write_text("keep me\n")
mark = placed._sha(bashrc.read_bytes())
rec.path.parent.mkdir(parents=True, exist_ok=True)
data = {"v": 1, "done": False, "plugin": None, "home": own._home(), "tmp": [],
        "items": [{"n": 1, "kind": "file", "what": "~/.bashrc", "mark": mark, "had": True, "side": "computer"}]}
rec.path.write_text(json.dumps(data))
out = rec.take_back()
S.check("edited record: a file outside the closed list is not touched",
        bashrc.read_text() == "keep me\n" and st(out) == ["failed"], out)

# ---------- the running program's own entries go with their folder; a person's file in there stays
section()
held.mkdir(parents=True)
hexname = "0" * 32
(held / f"{hexname}.held").write_bytes(b"waiting")
(held / "index.json").write_text("{}")
(held / "photo.jpg").write_bytes(b"mine")
rec.add("folder", "~/.cache/pocketside/held", had=False)
out = rec.take_back()
S.check("table: the index goes; a waiting file (*.held) and the person's photo stay, with their folder",
        "left" in st(out) and not (held / "index.json").exists() and (held / f"{hexname}.held").exists()
        and (held / "photo.jpg").exists(), out)
(held / "photo.jpg").unlink()
(held / f"{hexname}.held").unlink()
out = rec.take_back()
S.check("table: the folder goes once the person's files are gone", st(out) == ["gone"] and not held.exists(), out)
(STATE / "events.log").write_text("the program's\n")
(STATE / "keep.txt").write_text("the person's\n")
rec.take_back()
S.check("table: the program's own file in a top folder is removed, the person's file stays",
        not (STATE / "events.log").exists() and (STATE / "keep.txt").exists())

S.finish()
