# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A loaded option is in state ready only while its names() returns its name; a loaded option whose names() is empty
is absent from ready and returns when names() gives it again."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-ready-"))
LOCK = ROOT / "lock"
LOCK.mkdir(mode=0o700)
(LOCK / "option.json").write_text(json.dumps({"name": "lock", "title": "Lock", "says": "The lock option.",
                                              "phone": False, "app": False, "needs": [], "programs": [],
                                              "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(LOCK / "__init__.py").write_text(
    "import os\n"
    "from pathlib import Path\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('readyflip',)\n\n"
    "    def names(self):\n"
    "        folder = os.environ.get('FAKE_DIR')\n"
    "        return ['lock'] if folder and (Path(folder) / 'ready_on').exists() else []\n\n"
    "    def command(self, cmd, said):\n"
    "        if cmd == ['readyflip']:\n"
    "            p = Path(os.environ['FAKE_DIR']) / 'ready_on'\n"
    "            if p.exists():\n"
    "                p.unlink()\n"
    "            else:\n"
    "                p.write_text('1')\n"
    "            self.svc.publish()\n"
    "            return True, ''\n"
    "        return super().command(cmd, said)\n")

box = L.Box(settings={"on": {"lock": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    s = box.wait_state(lambda s: s is not None and s.get("ready") is not None, 8)
    L.check("the option is loaded (the switch is on and it is not broken), but names() empty keeps it out of ready",
            bool(s) and s["on"]["lock"] is True and "lock" not in s["broken"] and "lock" not in s["ready"],
            (s and s.get("ready"), s and s.get("broken"), s and s.get("on")))
    ok, _ = box.command(["readyflip"])
    L.check("the loaded option takes its command even while names() is empty", ok)
    s = box.wait_state(lambda s: "lock" in (s.get("ready") or []), 5)
    L.check("when names() returns the name, the loaded option is in ready", bool(s), box.state() and box.state().get("ready"))
    box.command(["readyflip"])
    s = box.wait_state(lambda s: "lock" not in (s.get("ready") or []), 5)
    L.check("when names() returns no name again, it is absent from ready", bool(s),
            box.state() and box.state().get("ready"))
finally:
    box.close()
L.finish()
