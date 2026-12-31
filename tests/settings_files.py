# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The settings file: a change that cannot be written is held and said so, and written again once it can; a file that
cannot be read is kept aside, not written over; a settings lock held by another program does not freeze the service."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

HELD = "That couldn't be saved. It holds until Pocketside restarts."


def held_until_it_can_be_written():
    box = L.Box()
    box.config.mkdir(parents=True, exist_ok=True)
    os.mkdir(box.config / "settings.lock")          # the lock cannot be opened: the write fails as it would on a full disk
    box.start()
    try:
        r = box.cli("set", "size", "large")
        L.check("a setting that cannot be written: the answer says it holds", r.stdout.strip() == HELD, r.stdout)
        r = box.cli("option", "keys", "on")
        L.check("a switch that cannot be written: the answer says it holds, and the switch is on in the state",
                r.stdout.strip() == HELD and ((box.state() or {}).get("on") or {}).get("keys") is True,
                (r.stdout, (box.state() or {}).get("on")))
        L.check("nothing was written while the folder is read-only",
                not (box.config / "settings.json").exists() or "large" not in (box.config / "settings.json").read_text())
        os.rmdir(box.config / "settings.lock")
        r = box.cli("set", "quality", "high")
        saved = json.loads((box.config / "settings.json").read_text())
        L.check("once it can be written: the held change and the new one are both written",
                r.returncode == 0 and saved.get("size") == "large" and saved["on"].get("keys") is True
                and saved.get("quality") == "high", saved)
    finally:
        box.close()


def unreadable_kept_aside():
    box = L.Box()
    box.config.mkdir(parents=True, exist_ok=True)
    (box.config / "settings.json").write_text("{not json")
    box.start()
    try:
        L.check("an unreadable settings file is kept aside", (box.config / "settings.json.bad").read_text()
                == "{not json", os.listdir(box.config))
        box.cli("set", "size", "large")
        saved = json.loads((box.config / "settings.json").read_text())
        L.check("the next change writes a readable file and does not write over the one kept aside",
                saved.get("size") == "large" and (box.config / "settings.json.bad").read_text() == "{not json")
    finally:
        box.close()


def lock_held_elsewhere():
    box = L.Box()
    box.config.mkdir(parents=True, exist_ok=True)
    holder = subprocess.Popen([sys.executable, "-I", "-c",
                               "import fcntl,sys,time;f=open(sys.argv[1],'a');fcntl.flock(f,fcntl.LOCK_EX);"
                               "print('held',flush=True);time.sleep(25)", str(box.config / "settings.lock")],
                              stdout=subprocess.PIPE, text=True)
    holder.stdout.readline()
    box.start()
    try:
        t0 = time.monotonic()
        r = box.cli("set", "size", "large")
        took = time.monotonic() - t0
        L.check("the settings lock held elsewhere: the answer comes in time, and says it holds",
                r.stdout.strip() == HELD and took < 2, (r.stdout, round(took, 2)))
        r = box.cli("status")
        L.check("the service still answers while the lock is held", r.returncode in (0, 1), r.stdout[:80])
    finally:
        holder.kill()
        holder.wait()
        box.close()


def newer_file_keeps_its_version():
    box = L.Box()
    box.config.mkdir(parents=True, exist_ok=True)
    (box.config / "settings.json").write_text(json.dumps({"v": 3, "size": "auto", "from_later": 1}))
    box.start()
    try:
        box.cli("set", "size", "large")
        saved = json.loads((box.config / "settings.json").read_text())
        L.check("a settings file from a newer version: the next change keeps its version and its keys",
                saved.get("v") == 3 and saved.get("from_later") == 1 and saved.get("size") == "large", saved)
    finally:
        box.close()


held_until_it_can_be_written()
unreadable_kept_aside()
lock_held_elsewhere()
newer_file_keeps_its_version()
L.finish()
