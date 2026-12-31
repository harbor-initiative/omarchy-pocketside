#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A locked=no file left by a previous run is not trusted: before parts are built the stale file is removed, so the
alerts model starts locked and publishes no silenced app name; after the bar says unlocked the kept settings show."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")})
run = box.run_dir / "pocketside"
run.mkdir(mode=0o700)
(run / "locked").write_text("no")                 # stale note from a previous run
box.state_dir.mkdir(parents=True)
saved = [{"pkg": "com.example.chat", "app": "Secret app"}]
(box.state_dir / "alerts.json").write_text(json.dumps({"paused_until": None, "silenced": saved}))
box.start()
try:
    s = box.wait_state(lambda s: s is not None, 8)
    L.check("with a stale locked=no file, the new run publishes locked true and no silenced name",
            bool(s) and s["locked"] is True and s["alerts"] == [] and s["silenced"] == [], s)
    box.command(["locked", "no"])
    s = box.wait_state(lambda s: s.get("silenced") == saved, 5)
    L.check("after the bar says unlocked, the silenced settings are still there and are named again",
            bool(s) and s["silenced"] == saved, box.state() and box.state().get("silenced"))
finally:
    box.close()
L.finish()
