#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The folio option's files are placed by desktop.place with the documented content and modes, taken back by
desktop off and by the record's take-back, and leave the person's other plugins alone. The installed send script
passes file names with spaces and quotes unchanged, quotes a launcher path with special characters, and gives the
launcher's sentence on standard error when sending fails."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
sys.path.insert(0, str(SRC))
import desktop  # noqa: E402
import placed  # noqa: E402

MANIFEST = {"folio": 1, "actions": [{"id": "send", "label": "Send to Phone", "files": True, "command": ["./send"],
                                     "busy": "Sending %1 to your phone…"}]}


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def settings(on):
    folder = box.home / ".config" / "pocketside"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "settings.json").write_text(json.dumps({"v": 1, "on": {"folio": on}}))


# 1. folio on: manifest and send placed, with the documented contents and modes; record lists both files and folders
settings(True)
rec = placed.Record()
said = []
desktop.place(rec, said.append)
folder = desktop.folio_folder_path()
manifest, send = desktop.folio_manifest_path(), desktop.folio_send_path()
source_manifest = SRC / "options" / "folio" / "manifest.json"
source_send = SRC / "options" / "folio" / "send"
launcher = desktop.launcher_path()
S.check("folio on: manifest and send are placed",
        manifest.is_file() and send.is_file(), (str(manifest), str(send)))
S.check("folio on: manifest has the documented JSON and is copied from the option",
        manifest.read_bytes() == source_manifest.read_bytes() and json.loads(manifest.read_text()) == MANIFEST,
        manifest.read_text())
expected_send = source_send.read_text().replace("@LAUNCHER@", desktop.sh_quote(str(launcher)))
S.check("folio on: send has @LAUNCHER@ filled with the full path quoted for sh",
        send.read_text() == expected_send and "@LAUNCHER@" not in send.read_text()
        and send.read_text().startswith("#!/bin/sh\n")
        and "# SPDX-License-Identifier: LicenseRef-MITNC-1.1" in send.read_text()
        and "# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE" in send.read_text(),
        send.read_text())
syntax = subprocess.run(["sh", "-n", str(send)], capture_output=True, text=True, timeout=20)
S.check("folio on: the placed send script is valid sh", syntax.returncode == 0, syntax.stderr)
S.check("folio on: manifest is 644 and send is 755, none writable by group or others",
        mode(manifest) == 0o644 and mode(send) == 0o755
        and all(mode(p) & 0o022 == 0 for p in (manifest, send, folder, folder.parent, folder.parent.parent)),
        {str(p): oct(mode(p)) for p in (manifest, send, folder, folder.parent, folder.parent.parent)})
S.check("folio on: the folders made on the way are 755",
        all(mode(p) == 0o755 for p in (folder, folder.parent, folder.parent.parent)),
        {str(p): oct(mode(p)) for p in (folder, folder.parent, folder.parent.parent)})
m_what, s_what = placed.display(str(manifest)), placed.display(str(send))
record_path = box.home / ".local" / "state" / "pocketside" / "placed.json"
record_data = json.loads(record_path.read_text())
record_files = {it["what"]: it for it in record_data["items"] if it["kind"] == "file"}
record_folders = {it["what"] for it in record_data["items"] if it["kind"] == "folder"}
S.check("folio on: manifest and send are both file items in placed.json, each with its mark",
        m_what in record_files and s_what in record_files
        and all(len(record_files[x].get("mark") or "") == 64 for x in (m_what, s_what)),
        {k: record_files.get(k) for k in (m_what, s_what)})
S.check("folio on: the folder on the way is a folder item in placed.json",
        placed.display(str(folder)) in record_folders, sorted(record_folders))

# take-back (uninstall): the plugin and the folders made on the way go
out = rec.take_back()
S.check("take-back: our plugin files and folders on the way are gone, every item removed",
        all(o["status"] == "gone" for o in out) and not folder.exists() and not folder.parent.parent.exists()
        and not rec.items(),
        ([o for o in out if o["status"] != "gone"], [str(p) for p in (folder, folder.parent.parent) if p.exists()]))

# 2. the person's other plugin and its folder are untouched; switching off takes only ours back
data = box.home / ".local" / "share"
other = data / "folio" / "plugins" / "example-other"
other.mkdir(parents=True)
other_file = other / "manifest.json"
other_file.write_bytes(b'{"folio":1}\n')
os.chmod(other_file, 0o600)
os.chmod(other, 0o700)
before = (other_file.read_bytes(), mode(other_file), mode(other), mode(other.parent))
settings(True)
rec2 = placed.Record()
said2 = []
desktop.place(rec2, said2.append)
S.check("other plugin: our plugin is placed beside it and the person's plugin is unchanged",
        desktop.folio_manifest_path().is_file() and desktop.folio_send_path().is_file()
        and (other_file.read_bytes(), mode(other_file), mode(other), mode(other.parent)) == before,
        (other_file.read_bytes(), mode(other_file), mode(other), mode(other.parent), before))
m_what2, s_what2 = placed.display(str(desktop.folio_manifest_path())), placed.display(str(desktop.folio_send_path()))
f_what2 = placed.display(str(desktop.folio_folder_path()))
settings(False)
desktop.place(rec2, said2.append)
S.check("off: our manifest, send and plugin folder are taken back, and the person's plugin and folder stay",
        not desktop.folio_manifest_path().exists() and not desktop.folio_send_path().exists()
        and not desktop.folio_folder_path().exists() and other_file.read_bytes() == before[0]
        and (mode(other_file), mode(other), mode(other.parent)) == before[1:] and other.is_dir(),
        [str(p) for p in (desktop.folio_manifest_path(), desktop.folio_send_path(), other_file) if p.exists()])
S.check("off: the record has no item of our plugin left",
        not [it for it in rec2.items() if it["what"] in {m_what2, s_what2, f_what2}], rec2.items())

# 3. the installed send script: passes file names unchanged; a refusal comes out on standard error with exit 1
settings(True)
desktop.place(rec2, said2.append)
launcher.parent.mkdir(parents=True, exist_ok=True)
argv_log = box.root / "launcher.argv"
refuse = box.root / "launcher.refuse"
sentence = "Can't reach your phone. Check that it's on and nearby."
launcher.write_text("#!/bin/sh\n"
                    f"if [ -e {desktop.sh_quote(str(refuse))} ]; then\n"
                    f"  printf '%s\\n' {desktop.sh_quote(sentence)}\n"
                    "  exit 1\n"
                    "fi\n"
                    f"printf '%s\\n' \"$@\" > {desktop.sh_quote(str(argv_log))}\n")
launcher.chmod(0o755)
send_path = desktop.folio_send_path()
names = ["a file.txt", "it's here", 'say "hi".txt']
done = subprocess.run([str(send_path), *names], capture_output=True, text=True, timeout=20)
lines = argv_log.read_text().splitlines() if argv_log.exists() else []
S.check("send: it calls the full launcher path with send and passes names with spaces and quotes unchanged",
        done.returncode == 0 and done.stdout == "" and lines == ["send", *names],
        (done.returncode, lines, done.stdout, done.stderr))
refuse.write_text("")
done2 = subprocess.run([str(send_path), *names], capture_output=True, text=True, timeout=20)
S.check("send: on a refusal it prints the launcher's sentence on standard error and exits 1",
        done2.returncode == 1 and done2.stdout == "" and done2.stderr.strip() == sentence,
        (done2.returncode, done2.stdout, done2.stderr))

# 4. a launcher path with a space, $, %, and a single quote: the script quotes the full path for sh and still works
spaced = box.root / "pk home $HOME 100% a'b"
sp_config = spaced / ".config" / "pocketside"
sp_config.mkdir(parents=True)
(sp_config / "settings.json").write_text(json.dumps({"v": 1, "on": {"folio": True}}))
sp = spaced / ".local" / "bin" / "pocketside"
sp.parent.mkdir(parents=True)
sp_argv = box.root / "spaced.argv"
sp.write_text("#!/bin/sh\n"
              f"printf '%s\\n' \"$@\" > {desktop.sh_quote(str(sp_argv))}\n")
sp.chmod(0o755)
saved = {name: os.environ.get(name) for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                                                 "XDG_CACHE_HOME")}
try:
    os.environ.update(HOME=str(spaced), XDG_CONFIG_HOME=str(spaced / ".config"),
                     XDG_DATA_HOME=str(spaced / ".local/share"), XDG_STATE_HOME=str(spaced / ".local/state"),
                     XDG_CACHE_HOME=str(spaced / ".cache"))
    srec = placed.Record(spaced / ".local/state/pocketside/placed.json")
    said3 = []
    desktop.place(srec, said3.append)
    sp_send = spaced / ".local/share/folio/plugins/pocketside-send/send"
    sp_manifest = spaced / ".local/share/folio/plugins/pocketside-send/manifest.json"
    S.check("spaced home: the plugin is placed and send quotes the launcher's full path for sh",
            sp_manifest.is_file() and sp_send.is_file() and mode(sp_send) == 0o755
            and f"out=$({desktop.sh_quote(str(sp))} send \"$@\")" in sp_send.read_text()
            and "@LAUNCHER@" not in sp_send.read_text(),
            sp_send.read_text() if sp_send.exists() else "missing")
    names2 = ["a file.txt", "it's here"]
    done3 = subprocess.run([str(sp_send), *names2], capture_output=True, text=True, timeout=20)
    lines3 = sp_argv.read_text().splitlines() if sp_argv.exists() else []
    S.check("spaced home: send runs and passes the names unchanged",
            done3.returncode == 0 and lines3 == ["send", *names2], (done3.returncode, lines3, done3.stderr))
finally:
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value

S.finish()
