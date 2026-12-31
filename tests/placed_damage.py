#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A damaged record is named and nothing is changed; the run lock refuses a second run at once; the record's own lock
waits and then says busy; temporary files that a crash left are removed by the next run."""
import contextlib
import fcntl
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import own  # noqa: E402
import placed  # noqa: E402

home = box.home
CONF = home / ".config/pocketside"
rec = placed.Record()


def refused(fn, part):
    try:
        fn()
    except placed.Refused as e:
        return part in e.text, e.text
    return False, "no refusal"


def damaged_with(raw):
    box.reset()
    rec.path.parent.mkdir(parents=True, exist_ok=True)
    rec.path.write_bytes(raw)
    (CONF / "phone.json").parent.mkdir(parents=True, exist_ok=True)
    (CONF / "phone.json").write_text("kept\n")
    ok, text = refused(lambda: rec.take_back(), "damaged")
    return ok and (CONF / "phone.json").read_text() == "kept\n" and rec.path.read_bytes() == raw, text


for name, raw in (("not json", b"{ nope"), ("not an object", b"[1,2]"),
                  ("a bad mark", b'{"v":1,"done":false,"plugin":null,"home":null,"tmp":[],"items":[{"n":1,'
                                 b'"kind":"file","what":"~/x","mark":"zz","had":null,"side":"computer"}]}'),
                  ("a duplicate number", b'{"v":1,"done":false,"plugin":null,"home":null,"tmp":[],"items":['
                                         b'{"n":1,"kind":"file","what":"~/x","mark":null,"had":null,"side":"computer"},'
                                         b'{"n":1,"kind":"file","what":"~/y","mark":null,"had":null,"side":"computer"}]}'),
                  ("a name that is not a list", b'{"v":1,"done":false,"plugin":null,"home":null,"tmp":"x","items":[]}')):
    ok, text = damaged_with(raw)
    S.check(f"damaged ({name}): named, nothing changed, the record kept", ok, text)

# ---------- a record that names a temporary file outside our places changes nothing
for label, tmp_path in (
        ("outside our places", None),
        ("not a temporary name in our folder", "~/.config/pocketside/phone.json")):
    box.reset()
    victim = box.root / "victim.txt"
    if tmp_path is None:
        victim = box.root / ".victim.txt.0123456789ab.tmp"
        victim.write_text("keep\n")
        tmp_path = str(victim)
    else:
        victim = home / ".config/pocketside/phone.json"
        victim.parent.mkdir(parents=True, exist_ok=True)
        victim.write_text("keep\n")
    raw = json.dumps({"v": 1, "done": False, "plugin": None, "home": own._home(),
                      "tmp": [tmp_path], "items": []}).encode()
    rec.path.parent.mkdir(parents=True, exist_ok=True)
    rec.path.write_bytes(raw)
    ok, text = refused(lambda: rec.items(), "damaged")
    S.check(f"damaged ({label}): refused, nothing removed and the named file survives",
            ok and victim.read_text() == "keep\n" and rec.path.read_bytes() == raw, text)

# ---------- the run lock: a second run is refused at once, not after a wait
box.reset()
run = Path(own._common().RUN)
run.mkdir(parents=True, exist_ok=True)
holder = os.open(run / "setup.lock", os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
start = time.monotonic()
ok, text = refused(lambda: placed.setup_lock().__enter__(), "already running")
S.check("run lock: a second run is refused in a sentence", ok, text)
S.check("run lock: refused at once", time.monotonic() - start < 1.0, round(time.monotonic() - start, 3))
os.close(holder)
with placed.setup_lock():
    S.check("run lock: taken when free", True)
    placed.remove_run_lock()
S.check("run lock: the lock file is removed by remove_run_lock", not (run / "setup.lock").exists())

# ---------- the record's own lock: waits, then says busy
box.reset()
rec.path.parent.mkdir(parents=True, exist_ok=True)
hold = os.open(rec.path.with_name("placed.json.lock"), os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(hold, fcntl.LOCK_EX | fcntl.LOCK_NB)
slow = placed.Record(wait=0.4)
start = time.monotonic()
ok, text = refused(lambda: slow.items(), "still changing the list")
S.check("record lock: waits for its wait, then says busy", ok and 0.3 <= time.monotonic() - start < 5, text)
os.close(hold)
S.check("record lock: after the other run ends, the list is read", slow.items() == [])

# ---------- a temporary file a crash left: the next run removes it, and the list no longer names it
box.reset()
CONF.mkdir(parents=True, exist_ok=True)
copy_of_person = CONF / ".phone.json.0123456789ab.tmp"
copy_of_person.write_text("a copy of the person's file")
rec.path.parent.mkdir(parents=True, exist_ok=True)
rec.path.write_text(json.dumps({"v": 1, "done": False, "plugin": None, "home": own._home(),
                                "tmp": ["~/.config/pocketside/.phone.json.0123456789ab.tmp"], "items": []}))
rec.items()
S.check("crash: the temporary copy the list named is removed by the next run", not copy_of_person.exists())
S.check("crash: the list no longer names it", json.loads(rec.path.read_text())["tmp"] == [])
(rec.path.parent / ".placed.json.tmp").write_text("a half-written list")
rec.items()
S.check("crash: a half-written record is removed by the next run",
        not (rec.path.parent / ".placed.json.tmp").exists())

# the new record is synced to the disk before it replaces the old one, so a crash leaves one whole record
box.reset()
synced = []
real_fsync = os.fsync


def watch_fsync(fd):
    with contextlib.suppress(OSError):
        synced.append(os.readlink(f"/proc/self/fd/{fd}"))
    return real_fsync(fd)


os.fsync = watch_fsync
try:
    placed.Record().set_plugin("example")
finally:
    os.fsync = real_fsync
S.check("record: its new copy is synced before it replaces the old one",
        any(Path(p).name == ".placed.json.tmp" for p in synced), synced)

S.finish()
