#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Setup run twice in a row: the second run changes nothing. Every file under Pocketside's folders keeps its sha256
and its modification time, and the record keeps its content."""
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

ROOTS = [".config/pocketside", ".local/share/pocketside", ".local/state/pocketside", ".local/bin/pocketside",
         ".config/systemd/user/pocketside.service", ".local/share/applications/pocketside.desktop",
         ".config/omarchy/plugins/harbor-initiative.pocketside", ".config/omarchy/toggles/hypr/pocketside.lua"]

box = B.SetupBox()
src = box.src
box.fresh()
box.phone_set(pairing=[{"address": "192.0.2.10:37003"}])
code1, text1 = B.child(src, "", 0, stdin="123456\n\n")


def state(home):
    out = {}
    for rel in ROOTS:
        top = home / rel
        paths = [top] if top.is_file() or top.is_symlink() else (
            [p for p in top.rglob("*") if p.is_file() or p.is_symlink()] if top.is_dir() else [])
        for p in paths:
            if p.is_symlink():
                out[str(p)] = ("link", os.readlink(p), 0)
            else:
                st = p.stat()
                out[str(p)] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_size, st.st_mtime_ns)
    return out


before = state(box.home)
code2, text2 = B.child(src, "", 0, stdin="")
after = state(box.home)

S.check("the first run finishes", code1 == 0 and "Pocketside is ready" in text1, text1.strip()[-200:])
S.check("the second run finishes", code2 == 0 and "Pocketside is ready" in text2, text2.strip()[-200:])
S.check("the second run leaves the same files on disk", set(before) == set(after),
        sorted(set(before) ^ set(after))[:4])
changed = sorted(p for p in before if p in after and before[p] != after[p])
S.check("the second run changes no file's content, size or modification time", not changed, changed[:4])
S.check("the second run changes no file's modification time",
        all(before[p][2] == after[p][2] for p in before if p in after), changed[:4])
S.check("there are files to compare", len(before) >= 10, len(before))

box.cleanup()
S.finish()
