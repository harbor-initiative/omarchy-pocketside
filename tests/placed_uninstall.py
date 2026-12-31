#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A home with 30 of the person's own entries in and around Pocketside's folders: names like ours, a link into another
folder, a hard link, empty folders. 25 exist before setup; 5 are added after setup inside the folders setup made.
Setup places, a simulated run writes what the program writes, and uninstall takes back. Each person entry must come
back identical to its own baseline (before setup, or before uninstall); every entry that is new afterwards must be the
record, or a folder that holds one of the person's entries; the directories whose times moved must have lost or gained
an entry. Then a child process is stopped with SIGKILL at every step of placing and of taking back, each followed by a
second run, and each result must equal the result of a run that was not stopped."""
import hashlib
import os
import re
import signal
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

CHILD = sys.argv[1:2] == ["--child"]
if not CHILD:
    box = S.Box()
sys.path.insert(0, str(HERE.parent / "setup"))
import placed  # noqa: E402

home = Path(os.environ["HOME"])
CONF = home / ".config/pocketside"
CACHE = home / ".cache/pocketside"
STATE = home / ".local/state/pocketside"
DATA = home / ".local/share/pocketside"
BIN = home / ".local/bin"
UNIT = home / ".config/systemd/user/pocketside.service"
HYPR = home / ".local/state/omarchy/toggles/hypr/pocketside.lua"
TARGET = str(DATA / "current/service/pocketside")
HEX = "ab" * 16
MTIME = 1_700_000_000

# (relative path, kind, body, mode): the person's entries that exist before setup (25)
BEFORE = [
    ("notes/todo.txt", "file", b"todo\n", 0o644),
    ("Pictures/p1.jpg", "file", b"\xff\xd8 photo one", 0o640),
    (".config/other-app/settings.json", "file", b'{"x": 1}\n', 0o644),
    (".config/pocketside-notes.txt", "file", b"my notes\n", 0o644),
    (".config/pocketside.bak/inside.txt", "file", b"bak\n", 0o644),
    (".local/state/pocketside-old/log.txt", "file", b"old\n", 0o644),
    (".cache/other/cache.bin", "file", b"\x00cache", 0o644),
    (".local/share/pocketside-archive/readme.txt", "file", b"archive\n", 0o644),
    (".local/bin/mytool", "file", b"#!/bin/sh\necho mine\n", 0o755),
    (".local/bin/pocketside-helper", "file", b"helper\n", 0o755),
    (".config/systemd/user/other.service", "file", b"[Unit]\n", 0o644),
    (".config/systemd/user/pocketside.service.d/override.conf", "file", b"[Service]\n", 0o644),
    (".local/state/omarchy/toggles/hypr/other.lua", "file", b"-- other\n", 0o644),
    ("Documents/empty-dir", "dir", None, 0o755),
    (".config/pocketside/settings.json.bak", "file", b'{"old": true}\n', 0o600),
    (".config/pocketside/phone.json.bak", "file", b"{}\n", 0o600),
    (".config/pocketside/computer.key.old", "file", b"old key\n", 0o600),
    (".config/pocketside/link-to-notes", "link", "../../notes/todo.txt", None),
    (".config/pocketside/hard.txt", "hard", "notes/todo.txt", None),
    (".config/pocketside/emptydir", "dir", None, 0o755),
    (".cache/pocketside/index.json.old", "file", b"{}", 0o600),
    (".local/state/pocketside/events.log.bak", "file", b"log\n", 0o600),
    (".local/state/pocketside/held-notes.txt", "file", b"held notes\n", 0o600),
    (".local/share/pocketside/README.txt", "file", b"kept by hand\n", 0o644),
    (".config/omarchy/plugins/harbor-initiative.pocketside/readme.txt", "file", b"plugin notes\n", 0o644),
]
# added by the person after setup, inside the folders setup made (5)
AFTER = [
    (".config/pocketside/adb/notes.txt", "file", b"my adb notes\n", 0o644),
    (".config/pocketside/adb/empty", "dir", None, 0o755),
    (".cache/pocketside/held/photo.jpg", "file", b"\xff\xd8 held photo", 0o600),
    (".cache/pocketside/held/hard.jpg", "hard", "Pictures/p1.jpg", None),
    (".local/share/pocketside/versions/0.1.0/service/keep.txt", "file", b"the person's\n", 0o644),
]
assert len(BEFORE) + len(AFTER) == 30


def make(entries):
    """Build the person's entries; every file gets a fixed mtime, so that a change of content or time shows."""
    for i, (rel, kind, body, mode) in enumerate(entries):
        p = home / rel
        if kind == "dir":
            p.mkdir(parents=True, exist_ok=True)
            os.chmod(p, mode)
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        if kind == "link":
            os.symlink(body, p)
            continue
        if kind == "hard":
            os.link(home / body, p)
            continue
        p.write_bytes(body)
        os.chmod(p, mode)
        os.utime(p, ns=(MTIME * 10**9 + i, MTIME * 10**9 + i), follow_symlinks=False)
    for rel in ("notes/todo.txt", "Pictures/p1.jpg"):
        if (home / rel).exists():
            try:
                os.setxattr(home / rel, "user.note", b"kept")
            except OSError:
                pass


def fresh():
    """An empty home, then the 25 entries that exist before setup."""
    if not CHILD:
        box.reset()
    make(BEFORE)


def view(root):
    """Every entry under `root`: kind, body (sha of a file, target of a link), mode, times, size, inode, links, xattrs."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            p = os.path.join(dirpath, name)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                kind, body = "link", os.readlink(p)
            elif stat.S_ISDIR(st.st_mode):
                kind, body = "dir", None
            else:
                kind, body = "file", hashlib.sha256(Path(p).read_bytes()).hexdigest()
            xattr = {}
            try:
                for n in os.listxattr(p, follow_symlinks=False):
                    xattr[n] = os.getxattr(p, n, follow_symlinks=False)
            except OSError:
                pass
            out[os.path.relpath(p, root)] = dict(kind=kind, body=body, mode=stat.S_IMODE(st.st_mode),
                                                 mtime=st.st_mtime_ns, size=st.st_size, ino=st.st_ino,
                                                 nlink=st.st_nlink, xattr=xattr)
    return out


def content(v):
    """What a second run must reproduce: names, kinds, contents, modes, extended attributes."""
    return {k: (a["kind"], a["body"], a["mode"], sorted(a["xattr"].items())) for k, a in v.items()}


def same(a, b):
    if a["kind"] == "dir":
        return a["kind"] == b["kind"] and a["mode"] == b["mode"] and a["xattr"] == b["xattr"]
    return all(a[k] == b[k] for k in ("kind", "body", "mode", "mtime", "size", "ino", "nlink", "xattr"))


def setup_ops(rec):
    rec.place_file(CONF / "settings.json", b'{"v": 1}\n')
    rec.place_file(CONF / "phone.json", b"{}\n")
    rec.place_folder(CONF / "adb")
    rec.place_file(CONF / "link/computer.key", b"key\n", 0o600)
    rec.place_folder(CACHE / "held")
    rec.place_file(STATE / "screen.json", b'{"sound": true}\n')
    rec.place_tree(DATA / "versions/0.1.0", {"service/a.py": b"a = 1\n", "setup/b.txt": b"b\n"})
    rec.place_link(BIN / "pocketside", TARGET)
    rec.place_file(UNIT, b"[Unit]\n", 0o644, kind="unit")
    rec.place_file(HYPR, b"-- rules\n", 0o644)


def after_setup_ops():
    """What the program writes while it runs, what adb writes under the config's adb folder, and what the person adds
    inside the folders setup made."""
    (STATE / "events.log").write_text("started\n")
    (CACHE / "held" / f"{HEX}.held").write_bytes(b"waiting")
    (CACHE / "held" / "index.json").write_text("{}")
    (CONF / "adb/.android").mkdir(parents=True, exist_ok=True)
    (CONF / "adb/.android/adbkey").write_text("key\n")
    (CONF / "adb/.android/adbkey.pub").write_text("pub\n")
    pyc = DATA / "versions/0.1.0/service/__pycache__"
    pyc.mkdir(exist_ok=True)
    (pyc / "a.cpython-313.pyc").write_bytes(b"pyc")
    make(AFTER)


def uninstall_ops(rec):
    rec.take_back()
    try:
        rec.drop_record()
    except placed.Refused:
        pass


def count_steps(fn):
    n = [0]
    placed.STEP = lambda label: n.__setitem__(0, n[0] + 1)
    try:
        fn()
    finally:
        placed.STEP = None
    return n[0]


def kill_at(k, fn):
    n = [0]

    def hook(label):
        n[0] += 1
        if n[0] == k:
            os.kill(os.getpid(), signal.SIGKILL)
    placed.STEP = hook
    fn()


if CHILD:
    # the child stops itself with SIGKILL at step k of setup or of uninstall; it does not return
    mode, k = sys.argv[2], int(sys.argv[3])
    rec = placed.Record()
    kill_at(k, (lambda: setup_ops(rec)) if mode == "setup" else (lambda: uninstall_ops(rec)))
    sys.exit(0)


def child(mode, k):
    return subprocess.run([sys.executable, "-I", __file__, "--child", mode, str(k)], env=dict(os.environ),
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          timeout=60).returncode


# ---------- a folder of ours that already holds the person's file: setup names it and changes nothing there
if not CHILD:
    box.reset()
    make([(".config/pocketside/adb/notes.txt", "file", b"my adb notes\n", 0o644)])
    notes_before = (CONF / "adb/notes.txt").read_bytes()
    try:
        setup_ops(placed.Record())
        refusal = ""
    except placed.Refused as e:
        refusal = e.text
    S.check("setup: an adb folder that holds the person's file is named and refused, the file is unchanged",
            "did not put it there" in refusal and (CONF / "adb/notes.txt").read_bytes() == notes_before, refusal)

# ---------- one hostile run: setup, the program, the person's additions, uninstall
fresh()
before = view(home)
rec = placed.Record()
setup_ops(rec)
after_setup_view = view(home)
S.check("setup: the person's entries before setup are unchanged by setup",
        all(same(before[r], after_setup_view[r]) for r in (x[0] for x in BEFORE)),
        [r for r in (x[0] for x in BEFORE) if not same(before[r], after_setup_view[r])][:4])
after_setup_ops()
before_uninstall = view(home)
S.check("person's additions after setup are there before uninstall",
        all(r in before_uninstall for r in (x[0] for x in AFTER)))
uninstall_ops(rec)
after = view(home)

PERSON_BEFORE = [x[0] for x in BEFORE]
PERSON_AFTER = [x[0] for x in AFTER]
ALL_PERSON = PERSON_BEFORE + PERSON_AFTER
identical_before = [r for r in PERSON_BEFORE if r in after and same(before_uninstall[r], after[r])]
identical_after = [r for r in PERSON_AFTER if r in after and same(before_uninstall[r], after[r])]
identical = len(identical_before) + len(identical_after)
diffs = [r for r in PERSON_BEFORE if r not in identical_before] + [r for r in PERSON_AFTER if r not in identical_after]
S.check(f"uninstall: the person's entries identical to their baseline (mode, times, contents, links, extended "
        f"attributes, inode and link count): {identical} of {len(ALL_PERSON)}", identical == len(ALL_PERSON),
        diffs[:5])

record_files = {os.path.relpath(rec.path, home), os.path.relpath(rec.path.with_name("placed.json.lock"), home)}
survivors = set(ALL_PERSON)
allowed_new = set(record_files)
for rel in survivors:
    parts = Path(rel).parts
    for i in range(1, len(parts) + 1):
        allowed_new.add(str(Path(*parts[:i])))
new_left = sorted(set(after) - set(before_uninstall) - allowed_new)
S.check("uninstall: nothing new is left, except the record and folders that hold the person's entries",
        not new_left, new_left[:6])
# what setup and the program made: not the person's own entries, the ones before setup or the ones added after it
ours_created = {r for r in set(before_uninstall) | set(after_setup_view)
                if r not in before and r not in PERSON_AFTER}
ours_gone = sorted(r for r in ours_created if r not in after)
ours_kept = sorted(r for r in ours_created if r in after)
# a waiting file in held/ is the person's: uninstall asks for it (save or drop), and the sweep never takes it.
# This computer's adb key goes only with the phone's step (when the phone has forgotten it), never with the walk.
WAITING = re.compile(r"\.cache/pocketside/held/[0-9a-f]{32}\.held|\.config/pocketside/adb(/\.android(/adbkey(\.pub)?)?)?")
S.check("uninstall: every entry setup or the program made is gone, except folders that hold the person's entries, "
        "waiting files in held/ and this computer's adb key",
        all(r in allowed_new or WAITING.fullmatch(r) for r in ours_kept),
        [r for r in ours_kept if r not in allowed_new and not WAITING.fullmatch(r)][:6])
S.check("uninstall: the walk leaves this computer's adb key (the phone's step removes it)",
        os.path.exists(CONF / "adb/.android/adbkey") and os.path.exists(CONF / "adb/.android/adbkey.pub"))
def listing(v, rel):
    return {k for k in v if os.path.dirname(k) == rel}


moved = []
for rel in sorted(set(before) & set(after)):
    if before[rel]["kind"] == "dir" and before[rel]["mtime"] != after[rel]["mtime"]:
        # a folder's time moves when an entry is added or removed in it, at any point of the run
        if all(listing(v, rel) == listing(before, rel) for v in (after_setup_view, before_uninstall, after)):
            moved.append(rel)
S.check("uninstall: a folder whose time moved had an entry added or removed in it during the run",
        not moved, moved[:5])
S.check("uninstall: the record stays, with the entries that are left named in it",
        rec.path.exists() and len(rec.items()) > 0, [i["what"] for i in rec.items()][:5])
dirs_moved = sum(1 for rel in set(before) & set(after) if before[rel]["kind"] == "dir"
                 and before[rel]["mtime"] != after[rel]["mtime"])
print(f"numbers: person 30, identical {identical}; created by setup and the program {len(ours_created)}, removed "
      f"{len(ours_gone)}, kept because they hold the person's entries {len(ours_kept)}; new entries not allowed "
      f"{len(new_left)}; folders whose times moved {dirs_moved}, all with an entry removed or added")

# ---------- a stop with SIGKILL at each step of placing and of taking back, each followed by a second run
fresh()
placing = count_steps(lambda: setup_ops(placed.Record()))
fresh()
rec = placed.Record()
setup_ops(rec)
after_setup_ops()
reference_setup = content(view(home))
fresh()
rec = placed.Record()
setup_ops(rec)
after_setup_ops()
uninstall_steps = count_steps(lambda: uninstall_ops(rec))
fresh()
rec = placed.Record()
setup_ops(rec)
after_setup_ops()
uninstall_ops(placed.Record())
reference_uninstall = content(view(home))

bad = []
for k in range(1, placing + 1):
    fresh()
    code = child("setup", k)
    if code != -signal.SIGKILL:
        bad.append(f"placing {k}: the child was not stopped (code {code})")
    rec = placed.Record()
    setup_ops(rec)
    after_setup_ops()
    if content(view(home)) != reference_setup:
        bad.append(f"placing {k}: after the second run the result differs")
S.check(f"placing: SIGKILL at each of the {placing} steps, each followed by a second run: same result",
        not bad, bad[:4])

bad = []
for k in range(1, uninstall_steps + 1):
    fresh()
    rec = placed.Record()
    setup_ops(rec)
    after_setup_ops()
    code = child("uninstall", k)
    if code != -signal.SIGKILL:
        bad.append(f"taking back {k}: the child was not stopped (code {code})")
    uninstall_ops(placed.Record())
    if content(view(home)) != reference_uninstall:
        bad.append(f"taking back {k}: after the second run the result differs")
S.check(f"taking back: SIGKILL at each of the {uninstall_steps} steps, each followed by a second run: same result",
        not bad, bad[:4])
S.finish()
