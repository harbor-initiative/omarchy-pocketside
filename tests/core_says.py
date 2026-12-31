# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The switches of the core have one text everywhere: what the panel shows (bar/i18n/en.json, switch.<name>.says) is
word for word what settings.CORE_SAYS says."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import settings  # noqa: E402

catalog = json.loads((HERE.parent / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
L.check("every switch of the core has its sentence", sorted(settings.CORE_SAYS) == sorted(settings.CORE),
        sorted(settings.CORE_SAYS))
for name, says in settings.CORE_SAYS.items():
    shown = catalog.get("switch.%s.says" % name)
    L.check("the panel says of %s what the settings say" % name, shown == says, shown)
L.finish()
