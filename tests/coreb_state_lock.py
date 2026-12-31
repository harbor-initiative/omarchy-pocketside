#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""While the computer is locked the alerts state names no silenced app, but the silenced settings themselves are kept
and show again after the unlock."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import alerts  # noqa: E402

saved = {"paused_until": None, "silenced": [{"pkg": "com.example.chat", "app": "Secret app"}]}
m = alerts.Alerts(saved, locked=True)
s = m.state()
L.check("locked alerts state has no rows and no silenced app names",
        s["alerts"] == [] and s["silenced"] == [], s)
L.check("the silenced app is still kept in settings for after the unlock",
        m.settings()["silenced"] == saved["silenced"], m.settings())
m.set_locked(False)
s = m.state()
L.check("after the unlock the silenced app is named in state again",
        s["silenced"] == saved["silenced"], s)
L.finish()
