# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""read_option reads phone (default True) and app (default False), and refuses any other type as broken."""
import json
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-option-json-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import parts  # noqa: E402

ROOT = WORK / "options"
ROOT.mkdir()
parts.OPTIONS_DIR = ROOT


def option(name, **fields):
    folder = ROOT / name
    folder.mkdir(exist_ok=True)
    d = {"name": name, "needs": [], "programs": [], "packages": [], **fields}
    (folder / "option.json").write_text(json.dumps(d))


option("defaults")
d = parts.read_option("defaults")
L.check("phone defaults to True and app to False", d["phone"] is True and d["app"] is False, d)

option("bare", phone=True, app=True)
d = parts.read_option("bare")
L.check("phone and app true are kept", d["phone"] is True and d["app"] is True, d)

option("mixed", phone=False, app=False)
d = parts.read_option("mixed")
L.check("phone false and app false are kept", d["phone"] is False and d["app"] is False, d)

for key in ("phone", "app"):
    for bad in ("yes", "no", 1, 0, None, [], {}):
        option(f"bad_{key}_{type(bad).__name__}", **{key: bad})
        try:
            parts.read_option(f"bad_{key}_{type(bad).__name__}")
            got = None
        except ValueError as e:
            got = str(e)
        L.check(f"{key} of type {type(bad).__name__} is a broken option", got == key, got)
L.finish()
