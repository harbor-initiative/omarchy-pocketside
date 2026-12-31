# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option that cannot be read at each of several readings is kept in the broken list once: the list is not
a log and does not grow with each reading."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import parts  # noqa: E402

p = parts.Parts.__new__(parts.Parts)        # only the list is needed; the rest of the parts is not built
p.broken = []
for _ in range(5):
    p.mark_broken("add")
p.mark_broken("screen")
L.check("a name is kept once however often it is marked broken", p.broken == ["add", "screen"], p.broken)
L.finish()
