# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Link.loaded(side) gives the bridge only loaded options with phone true, and the app only those with app true."""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-hello-"))
FIELDS = {
    "lock": {"phone": True, "app": False},
    "apps": {"phone": True, "app": True},
    "camera": {"phone": False, "app": False},
    "kit": {"phone": False, "app": True},
}
for name, flags in FIELDS.items():
    folder = ROOT / name
    folder.mkdir(mode=0o700)
    (folder / "option.json").write_text(json.dumps({"name": name, "title": name, "says": f"The {name} option.",
                                                     "needs": [], "programs": [], "packages": [],
                                                     "android": [34, 37], "root": False, "tested": "", **flags}))
    (folder / "__init__.py").write_text("from parts import Part\n\n\nclass Option(Part):\n    pass\n")

box = L.Box(settings={"on": {name: True for name in FIELDS}},
            stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    bridge = L.Peer(box, who="bridge").dial()
    hello = L.until(8, lambda: next((m for m in bridge.seen if m.get("do") == "hello"), None))
    L.check("the bridge hello carries the loaded options with phone true, and no others",
            bool(hello) and hello.get("options") == ["apps", "lock"], hello)
    L.check("a phone:false option never reaches the bridge",
            bool(hello) and not {"camera", "kit"} & set(hello.get("options", [])), hello)
    bridge.close()

    app = L.Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    ahello = L.until(8, lambda: next((m for m in app.seen if m.get("do") == "hello"), None))
    L.check("the app hello carries the loaded options with app true, and no others",
            bool(ahello) and ahello.get("options") == ["apps", "kit"], ahello)
    L.check("a phone-only option never reaches the app",
            bool(ahello) and "lock" not in ahello.get("options", []), ahello)
    app.close()
finally:
    box.close()
L.finish()
