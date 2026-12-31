#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A relative XDG variable is ignored everywhere in setup, as service/common.py ignores it: the folder is the default
under the home folder, and nothing is made relative to the working folder. The one named place outside Pocketside's
folders that depends on a variable is the Omarchy window-rules file, under XDG_STATE_HOME."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
os.environ["XDG_STATE_HOME"] = "relative/state"
os.environ["XDG_DATA_HOME"] = "also/relative"
sys.path.insert(0, str(HERE.parent / "setup"))
import own  # noqa: E402
import placed  # noqa: E402

home = box.home
LUA = home / ".local/state/omarchy/toggles/hypr/pocketside.lua"
roots = own._roots()
S.check("xdg relative: the top folders are the defaults under home, as common.py gives them",
        roots["STATE"] == os.path.realpath(home / ".local/state/pocketside")
        and roots["DATA"] == os.path.realpath(home / ".local/share/pocketside"), roots)
S.check("xdg relative: the Omarchy rules file is the one under the default state folder",
        own._joined(LUA) in own._outside_places()["file"], sorted(own._outside_places()["file"]))
rec = placed.Record()
S.check("xdg relative: the rules file is placed where the default says, not beside the working folder",
        rec.place_file(LUA, b"-- rules\n") == "placed" and LUA.read_bytes() == b"-- rules\n"
        and not os.path.exists(os.path.join(os.getcwd(), "relative")))
S.finish()
