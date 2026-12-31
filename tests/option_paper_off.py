# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: paper is not loaded, its name is not ready, it holds no state key, its command is not taken and
it makes no scratch folder."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: paper's package is not loaded", ok and "option_paper" not in mods, mods)
    L.check("off: paper is not ready", bool(s) and "paper" not in s["ready"], s and s["ready"])
    L.check("off: the state has no paper key", bool(s) and "paper" not in s, s and sorted(s))
    ok, text = box.command(["paper", "make"])
    L.check("off: paper's command is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no scratch folder is made", not (box.dir / "cache" / "pocketside" / "paper").exists())
finally:
    box.close()
L.finish()
