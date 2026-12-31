# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option that cannot load is named in `broken` and logged by its kind of error; the others still load."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

root = L.make_options(tempfile.mkdtemp(prefix="options-broken-"))
box = L.Box(settings={"on": {"lock": True, "search": True, "judge": True}},
            stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(root)}).start()
try:
    s = box.wait_state(lambda s: "lock" in s["ready"], 8)
    L.check("a broken option does not stop the others: lock is ready", bool(s))
    L.check("broken: the two that fail are named in broken", bool(s) and s["broken"] == ["judge", "search"],
            s and s["broken"])
    L.check("broken: an option.json naming another option is logged as broken",
            "option search is broken: ValueError" in box.log())
    L.check("broken: a package that fails on import is logged by its kind of error",
            "option judge is broken: ValueError" in box.log())
    ok, mods = box.command(["modules"])
    L.check("broken: the failed packages are not left in the running service",
            ok and "option_judge" not in mods and "option_search" not in mods, mods)
finally:
    box.close()
L.finish()
