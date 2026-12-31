#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The one walk over the record, with its options: an item that `keep` names stays listed and untouched; the paths in
`keep_paths` are left by the sweep; a phone item that was left stays listed, as a failed one does; with `sweep` false
the program's own entries stay. The sweep never takes a waiting file in held/, and never this computer's adb key.
Each section starts from an empty home."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import placed  # noqa: E402

home = box.home
CONF = home / ".config/pocketside"
STATE = home / ".local/state/pocketside"
CACHE = home / ".cache/pocketside"
HEX = "0" * 32
rec = placed.Record()


def section():
    global rec
    box.reset()
    rec = placed.Record()


def st(out):
    return [o["status"] for o in out]


# ---------- keep: an item it names stays listed, with its file, and the other items go
section()
rec.place_file(CONF / "kept.json", b"keep\n")
rec.place_file(CONF / "gone.json", b"gone\n")
out = rec.take_back(keep=lambda item: item["what"].endswith("kept.json"))
by_name = {o["what"].rsplit("/", 1)[1]: o["status"] for o in out}
S.check("keep: the item it names stays listed and its file is untouched",
        by_name.get("kept.json") == "kept" and (CONF / "kept.json").read_bytes() == b"keep\n"
        and "~/.config/pocketside/kept.json" in [i["what"] for i in rec.items()], out)
S.check("keep: the other item is taken back", by_name.get("gone.json") == "gone" and not (CONF / "gone.json").exists(),
        out)

# ---------- keep_paths: the sweep leaves those paths; the rest of the table goes
section()
rec.place_file(CONF / "settings.json", b"{}\n")
STATE.mkdir(parents=True, exist_ok=True)
(STATE / "events.log").write_text("started\n")
(STATE / "screen.json").write_text("{}\n")
out = rec.take_back(keep_paths=[os.path.realpath(STATE / "events.log")])
S.check("keep_paths: the path named there stays; the other entry of the table goes",
        (STATE / "events.log").exists() and not (STATE / "screen.json").exists(), out)

# ---------- a phone item that was left stays listed, as a failed one does
section()
rec.add("phone-folder", "the phone's Pocketside folder", side="phone")
out = rec.take_back(handlers={"phone-folder": lambda item: ("left", "The phone still holds its folder.")})
S.check("phone: an item that was left on the phone stays listed", st(out) == ["left"] and len(rec.items()) == 1, out)
out = rec.take_back(handlers={"phone-folder": lambda item: ("gone", "")})
S.check("phone: a later run that finds it gone takes it off the list", st(out) == ["gone"] and rec.items() == [], out)

# ---------- sweep false: the program's own entries stay while a service runs; the next walk removes them
section()
STATE.mkdir(parents=True, exist_ok=True)
(STATE / "events.log").write_text("started\n")
out = rec.take_back(sweep=False)
S.check("sweep: with sweep false the program's entries stay", (STATE / "events.log").exists(), out)
out = rec.take_back()
S.check("sweep: a walk that sweeps removes them", not (STATE / "events.log").exists(), out)

# ---------- a folder of ours takes its table entries with it, and not while sweep is false
section()
held = CACHE / "held"
rec.place_folder(held)
(held / "index.json").write_text("{}")
(held / f"{HEX}.held").write_bytes(b"waiting")
def held_status(out):
    return {o["what"]: o["status"] for o in out}.get("~/.cache/pocketside/held")


out = rec.take_back(sweep=False)
S.check("folder sweep: with sweep false the folder keeps the program's index",
        (held / "index.json").exists() and held_status(out) == "left", out)
out = rec.take_back()
S.check("folder sweep: a sweeping walk takes the index, keeps the waiting file, and the folder stays listed",
        not (held / "index.json").exists() and (held / f"{HEX}.held").exists() and held_status(out) == "left", out)

# ---------- the sweep never takes a waiting file in held/, whether or not the index can be read
section()
held = CACHE / "held"
held.mkdir(parents=True)
(held / f"{HEX}.held").write_bytes(b"waiting")
(held / "index.json").write_text("{not json")
out = rec.take_back()
S.check("held: a waiting file stays when the index is broken; the index itself goes",
        (held / f"{HEX}.held").read_bytes() == b"waiting" and not (held / "index.json").exists(), out)
section()
held = CACHE / "held"
held.mkdir(parents=True)
(held / f"{HEX}.held").write_bytes(b"waiting")
out = rec.take_back()
S.check("held: a waiting file stays when the index is missing too", (held / f"{HEX}.held").exists(), out)

# ---------- the sweep never takes this computer's adb key
section()
adb = CONF / "adb/.android"
adb.mkdir(parents=True)
(adb / "adbkey").write_text("key\n")
(adb / "adbkey.pub").write_text("pub\n")
out = rec.take_back()
S.check("adb key: the walk takes neither adbkey nor adbkey.pub (the phone's step does, once the phone forgot it)",
        (adb / "adbkey").exists() and (adb / "adbkey.pub").exists(), out)
S.finish()
