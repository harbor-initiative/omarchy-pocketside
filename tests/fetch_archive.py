#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What is unpacked from the phone part's archive: only the names it may hold, no folders, links, encrypted entries,
duplicates or big files; SHA256SUMS checked last; a broken unpack leaves nothing; a damaged copy is named and not
overwritten."""
import errno
import hashlib
import os
import shutil
import stat
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import fetch  # noqa: E402
import own  # noqa: E402
import placed  # noqa: E402

VERSION = "0.1.0"
rel = {"version": VERSION, "file": f"pocketside-phone-{VERSION}.zip", "url": "https://192.0.2.20/x.zip",
       "sha256": "0" * 64, "bytes": 1}
GOOD = {"bridge.dex": b"dex\n" * 40, "LICENSE": b"licence text\n", "app-unsigned.apk": b"apk\n" * 30,
        "option-lock.dex": b"option\n"}
work = box.root / "archives"
work.mkdir()
_fresh = [0]


def fresh_data():
    """A data folder that no earlier unpack has used, so a refusal is never hidden by an earlier good copy."""
    _fresh[0] += 1
    return box.root / f"data{_fresh[0]}"


def unpack(archive, data=None):
    return fetch.unpack(archive, rel, data or fresh_data())


def refused(archive, text, label):
    data = fresh_data()
    try:
        fetch.unpack(archive, rel, data)
    except fetch.Refused as e:
        S.check(label, e.text == text, e.text[:60])
    else:
        S.check(label, False, "no refusal")
    phone = data / "phone"
    left = [p.name for p in phone.iterdir()] if phone.exists() else []
    S.check(f"{label} (nothing left behind)", left == [], left)


# the good one, first
good = S.make_archive(work / "good.zip", GOOD)
data = fresh_data()
folder = unpack(good, data)
S.check("good: unpacked into the version's folder", folder == data / "phone" / VERSION and
        sorted(p.name for p in folder.iterdir()) == sorted([*GOOD, "SHA256SUMS"]), sorted(p.name for p in folder.iterdir()))
S.check("good: the unpacked bytes are the ones the archive holds",
        (folder / "bridge.dex").read_bytes() == GOOD["bridge.dex"])
S.check("good: unpacked again, the same folder is used and nothing new is written",
        unpack(good, data) == folder)
S.check("good: no temporary folder is left", not any(p.name.startswith(".") for p in (data / "phone").iterdir()))

# names: only the known ones; no paths
for n, bad_name in enumerate(("../escape.dex", "sub/bridge.dex", "bridge.dex.exe", "Bridge.dex", "option-x.dex")):
    files = dict(GOOD)
    files[bad_name] = b"x"
    archive = S.make_archive(work / f"names{n}.zip", files)
    refused(archive, fetch.ODD_ENTRY, f"names: {bad_name!r} is not expected, so refused")
S.check("names: no file was written outside the folder", not (box.root / "escape.dex").exists()
        and not any(box.root.glob("data*/escape.dex")))

# a symbolic link entry: its name is used by no other entry, so only the link check can refuse it
path = work / "link.zip"
sums_all = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in GOOD.items())
with zipfile.ZipFile(path, "w") as zf:
    for name, body in GOOD.items():
        if name != "LICENSE":
            zf.writestr(name, body)
    zf.writestr("SHA256SUMS", sums_all)
    info = zipfile.ZipInfo("LICENSE")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    zf.writestr(info, b"/etc/passwd")
refused(path, fetch.ODD_ENTRY, "a link entry is refused")

# a folder entry
path = work / "dir.zip"
with zipfile.ZipFile(path, "w") as zf:
    for name, body in GOOD.items():
        zf.writestr(name, body)
    zf.writestr("docs/", b"")
refused(path, fetch.ODD_ENTRY, "a folder entry is refused")

# encrypted entries
path = S.make_archive(work / "enc.zip", GOOD)
S.set_flag(path, 0x1)
refused(path, fetch.ODD_ENTRY, "an encrypted entry is refused")

# the same name twice
path = work / "dup.zip"
with zipfile.ZipFile(path, "w") as zf:
    for name, body in GOOD.items():
        zf.writestr(name, body)
    zf.writestr("LICENSE", b"again")
refused(path, fetch.ODD_ENTRY, "the same name twice is refused")

# required files
no_license = {k: v for k, v in GOOD.items() if k != "LICENSE"}
refused(S.make_archive(work / "nolic.zip", no_license), fetch.MISSING, "a missing licence is named as missing")
refused(S.make_archive(work / "nosums.zip", GOOD, sums=False), fetch.MISSING, "a missing SHA256SUMS is named as missing")

# SHA256SUMS: every other file and only those, in sha256sum form, with the right hash
sums = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in GOOD.items())
refused(S.make_archive(work / "wrong-hash.zip", GOOD, sums=sums.replace(
    hashlib.sha256(GOOD["bridge.dex"]).hexdigest(), "f" * 64)), fetch.SUMS_BAD, "a wrong hash in SHA256SUMS is refused")
refused(S.make_archive(work / "extra.zip", {**GOOD, "option-extra.dex": b"e"}, sums=sums),
        fetch.SUMS_BAD, "a file SHA256SUMS does not list is refused")
refused(S.make_archive(work / "listed-missing.zip", GOOD, sums=sums + f"{'a' * 64}  option-gone.dex\n"),
        fetch.SUMS_BAD, "a file SHA256SUMS lists but the archive lacks is refused")
refused(S.make_archive(work / "one-space.zip", GOOD, sums=sums.replace("  ", " ")),
        fetch.SUMS_BAD, "SHA256SUMS in another layout is refused")
refused(S.make_archive(work / "upper.zip", GOOD, sums=sums.upper()),
        fetch.SUMS_BAD, "SHA256SUMS in upper-case hashes is refused")

# not a zip at all
path = work / "notzip.zip"
path.write_bytes(b"this is not a zip file\n")
refused(path, fetch.NOT_ZIP, "a file that is not a zip is refused")

# size limits (lowered for the test; the real limits are in fetch.py)
old_file, old_total = fetch.MAX_FILE, fetch.MAX_TOTAL
try:
    fetch.MAX_FILE = 100
    refused(S.make_archive(work / "big-file.zip", {**GOOD, "option-big.dex": b"x" * 101}),
            fetch.ODD_ENTRY, "a file over the size limit is refused")
    fetch.MAX_FILE = old_file
    fetch.MAX_TOTAL = 200
    refused(S.make_archive(work / "big-total.zip", GOOD), fetch.ODD_ENTRY,
            "files that add up to more than the total limit are refused")
finally:
    fetch.MAX_FILE, fetch.MAX_TOTAL = old_file, old_total

# a copy already on this computer: used when it checks, named and kept when it does not
damaged_data = fresh_data()
folder = unpack(good, damaged_data)
(folder / "bridge.dex").write_bytes(b"changed on this computer")
try:
    unpack(good, damaged_data)
    S.check("damaged copy: refused", False)
except fetch.Refused as e:
    S.check("damaged copy: refused with the sentence that says where to move it",
            e.text == fetch.DAMAGED_COPY.format(VERSION), e.text[:60])
S.check("damaged copy: the damaged file was not overwritten",
        (folder / "bridge.dex").read_bytes() == b"changed on this computer")
S.check("damaged copy: the verified check reports it", fetch.verified(folder, rel) is False)

# a folder not named by its version is not taken as this version
S.check("verified: a folder under another name is not taken", fetch.verified(data / "phone" / "9.9.9", rel) is False)
S.check("verified: the good folder is taken", fetch.verified(folder_good := data / "phone" / VERSION, rel) is True)

# a full disk while unpacking is the disk sentence; any other OS error is the unpack sentence (nothing is left)
real_sums = fetch._sums_match
for code, want_text, label in ((errno.ENOSPC, own.NO_ROOM, "no room"), (errno.EIO, fetch.UNPACK_FAILED, "I/O error")):
    def failing(folder, code=code):
        raise OSError(code, os.strerror(code))
    fetch._sums_match = failing
    data = fresh_data()
    try:
        unpack(good, data)
        S.check(f"unpack {label}: refused", False)
    except fetch.Refused as e:
        S.check(f"unpack {label}: refused in its own sentence", e.text == want_text, e.text[:50])
    finally:
        fetch._sums_match = real_sums
    phone_dir = data / "phone"
    left = [p.name for p in phone_dir.iterdir()] if phone_dir.exists() else []
    S.check(f"unpack {label}: nothing left in the data folder", left == [], left)

# a version folder made by another run while this one unpacked: a copy that checks out is used; another is refused
def other_run_made(good_copy):
    """Makes the other run's copy on the first check only: verified() checks the same way later."""
    done = []

    def wrapped(folder):
        ok = real_sums(folder)
        if done:
            return ok
        done.append(True)
        target = data_other / "phone" / VERSION
        target.parent.mkdir(parents=True, exist_ok=True)
        if good_copy:
            shutil.copytree(folder, target)
        else:
            target.mkdir()
            (target / "other.txt").write_text("not ours\n")
        return ok
    return wrapped


data_other = fresh_data()
fetch._sums_match = other_run_made(True)
try:
    got = unpack(good, data_other)
    S.check("another run's good copy made meanwhile: used", got == data_other / "phone" / VERSION
            and fetch.verified(got, rel) is True)
finally:
    fetch._sums_match = real_sums

data_other = fresh_data()
fetch._sums_match = other_run_made(False)
try:
    unpack(good, data_other)
    S.check("another run's different copy made meanwhile: refused, not overwritten", False)
except fetch.Refused as e:
    S.check("another run's different copy made meanwhile: refused in the damaged-copy sentence",
            e.text == fetch.DAMAGED_COPY.format(VERSION) and (data_other / "phone" / VERSION / "other.txt").exists())
finally:
    fetch._sums_match = real_sums
left = sorted(p.name for p in (data_other / "phone").iterdir() if p.name.startswith("."))
S.check("unpack: no folder left from the unpack in the data folder after either case", left == [], left)

S.finish()
