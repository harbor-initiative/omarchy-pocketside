# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The version: service/version.py and manifest.json are the same number; the state says it; the protocol
number is the one the first line carries. The manifest is the repository's, or the file POCKETSIDE_MANIFEST names."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

sys.path.insert(0, str(L.SERVICE))
import version  # noqa: E402

manifest = Path(os.environ["POCKETSIDE_MANIFEST"]) if os.environ.get("POCKETSIDE_MANIFEST") else L.SRC / "manifest.json"
if manifest.exists():
    found = json.loads(manifest.read_text()).get("version")
    L.check("version.py and manifest.json have the same version", found == version.VERSION, (found, version.VERSION))
else:
    L.check("a manifest.json is there to compare with (POCKETSIDE_MANIFEST names it)", False, str(manifest.name))
L.check("the protocol number is 1", version.PROTO == 1)

box = L.Box().start()
try:
    s = box.wait_state(lambda s: s.get("version"), 8)
    L.check("the state says the version and the protocol", bool(s) and s["version"] == version.VERSION
            and s["proto"] == version.PROTO)
finally:
    box.close()
L.finish()
