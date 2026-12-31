# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Before setup has made the certificates, the service asks for setup and says so (quick)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(keys=False).start()
try:
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "setup", 8)
    L.check("no certificates yet: needs asks for setup", bool(s), s and s.get("needs"))
    L.check("and says what to do", bool(s) and s["needs"]["text"] == "Set up Pocketside."
            and s["needs"]["action"] == "setup" and s["needs"]["label"] == "Set up")
    L.check("the service runs while it waits", box.command(["status"])[0])
finally:
    box.close()
L.finish()
