#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's own running window holds a switch/restart; a running app window does not, so switching its option off
is accepted and stop() closes it."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import screen  # noqa: E402

p = object.__new__(screen.Part)
p.session, p.app = None, None
L.check("no window: hold is nothing", p.hold() is None, p.hold())
p.session, p.app = {"app": None}, None
L.check("the phone's own running window holds a switch",
        p.hold() == "The phone's window is open: close it first.", p.hold())
wish = {"alert": "test-boot:1", "seen": "1.c1", "package": "com.example.chat"}
p.session, p.app = {"app": wish}, wish
L.check("a running app window does not hold a switch", p.hold() is None, p.hold())
p.session, p.app = {"app": wish}, None
L.check("an app-window session still running while its wish clears does not hold a switch", p.hold() is None,
        p.hold())
p.session, p.app = {"over": None}, wish
L.check("an app wish with a session that does not carry the app key does not hold a switch", p.hold() is None,
        p.hold())
L.finish()
