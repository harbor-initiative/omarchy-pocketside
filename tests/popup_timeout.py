# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A pop-up whose bus does not answer is given up after a few seconds, and the log says so."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"bus": str(L.FAKE / "bus_slow.py")}).start()
try:
    box.cli("locked", "no")
    r = box.cli("say", text="A sentence for the pop-up.\n")
    L.check("say answers at once while the bus is silent", r.returncode == 0, r.stdout)
    ok = L.until(15, lambda: "pop-ups are off: bus_slow" in box.log())
    L.check("a pop-up the bus does not answer is given up, and the log says so", bool(ok), box.log()[-200:])
finally:
    box.close()
L.finish()
