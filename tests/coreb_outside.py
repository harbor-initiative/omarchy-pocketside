#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The closed list of places outside Pocketside's own folders has the dial entry and the folio plugin files, under
XDG_DATA_HOME resolved when placed or the usual ~/.local/share; the folders on the way are placed as items and taken
back when empty. Tested with XDG_DATA_HOME set (including a symlink in the path) and not set."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import own  # noqa: E402
import placed  # noqa: E402


def st(out):
    return [o["status"] for o in out]


def check_places(data_home, label, outside_home):
    rec = placed.Record()
    base = Path(data_home)
    dial = base / "applications" / "pocketside-tel.desktop"
    folio = base / "folio" / "plugins" / "pocketside-send"
    manifest = folio / "manifest.json"
    send = folio / "send"
    files = {str(own._joined(p)) for p in (dial, manifest, send)}
    S.check(f"{label}: the three places are in the closed file list",
            files <= set(own._outside_places()["file"]), sorted(own._outside_places()["file"]))
    S.check(f"{label}: a file near a named place is refused",
            not own._allowed_file(str(own._joined(folio / "other.json")), "file"))
    for p, data, want in ((dial, b"[Desktop Entry]\n", "placed"), (manifest, b"{}\n", "placed"),
                          (send, b"#!/bin/sh\n", "placed")):
        got = rec.place_file(p, data, mode=0o644 if p != send else 0o755)
        S.check(f"{label}: {p.name} is placed", got == want and p.is_file(), got)
    what = [it["what"] for it in rec.items()]
    resolved = str(own._joined(dial))
    S.check(f"{label}: the record holds the resolved path",
            (resolved in what) if outside_home else (own.display(resolved) in what), (resolved, what[:4]))
    S.check(f"{label}: folders made on the way are items",
            any(it["kind"] == "folder" for it in rec.items()) and sorted(
                it["what"] for it in rec.items() if it["kind"] == "folder"), what)
    out = rec.take_back()
    S.check(f"{label}: all three files and the folders on the way are taken back",
            set(st(out)) == {"gone"} and not dial.exists() and not manifest.exists() and not send.exists()
            and not (base / "folio").exists() if not outside_home else
            set(st(out)) == {"gone"} and not dial.exists() and not manifest.exists() and not send.exists(), out)
    return rec


# 1. XDG_DATA_HOME not set: the usual ~/.local/share under the home folder
os.environ.pop("XDG_DATA_HOME", None)
box.reset()
home_data = box.home / ".local" / "share"
rec = check_places(home_data, "not set", False)
rec.drop_record()
S.check("not set: the home's ~/.local/share is left empty of our folders",
        not (home_data / "applications").exists() and not (home_data / "folio").exists())

# 2. XDG_DATA_HOME set to a folder outside the home, reached through a symlink
box.reset()
real = box.root / "realdata"
real.mkdir(exist_ok=True)
link = box.root / "linkdata"
if link.exists() or link.is_symlink():
    link.unlink()
link.symlink_to(real, target_is_directory=True)
os.environ["XDG_DATA_HOME"] = str(link)
rec = check_places(real, "set", True)
rec.drop_record()
S.check("set: the resolved folder under the symlink is the one recorded and emptied",
        not (real / "applications").exists() and not (real / "folio").exists())

# 3. XDG_DATA_HOME relative: ignored, the default under home is used
box.reset()
os.environ["XDG_DATA_HOME"] = "rel/share"
dial = box.home / ".local" / "share" / "applications" / "pocketside-tel.desktop"
S.check("relative: a relative XDG_DATA_HOME is ignored, the dial entry is under ~/.local/share",
        str(own._joined(dial)) in own._outside_places()["file"]
        and not (Path(os.getcwd()) / "rel").exists(), sorted(own._outside_places()["file"]))
os.environ.pop("XDG_DATA_HOME", None)
S.finish()
