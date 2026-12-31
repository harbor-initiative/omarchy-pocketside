# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The kill check of setup: setup is killed with SIGKILL as one step starts, then run again. After the kill, nothing
Pocketside keeps is on disk without being listed in placed.json. The second run finishes, and afterwards every listed
file exists and every file on disk is listed. Not counted: phone.json and settings.json (written outside the record),
lock files, and the adb key folder, which adb itself fills."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

ROOTS = [".config/pocketside", ".local/share/pocketside", ".local/state/pocketside", ".local/bin/pocketside",
         ".config/systemd/user/pocketside.service",
         ".config/systemd/user/graphical-session.target.wants/pocketside.service",
         ".local/share/applications/pocketside.desktop",
         ".config/omarchy/plugins/harbor-initiative.pocketside", ".config/omarchy/toggles/hypr/pocketside.lua"]
OUTSIDE_RECORD = {"phone.json", "settings.json", "placed.json", "events.log"}
PAIRING = {"pairing": [{"address": "192.0.2.10:37003"}]}


def on_disk(home):
    found = []
    for rel in ROOTS:
        top = home / rel
        if top.is_symlink() or top.is_file():
            found.append(str(top))
        elif top.is_dir():
            found.extend(str(p) for p in top.rglob("*") if p.is_file() or p.is_symlink())
    return found


def record(home):
    path = home / ".local/state/pocketside/placed.json"
    return json.loads(path.read_text())["items"] if path.exists() else []


def absolute(home, what):
    """A record's path: placed.py writes it with ~/ for the home folder."""
    return str(home / what[2:]) if what.startswith("~/") else what


def covered(home, path, items):
    """A file or link is listed when its own path is in the record; a tree covers the files under it. A folder item
    covers nothing: the files in it are listed one by one."""
    for it in items:
        what = absolute(home, it["what"])
        if not what.startswith("/"):
            continue
        if it["kind"] in ("file", "link", "unit") and path == what:
            return True
        if it["kind"] == "tree" and path.startswith(what.rstrip("/") + "/"):
            return True
    return False


def outside_record(p):
    name = Path(p).name
    return name in OUTSIDE_RECORD or name.endswith(".lock") or "/pocketside/adb/" in p


def unlisted(home):
    items = record(home)
    return [p for p in on_disk(home) if not outside_record(p) and not covered(home, p, items)]


def missing(home):
    """Listed files and links that are not on disk."""
    out = []
    for it in record(home):
        if it["kind"] in ("file", "link", "unit") and it["what"].startswith("~/"):
            p = Path(absolute(home, it["what"]))
            if not (p.is_file() or p.is_symlink()):
                out.append(it["what"])
    return out


def check_kill(step, how="kill"):
    """A run stopped at the start of one step: by SIGKILL (how="kill") or by Ctrl+C (how="interrupt"). After it nothing
    is unlisted; the next run finishes, which shows the lock is free."""
    box = B.SetupBox()
    box.fresh()
    box.phone_set(**PAIRING)
    if how == "kill":
        code1, _ = B.child(box.src, "", 0, stdin="123456\n\n", killstep=step)
        S.check(f"killed at the start of {step}", code1 == -9, code1)
    else:
        code1, text1 = B.child(box.src, "", 0, stdin="123456\n\n", intstep=step)
        S.check(f"Ctrl+C at the start of {step}: exit code 130, the sentence, no traceback",
                code1 == 130 and "Setup stopped. What is done stays." in text1 and "Traceback" not in text1,
                (code1, text1.strip()[-160:]))
    leftover = unlisted(box.home)
    S.check(f"after the stop at {step}: nothing on disk is unlisted", not leftover, leftover[:3])
    code2, text2 = B.child(box.src, "", 0, stdin="123456\n\n")
    S.check(f"the run after the stop at {step} finishes", code2 == 0 and "Pocketside is ready" in text2,
            text2.strip()[-200:])
    S.check(f"after the second run after {step}: nothing on disk is unlisted", not unlisted(box.home),
            unlisted(box.home)[:3])
    S.check(f"after the second run after {step}: every listed file is on disk", not missing(box.home),
            missing(box.home)[:3])
    box.cleanup()
