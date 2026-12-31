#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The program's top folders: never items of the record; made private (0700), and the state folder, which holds the
record, made private even when it already existed as 0755; a top folder outside the home folder is still a top folder,
made and used as one."""
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
# the data folder is set outside the home folder before the service's folders are read; its parent exists, as a
# parent outside the home folder is never made by this tool
outside_base = box.root / "outside"
outside_base.mkdir()
os.environ["XDG_DATA_HOME"] = str(outside_base)
import own  # noqa: E402
import placed  # noqa: E402

roots = own._roots()


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def attempt(fn):
    """The result of fn, or the sentence it was refused with, so that every check still reports by name."""
    try:
        return fn()
    except (placed.Refused, KeyError) as e:
        return f"refused: {getattr(e, 'text', e)}"[:70]


# the state folder already exists and is not private, as an older install may leave it
state = Path(roots["STATE"])
state.mkdir(parents=True, mode=0o755)
os.chmod(state, 0o755)

# a file in each top folder that the record may hold
rec = placed.Record()
leaves = {"CONFIG": "settings.json", "STATE": "screen.json", "CACHE": "held/index.json", "DATA": "notes.json"}
placed_in = {n: attempt(lambda n=n: rec.place_file(Path(roots[n]) / leaves[n], b"{}\n")) for n in leaves}
S.check("roots: a file in each top folder is placed", set(placed_in.values()) == {"placed"}, placed_in)

# the top folders are not items of the record; a file in them is
root_names = {own.display(v) for v in roots.values()}
items = [i["what"] for i in rec.items()]
S.check("roots: no top folder is an item of the record", not set(items) & root_names, sorted(set(items) & root_names))

# every top folder is private, 0700, including the state folder that already existed as 0755
bad = {}
for n in leaves:
    folder = roots.get(n)
    if folder is None or not os.path.isdir(folder):
        bad[n] = "missing"
    elif mode(folder) != 0o700:
        bad[n] = oct(mode(folder))
S.check("roots: the top folders are private, 0700 (the state folder too, though it existed as 0755)", not bad, bad)

# the data folder outside the home folder is a top folder, and is used as one
S.check("roots: the data folder outside the home folder is still one of the top folders",
        roots.get("DATA") == os.path.realpath(outside_base / "pocketside"), roots.get("DATA"))
S.check("roots: a file in that folder is placed", placed_in["DATA"] == "placed", placed_in["DATA"])

S.finish()
