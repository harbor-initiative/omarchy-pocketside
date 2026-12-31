#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A home with 30 of the person's own entries in and around Pocketside's folders (names like ours, a link, a hard link,
empty folders, near misses), before setup. Pocketside is installed through placed.py, its service runs, the phone
stand is paired and has the app and the helper. Then `pocketside uninstall --yes` runs as the front end does. Afterwards
every person entry must be the same as before (type, mode, size, hash, times, link target, hard-link count, extended
attributes); nothing may appear; what goes is Pocketside's own, and folders go only when they are empty. The phone stand
must show the app, the battery exemption, the helper and the phone folder as the closed list says; nothing printed may
contain the phone's serial or this computer's key."""
import hashlib
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _stand as S  # noqa: E402

box = W.world()
W.heavy()
home = Path(os.environ["HOME"])
FAILED = []
KEY_BODY = W.TEST_PUB.split()[0]


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot(root):
    """Every entry under `root` as a comparable record. Links are not followed; a link is compared by its target."""
    out = {}
    for dp, dns, fns in os.walk(root, followlinks=False):
        for n in dns + fns:
            p = os.path.join(dp, n)
            st = os.lstat(p)
            rel = os.path.relpath(p, root)
            try:
                xattrs = sorted((k, os.getxattr(p, k, follow_symlinks=False))
                                for k in os.listxattr(p, follow_symlinks=False))
            except OSError:
                xattrs = []
            if stat.S_ISLNK(st.st_mode):
                rec = ("link", os.readlink(p), xattrs)
            elif stat.S_ISDIR(st.st_mode):
                rec = ("dir", stat.S_IMODE(st.st_mode), st.st_mtime_ns, xattrs)
            else:
                rec = ("file", stat.S_IMODE(st.st_mode), st.st_size, st.st_mtime_ns, st.st_nlink, digest(p), xattrs)
            out[rel] = rec
    return out


def plant_person():
    """The person's entries: in and around Pocketside's folders, with names close to ours. Returns how many."""
    names = ["Documents/letter.txt", "Documents/plan.md", "Documents/budget.csv", "Documents/notes/todo.txt",
             ".config/pocketside/notes.txt", ".config/pocketside/settings.json.bak",
             ".local/share/pocketside/report.pdf", ".local/share/pocketside/my-folder/inner.txt",
             ".local/state/pocketside/keep.log", ".cache/pocketside/keep.txt",
             "Pictures/From phone/photo-01.jpg", "Pictures/From phone/photo-02.jpg",
             "Pictures/From phone/photo-03.jpg", "Pictures/From phone/photo-04.jpg",
             "Pictures/From phone/photo-05.jpg", "Downloads/From phone/doc-01.pdf",
             "Downloads/From phone/doc-02.pdf", "Downloads/From phone/doc-03.pdf",
             "Documents/draft-1.md", "Documents/draft-2.md", ".config/pocketside/readme.txt",
             ".local/state/pocketside/diary.txt", "Downloads/notes-from-phone.txt",
             # near misses of Pocketside's partial transfers: they are the person's and stay
             "Downloads/From phone/.pocketside-xyz.part",
             "Downloads/From phone/pocketside-" + "a" * 32 + ".part",
             "Downloads/From phone/.pocketside-" + "b" * 31 + ".part"]
    for rel in names:
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"mine: {rel}\n")
    os.link(home / "Downloads/From phone/doc-01.pdf", home / "Downloads/From phone/doc-01-again.pdf")
    os.symlink(str(home / "Pictures/From phone/photo-01.jpg"), home / ".config/pocketside/link-to-photo")
    (home / ".local/bin").mkdir(parents=True, exist_ok=True)     # a real home has it before Pocketside comes
    (home / "Documents/empty-one").mkdir()
    (home / ".config/pocketside/empty-two").mkdir()
    return len(names) + 4        # the names, the hard link, the link, the two empty folders


def run_front_end(*args):
    """`pocketside ARGS`: the front end of this copy, run in its own process as the command runs it."""
    return subprocess.run([sys.executable, "-I", str(W.REPO / "service" / "pocketside"), *args],
                          capture_output=True, text=True, env=os.environ.copy(), stdin=subprocess.DEVNULL, timeout=300)


# --- the person's home, then Pocketside installed beside it
count = plant_person()
baseline = snapshot(home)
check("the person's home has 30 entries of its own before setup", count == 30, count)
src = W.make_copy(box.root / "copy-installed")
W.install_copy(src, "0.1.0")
adb_dir = W.config() / "adb/.android"
adb_dir.mkdir(parents=True, exist_ok=True)
HEAD, TAIL = "-----BEGIN " + "PRIV" + "ATE KEY-----", "-----END " + "PRIV" + "ATE KEY-----"     # a made-up key
(adb_dir / "adbkey").write_text(f"{HEAD}\nW8TEST\n{TAIL}\n")
PUB = f"{KEY_BODY} pocketside@test"
(adb_dir / "adbkey.pub").write_text(PUB + "\n")
W.systemctl(box, "start", W.UNIT)
W.fake_phone(box, pub_line=PUB)
phone_before = box.phone_state()
installed = snapshot(home)
end = time.monotonic() + 20
while W.service_state().get("version") != "0.1.0" and time.monotonic() < end:
    time.sleep(0.2)
running = W.service_state().get("version")
check("the installed copy's service runs before uninstall", running == "0.1.0", running)
# an interrupted transfer, made once the service has done its own sweep of the folders at start: only uninstall may
# take it away now
(home / "Downloads/From phone" / (".pocketside-" + "c" * 32 + ".part")).write_bytes(b"partial")

# --- uninstall, as the person runs it
done = run_front_end("uninstall", "--yes")
output = done.stdout + done.stderr
lines = [x for x in done.stdout.splitlines() if x.strip()]
active = subprocess.run([str(box.bin / "systemctl"), "--user", "is-active", W.UNIT], capture_output=True,
                        text=True, timeout=60).returncode
check("the service is stopped after uninstall", active != 0, active)
check("the front end ends with 0 when everything went", done.returncode == 0, f"{done.returncode}: {output[-300:]}")
check("nothing printed names the phone's serial", S.SERIAL not in output)
check("nothing printed carries this computer's key", KEY_BODY not in output)
check("the uninstall says first what goes and what stays", bool(lines) and lines[0].startswith("Uninstall takes away"),
      lines[0][:60] if lines else "no output")
check("the last line is the command that removes the plugin",
      bool(lines) and lines[-1] == "To remove the plugin itself, run: omarchy plugin remove harbor-initiative.pocketside",
      lines[-1][:100] if lines else "no output")

# --- the home afterwards
after = snapshot(home)
changed, dir_changed = [], []
for k, rec in baseline.items():
    if k not in after:
        changed.append(("gone", k))
    elif rec[0] == "dir":
        # a folder that lost one of ours may have a new time; its mode and attributes must stay
        if after[k][1] != rec[1] or after[k][3] != rec[3]:
            dir_changed.append((k, oct(rec[1]), oct(after[k][1])))
    elif after[k] != rec:
        changed.append(("changed", k))
check("every person file and link is the same as before (type, mode, size, hash, times, target, links, attributes)",
      not changed, changed[:5])
check("the person's folders keep their modes and attributes (times may change where an entry came or went)",
      not dir_changed, dir_changed[:5])
added = [k for k in after if k not in baseline]
# the plugin's folder stays by design until `omarchy plugin remove`, with the two folders above it that omarchy keeps
plugin_rel = os.path.relpath(W.plugin_dir(), home)
kept_by_design = {plugin_rel, os.path.dirname(plugin_rel), os.path.dirname(os.path.dirname(plugin_rel))}


def is_kept(k):
    return any(k == x or k.startswith(x + os.sep) for x in kept_by_design)


added = [k for k in added if not is_kept(k)]
odd = [k for k in added if not any(b.startswith(k + os.sep) for b in baseline)]
check("nothing appears that the person did not have (a folder is allowed only above one of their entries)",
      not odd, odd[:5])
gone_ours = sorted(set(installed) - set(after) - set(baseline))
still_ours = [k for k in added if not any(b.startswith(k + os.sep) for b in baseline)]
check("every entry Pocketside made is gone (only folders that hold a person entry may stay)", not still_ours,
      still_ours[:5])
check("the partial transfer Pocketside made is gone; the three near misses stay",
      not (home / "Downloads/From phone" / (".pocketside-" + "c" * 32 + ".part")).exists() and
      (home / "Downloads/From phone/.pocketside-xyz.part").is_file() and
      (home / ("Downloads/From phone/pocketside-" + "a" * 32 + ".part")).is_file() and
      (home / ("Downloads/From phone/.pocketside-" + "b" * 31 + ".part")).is_file())
check("the person's photos and documents are where they were",
      (home / "Pictures/From phone/photo-01.jpg").is_file() and (home / "Downloads/From phone/doc-01.pdf").is_file())
check("the person's own file inside our config folder stays, and the folder stays with it",
      (home / ".config/pocketside/notes.txt").is_file() and (home / ".config/pocketside").is_dir())
check("the person's empty folders stay", (home / "Documents/empty-one").is_dir() and
      (home / ".config/pocketside/empty-two").is_dir())
check("the command link, the unit and the installed copy are gone",
      not os.path.lexists(W.command_path()) and not os.path.lexists(W.unit_path()) and
      not os.path.lexists(W.data() / "current"))
check("the adb key Pocketside made is gone", not os.path.lexists(adb_dir / "adbkey"))

# --- the phone afterwards
phone_after = box.phone_state()
check("the app is removed from the phone", phone_after.get("installed") in (None, ""), phone_after.get("installed"))
check("the battery exemption is gone from the phone",
      not any(W.PKG in str(x) for x in phone_after.get("whitelist", [])), phone_after.get("whitelist"))
check("this computer is off the phone's paired list",
      not any(KEY_BODY in str(x) for x in phone_after.get("paired", [])), phone_after.get("paired"))
folder = box.stand / "files"
check("the phone's Pocketside folder is gone", not folder.exists() or not any(folder.iterdir()),
      sorted(os.listdir(folder)) if folder.exists() else "")
check("the phone's other settings are as before", {k: v for k, v in phone_after.items()
                                                     if k not in ("installed", "whitelist", "paired", "connected")}
      == {k: v for k, v in phone_before.items() if k not in ("installed", "whitelist", "paired", "connected")},
      "compared without the closed list's fields")

print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
