#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The helper's start at sign-in: enabling the unit links it into the sign-in target's folder, and the record holds the
link. Disabling the unit takes the link back, which is what uninstall relies on."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402
import _stand_setup as SS  # noqa: E402

box = B.SetupBox()
src = box.src
LINK = box.home / ".config/systemd/user/graphical-session.target.wants/pocketside.service"
UNIT = box.home / ".config/systemd/user/pocketside.service"

box.fresh()
box.phone_set(pairing=[{"address": "192.0.2.10:37003"}])
code, text = B.child(src, "", 0, stdin="123456\n\n")
S.check("the full run ends with the link in place", code == 0 and LINK.is_symlink(), (code, text.strip()[-200:]))
S.check("the link points at the unit", LINK.is_symlink() and LINK.resolve() == UNIT.resolve(),
        str(LINK.readlink()) if LINK.is_symlink() else None)
records = list(box.home.rglob("placed.json"))
RECORDED = "~/.config/systemd/user/graphical-session.target.wants/pocketside.service"
S.check("the record holds the link", any(RECORDED in p.read_text() for p in records),
        [str(p) for p in records][:2])

old_home = os.environ.get("HOME")
os.environ["HOME"] = str(box.home)
try:
    SS.systemctl(["--user", "disable", "pocketside.service"])
finally:
    if old_home is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = old_home
S.check("disable takes the link back", not LINK.is_symlink() and not LINK.exists())

box.cleanup()
S.finish()
