#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Service.tell sends no pop-up while the computer is locked or its lock is unknown; after the bar says unlocked it
shows normally, and a locked computer again suppresses it."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()


def rows():
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


try:
    L.check("the service is up", bool(box.wait_state(lambda s: s is not None, 8)))
    r = box.cli("say", text="Locked pop-up.\n")
    time.sleep(0.5)
    L.check("say while the lock is unknown shows no pop-up",
            r.returncode == 0 and rows() == [], (r.returncode, rows()))
    box.command(["locked", "no"])
    r = box.cli("say", text="Open pop-up.\n")
    row = L.until(5, lambda: next((x for x in rows() if x["body"] == "Open pop-up."), None))
    L.check("say after the unlock shows its pop-up", r.returncode == 0 and bool(row), (r.returncode, rows()))
    before = len(rows())
    box.command(["locked", "yes"])
    r = box.cli("say", text="Locked again.\n")
    time.sleep(0.5)
    L.check("say while locked again shows no pop-up", r.returncode == 0 and len(rows()) == before, rows()[before:])
finally:
    box.close()
L.finish()
