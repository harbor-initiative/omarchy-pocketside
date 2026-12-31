#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""desktop.place() with the dial and folio switches: the tel: entry and default are placed and taken back, the folio
plugin's manifest and script are placed with the documented modes and quoting and taken back, the person's other
plugins and own default are untouched, a missing source places nothing, and update-desktop-database is never run."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
import _stand as S  # noqa: E402

box = S.Box()
(box.bin / "xdg-mime").symlink_to(HERE / "_stand_xdg.py")
UDB_LOG = box.root / "udb.called"
udb = box.bin / "update-desktop-database"
udb.write_text(f"#!/bin/sh\necho \"$*\" >> {UDB_LOG}\nexit 0\n")
udb.chmod(0o755)
import desktop  # noqa: E402
import placed  # noqa: E402

REPO = box.root / "repo"
(REPO / "options").mkdir(parents=True)
(REPO / "desktop").symlink_to(SRC / "desktop", target_is_directory=True)
desktop.SRC = REPO / "desktop"
DIAL_SRC = REPO / "dial.desktop.in"
FOLIO_SRC = REPO / "folio-source"
FOLIO_SRC.mkdir()
MANIFEST = b'{"folio":1,"actions":[{"id":"send","label":"Send to Phone","files":true,"command":["./send"]}]}\n'
SEND = (b"#!/bin/sh\n"
        b"# SPDX-License-Identifier: LicenseRef-MITNC-1.1\n"
        b"# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE\n"
        b'out=$(@LAUNCHER@ send "$@") && exit 0\n'
        b"printf '%s\\n' \"$out\" >&2\n"
        b"exit 1\n")
DIAL_TEXT = ("[Desktop Entry]\nType=Application\nName=Call on your phone\nExec=@POCKETSIDE@ dial link %u\n"
             "Icon=pocketside\nNoDisplay=true\nMimeType=x-scheme-handler/tel;\n")


def reset(dial, folio):
    box.reset()
    conf = box.home / ".config" / "pocketside"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "settings.json").write_text(json.dumps({"v": 1, "on": {"dial": dial, "folio": folio}}))
    if UDB_LOG.exists():
        UDB_LOG.unlink()
    said = []
    return placed.Record(), said.append, said


def bring_sources():
    opt = REPO / "options"
    (opt / "dial").mkdir(parents=True, exist_ok=True)
    (opt / "folio").mkdir(parents=True, exist_ok=True)
    (opt / "dial" / "pocketside-tel.desktop.in").write_text(DIAL_TEXT)
    (opt / "folio" / "manifest.json").write_bytes(MANIFEST)
    (opt / "folio" / "send").write_bytes(SEND)


def no_sources():
    for sub in ("dial", "folio"):
        folder = REPO / "options" / sub
        if folder.exists():
            for p in folder.iterdir():
                p.unlink()
            folder.rmdir()


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


# 1. a source that is not there places nothing for the options
no_sources()
rec, say, said = reset(True, True)
desktop.place(rec, say)
S.check("no source: no dial entry, no folio plugin, no default item, and the core files are placed",
        not desktop.dial_entry_path().exists() and not desktop.folio_folder_path().exists()
        and not [it for it in rec.items() if it["kind"] == "default"]
        and desktop.entry_path().is_file() and desktop.icon_path().is_file() and desktop.rules_path().is_file())
S.check("no source: update-desktop-database is not run", not UDB_LOG.exists())

# 2. both on: entry, default, manifest and send placed with the right modes and content
bring_sources()
rec, say, said = reset(True, True)
desktop.place(rec, say)
data = box.home / ".local" / "share"
launcher = box.home / ".local" / "bin" / "pocketside"
dial_text = desktop.dial_entry_path().read_text()
S.check("dial on: the entry is placed with @POCKETSIDE@ filled as the core entry does",
        desktop.dial_entry_path() == data / "applications" / "pocketside-tel.desktop"
        and f"Exec={desktop.exec_value(launcher)} dial link %u" in dial_text
        and "MimeType=x-scheme-handler/tel;" in dial_text, dial_text)
S.check("dial on: the default line for tel: is in mimeapps.list",
        f"x-scheme-handler/tel=pocketside-tel.desktop" in
        (box.home / ".config" / "mimeapps.list").read_text())
S.check("dial on: the record has the entry and the default kind",
        any(it["kind"] == "file" and it["what"].endswith("pocketside-tel.desktop") for it in rec.items())
        and [it["what"] for it in rec.items() if it["kind"] == "default"] == ["~/.config/mimeapps.list"],
        [it for it in rec.items() if it["kind"] in ("file", "default")])
fo = desktop.folio_folder_path()
S.check("folio on: manifest and send are placed byte for byte (send with @LAUNCHER@ filled and quoted for sh)",
        desktop.folio_manifest_path().read_bytes() == MANIFEST
        and desktop.folio_send_path().read_text() == SEND.decode().replace("@LAUNCHER@", desktop.sh_quote(launcher)),
        desktop.folio_send_path().read_text())
modes = {str(p.relative_to(fo)): oct(mode(p)) for p in fo.rglob("*")}
S.check("folio on: manifest is 644 and send is 755, none writable by group or others",
        mode(desktop.folio_manifest_path()) == 0o644 and mode(desktop.folio_send_path()) == 0o755
        and all(mode(p) & 0o022 == 0 for p in fo.rglob("*")), modes)
folders = [data / "folio", data / "folio" / "plugins", fo]
S.check("folio on: the folders made are 755", all(mode(p) == 0o755 for p in folders),
        {str(p): oct(mode(p)) for p in folders})
S.check("update-desktop-database is not run", not UDB_LOG.exists())

count, bytes_before = len(rec.items()), (desktop.dial_entry_path().read_bytes(),
                                         desktop.folio_manifest_path().read_bytes(),
                                         desktop.folio_send_path().read_bytes(),
                                         (box.home / ".config" / "mimeapps.list").read_bytes())
desktop.place(rec, say)
S.check("again: no new item and every placed file unchanged",
        len(rec.items()) == count and (desktop.dial_entry_path().read_bytes(),
                                       desktop.folio_manifest_path().read_bytes(),
                                       desktop.folio_send_path().read_bytes(),
                                       (box.home / ".config" / "mimeapps.list").read_bytes()) == bytes_before)

# 3. both off: entry, default line, plugin files and the folders made on the way go
(REPO / "options" / "dial").mkdir(exist_ok=True)
rec, say, said = reset(False, False)
# place on first, then switch off (same record on disk through the same path)
rec2 = placed.Record()
conf = box.home / ".config" / "pocketside"
(conf / "settings.json").write_text(json.dumps({"v": 1, "on": {"dial": True, "folio": True}}))
desktop.place(rec2, say)
S.check("off test: placed first", desktop.dial_entry_path().is_file() and desktop.folio_send_path().is_file()
        and (box.home / ".config" / "mimeapps.list").exists())
(conf / "settings.json").write_text(json.dumps({"v": 1, "on": {"dial": False, "folio": False}}))
desktop.place(rec2, say)
S.check("dial off: the entry and the default line are taken back, and the file we made goes",
        not desktop.dial_entry_path().exists() and not (box.home / ".config" / "mimeapps.list").exists())
S.check("folio off: manifest, send and the folders on the way are taken back",
        not desktop.folio_manifest_path().exists() and not desktop.folio_send_path().exists()
        and not fo.exists() and not (data / "folio").exists(),
        [str(p) for p in (fo, data / "folio") if p.exists()])
S.check("off: the record has no option files, default or folio folders left, and the core files stay",
        not [it for it in rec2.items() if it["kind"] == "default"
             or it["what"].endswith(("pocketside-tel.desktop", "manifest.json", "/send"))
             or it["what"].endswith(("/folio", "/plugins", "/pocketside-send"))]
        and desktop.entry_path().is_file() and desktop.icon_path().is_file() and desktop.rules_path().is_file(),
        rec2.items())

# 4. the person's other folio plugin and its folder are untouched
rec, say, said = reset(False, True)
data = box.home / ".local" / "share"
other = data / "folio" / "plugins" / "other-plugin"
other.mkdir(parents=True)
(other / "manifest.json").write_bytes(b'{"folio":1}\n')
os.chmod(other / "manifest.json", 0o600)
before = (other / "manifest.json").read_bytes(), mode(other / "manifest.json"), mode(other)
desktop.place(rec, say)
S.check("other plugin: our plugin is placed beside it and the person's plugin is unchanged",
        desktop.folio_send_path().is_file() and ((other / "manifest.json").read_bytes(),
                                                mode(other / "manifest.json"), mode(other)) == before)
(conf := box.home / ".config" / "pocketside" / "settings.json").write_text(
    json.dumps({"v": 1, "on": {"dial": False, "folio": False}}))
desktop.place(rec, say)
S.check("other plugin: after off, our plugin goes and the person's plugin and its folder stay",
        not desktop.folio_manifest_path().exists() and (other / "manifest.json").read_bytes() == before[0]
        and other.is_dir(), [str(p) for p in other.parent.rglob("*")])

# 5. the person's own default for tel: stays; our entry is placed and taken back without touching it
rec, say, said = reset(True, False)
mimeapps = box.home / ".config" / "mimeapps.list"
mimeapps.write_bytes(b"[Default Applications]\nx-scheme-handler/tel=example-dialer.desktop\n")
os.chmod(mimeapps, 0o600)
before = mimeapps.read_bytes(), mode(mimeapps)
desktop.place(rec, say)
S.check("person's default: our entry is placed, no default item is recorded, and mimeapps.list is unchanged",
        desktop.dial_entry_path().is_file() and not [it for it in rec.items() if it["kind"] == "default"]
        and (mimeapps.read_bytes(), mode(mimeapps)) == before, (mimeapps.read_bytes(), mode(mimeapps)))
box.home.joinpath(".config", "pocketside", "settings.json").write_text(
    json.dumps({"v": 1, "on": {"dial": False, "folio": False}}))
desktop.place(rec, say)
S.check("person's default: after off the entry is gone and their default stays",
        not desktop.dial_entry_path().exists() and (mimeapps.read_bytes(), mode(mimeapps)) == before)

# 6. a home path with a space, a $, a %, and a single quote: both templates quote the full command path, and the
# shell script passes file names with spaces and quotes unchanged to the launcher
box.reset()
spaced = box.root / "pk home $HOME 100% a'b"
os.environ.update(HOME=str(spaced), XDG_CONFIG_HOME=str(spaced / ".config"),
                  XDG_DATA_HOME=str(spaced / ".local/share"), XDG_STATE_HOME=str(spaced / ".local/state"),
                  XDG_CACHE_HOME=str(spaced / ".cache"))
try:
    cp = spaced / ".config" / "pocketside"
    cp.mkdir(parents=True)
    (cp / "settings.json").write_text(json.dumps({"v": 1, "on": {"dial": True, "folio": True}}))
    sp = spaced / ".local" / "bin" / "pocketside"
    sp.parent.mkdir(parents=True)
    argv_log = box.root / "launcher.argv"
    sp.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {desktop.sh_quote(argv_log)}\n")
    sp.chmod(0o755)
    srec = placed.Record(spaced / ".local/state/pocketside/placed.json")
    said = []
    desktop.place(srec, said.append)
    dial_file = spaced / ".local/share/applications/pocketside-tel.desktop"
    S.check("spaced home: dial entry quotes the launcher as the desktop entry does",
            f"Exec={desktop.exec_value(sp)} dial link %u" in dial_file.read_text(), dial_file.read_text())
    send = spaced / ".local/share/folio/plugins/pocketside-send/send"
    S.check("spaced home: folio send has the launcher path quoted for sh",
            f"out=$({desktop.sh_quote(sp)} send \"$@\")" in send.read_text(), send.read_text())
    done = subprocess.run(["sh", str(send), "a file.txt", "it's here"], capture_output=True, text=True, timeout=20)
    lines = argv_log.read_text().splitlines() if argv_log.exists() else []
    S.check("spaced home: send passes file names with spaces and a quote unchanged",
            done.returncode == 0 and lines == ["send", "a file.txt", "it's here"], (done.returncode, lines, done.stderr))
finally:
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        os.environ[name] = str(box.home if name == "HOME" else {
            "XDG_CONFIG_HOME": box.home / ".config", "XDG_DATA_HOME": box.home / ".local/share",
            "XDG_STATE_HOME": box.home / ".local/state", "XDG_CACHE_HOME": box.home / ".cache"}[name])

S.finish()
