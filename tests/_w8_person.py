# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The person's entries in and around Pocketside's folders, and the snapshot that shows whether any of them changed:
type, mode, size, hash, times, link target, hard-link count and extended attributes. Not a test itself (its name starts
with _)."""
import hashlib
import os
import stat
from pathlib import Path

PERSON_NAMES = ["Documents/letter.txt", "Documents/plan.md", "Documents/budget.csv", "Documents/notes/todo.txt",
                ".config/pocketside/notes.txt", ".config/pocketside/settings.json.bak",
                ".local/share/pocketside/report.pdf", ".local/share/pocketside/my-folder/inner.txt",
                ".local/state/pocketside/keep.log", ".cache/pocketside/keep.txt",
                "Pictures/From phone/photo-01.jpg", "Pictures/From phone/photo-02.jpg",
                "Pictures/From phone/photo-03.jpg", "Pictures/From phone/photo-04.jpg",
                "Pictures/From phone/photo-05.jpg", "Downloads/From phone/doc-01.pdf",
                "Downloads/From phone/doc-02.pdf", "Downloads/From phone/doc-03.pdf",
                "Documents/draft-1.md", "Documents/draft-2.md", ".config/pocketside/readme.txt",
                ".local/state/pocketside/diary.txt", "Downloads/notes-from-phone.txt",
                "Downloads/From phone/.pocketside-xyz.part",
                "Downloads/From phone/pocketside-" + "a" * 32 + ".part",
                "Downloads/From phone/.pocketside-" + "b" * 31 + ".part"]
PERSON_EXTRA = ["Downloads/From phone/doc-01-again.pdf", ".config/pocketside/link-to-photo", "Documents/empty-one",
                ".config/pocketside/empty-two"]      # a hard link, a link and two empty folders
PERSON_ALL = PERSON_NAMES + PERSON_EXTRA             # the person's 30 entries; the folders around them are Pocketside's too
PERSON_COUNT = len(PERSON_ALL)
assert PERSON_COUNT == 30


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


def plant_person(home):
    """The person's 30 entries (PERSON_ALL), in and around Pocketside's folders, with names close to ours. Returns how
    many."""
    home = Path(home)
    for rel in PERSON_NAMES:
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"mine: {rel}\n")
    os.link(home / "Downloads/From phone/doc-01.pdf", home / "Downloads/From phone/doc-01-again.pdf")
    os.symlink(str(home / "Pictures/From phone/photo-01.jpg"), home / ".config/pocketside/link-to-photo")
    (home / ".local/bin").mkdir(parents=True, exist_ok=True)     # a real home has it before Pocketside comes
    (home / "Documents/empty-one").mkdir()
    (home / ".config/pocketside/empty-two").mkdir()
    return PERSON_COUNT
