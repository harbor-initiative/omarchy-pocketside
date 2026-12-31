#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial option's tel: entry and default line: desktop.place puts the entry from options/dial/pocketside-tel.desktop.in
with @POCKETSIDE@ quoted as the core entry does, makes it the tel: default only where there was none, keeps a
person's own default and other mimeapps lines and the file's mode, takes both back on off and take-back, and never
runs update-desktop-database."""
import json
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
(box.bin / "xdg-mime").symlink_to(HERE / "_stand_xdg.py")
udb_log = box.root / "udb.called"
udb = box.bin / "update-desktop-database"
udb.write_text(f"#!/bin/sh\necho \"$*\" >> {udb_log}\nexit 0\n")
udb.chmod(0o755)
sys.path.insert(0, str(SRC))
import desktop  # noqa: E402
import placed  # noqa: E402

SOURCE = SRC / "options" / "dial" / "pocketside-tel.desktop.in"
text = SOURCE.read_text()
lines = text.splitlines()
fields = {line.split("=", 1)[0]: line.split("=", 1)[1] for line in lines if "=" in line}
S.check("the option's template has the documented fields",
        fields.get("Type") == "Application" and fields.get("Name") == "Call on your phone"
        and fields.get("Exec") == "@POCKETSIDE@ dial link %u" and fields.get("Icon") == "pocketside"
        and fields.get("NoDisplay") == "true" and fields.get("MimeType") == "x-scheme-handler/tel;",
        fields)
S.check("the template has the two licence header lines",
        lines[:2] == ["# SPDX-License-Identifier: LicenseRef-MITNC-1.1",
                      "# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE"], lines[:2])


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def settings(dial):
    folder = box.home / ".config" / "pocketside"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "settings.json").write_text(json.dumps({"v": 1, "on": {"dial": dial}}))


entry = desktop.dial_entry_path()
launcher = desktop.launcher_path()
mimeapps = box.home / ".config" / "mimeapps.list"

# 1. on with no default: entry placed, default line added, listed in the record
settings(True)
rec = placed.Record()
said = []
desktop.place(rec, said.append)
expected = text.replace("@POCKETSIDE@", desktop.exec_value(launcher))
S.check("dial on: the entry is placed from the option template with @POCKETSIDE@ filled as the core entry does",
        entry.is_file() and entry.read_text() == expected and
        f"Exec={desktop.exec_value(launcher)} dial link %u" in entry.read_text(),
        entry.read_text() if entry.exists() else "missing")
S.check("dial on: the entry is 644 and names tel: links",
        mode(entry) == 0o644 and "MimeType=x-scheme-handler/tel;" in entry.read_text(), oct(mode(entry)))
S.check("dial on: the tel: default line is in mimeapps.list",
        mimeapps.is_file() and "x-scheme-handler/tel=pocketside-tel.desktop" in mimeapps.read_text(),
        mimeapps.read_text() if mimeapps.exists() else "missing")
items = rec.items()
S.check("dial on: the record has the entry as a file and the default line as kind default",
        any(it["kind"] == "file" and it["what"].endswith("pocketside-tel.desktop") for it in items)
        and [it["what"] for it in items if it["kind"] == "default"] == ["~/.config/mimeapps.list"],
        [it for it in items if it["kind"] in ("file", "default")])
S.check("update-desktop-database is not run", not udb_log.exists())

# 2. a person's own default stays; their other lines and mode stay; our entry is placed without a default item
box.reset()
rec2 = placed.Record()
conf = box.home / ".config"
conf.mkdir(parents=True, exist_ok=True)
original = (b"[Default Applications]\n"
            b"text/html=example-browser.desktop\n"
            b"x-scheme-handler/tel=example-dialer.desktop\n"
            b"\n[Added Associations]\napplication/pdf=example-viewer.desktop;\n")
mimeapps.write_bytes(original)
os.chmod(mimeapps, 0o600)
settings(True)
desktop.place(rec2, [].append)
S.check("person's default: our entry is placed, their default and other lines and the 600 mode are unchanged",
        entry.is_file() and mimeapps.read_bytes() == original and mode(mimeapps) == 0o600
        and not [it for it in rec2.items() if it["kind"] == "default"],
        (mimeapps.read_bytes(), oct(mode(mimeapps)), [it for it in rec2.items() if it["kind"] == "default"]))
settings(False)
desktop.place(rec2, [].append)
S.check("person's default: off takes our entry back and leaves their default file as it was",
        not entry.exists() and mimeapps.read_bytes() == original and mode(mimeapps) == 0o600,
        (entry.exists(), mimeapps.read_bytes(), oct(mode(mimeapps))))

# 3. a person's file with other lines but no default for tel: placed, mode kept, other lines byte for byte
box.reset()
rec3 = placed.Record()
(box.home / ".config").mkdir(parents=True, exist_ok=True)
person = (b"[Default Applications]\n"
          b"text/html=example-browser.desktop\n"
          b"\n[Added Associations]\napplication/pdf=example-viewer.desktop;\n")
mimeapps.write_bytes(person)
os.chmod(mimeapps, 0o600)
settings(True)
desktop.place(rec3, [].append)
now = mimeapps.read_bytes()
without = b"".join(line for line in now.splitlines(keepends=True)
                   if line.rstrip(b"\r\n") != b"x-scheme-handler/tel=pocketside-tel.desktop")
S.check("person's file: default line added once, every other line byte for byte, mode stays 600",
        b"x-scheme-handler/tel=pocketside-tel.desktop" in now and without == person and mode(mimeapps) == 0o600,
        (now, oct(mode(mimeapps))))

# 4. take_back (uninstall) removes the entry, our default line and the file we made; the record is empty
out = rec3.take_back()
S.check("take-back: the dial entry and our default line are gone, the person's file and lines stay, the record is empty",
        all(o["status"] == "gone" for o in out) and not entry.exists() and mimeapps.read_bytes() == person
        and mode(mimeapps) == 0o600 and not rec3.items(),
        ([o for o in out if o["status"] != "gone"], entry.exists(), mimeapps.read_bytes(), rec3.items()))

# 5. off through desktop.place takes back entry and default line and keeps core files
box.reset()
rec4 = placed.Record()
settings(True)
desktop.place(rec4, [].append)
settings(False)
desktop.place(rec4, [].append)
S.check("off: entry and our default line are taken back, the core entry, icon and rules stay",
        not entry.exists() and not mimeapps.exists() and desktop.entry_path().is_file()
        and desktop.icon_path().is_file() and desktop.rules_path().is_file()
        and not [it for it in rec4.items() if it["kind"] == "default"
                 or it["what"].endswith("pocketside-tel.desktop")],
        (entry.exists(), mimeapps.exists(), rec4.items()))
S.check("update-desktop-database is still not run", not udb_log.exists())
S.finish()
