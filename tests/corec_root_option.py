# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Root options: read_option checks `root`; Part.installed() defaults True; a root option without its system files
cannot be switched on and is not ready nor started; with it, on loads; a fault in installed() means not installed; calls
is not ready while rule_missing; a non-bool root is a broken option."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

READ = Path(tempfile.mkdtemp(prefix="corec-root-json-"))
parts.OPTIONS_DIR = READ


def spec(name, **fields):
    folder = READ / name
    folder.mkdir(mode=0o700, exist_ok=True)
    d = {"name": name, "needs": [], "programs": [], "packages": [], **fields}
    (folder / "option.json").write_text(json.dumps(d))


spec("defaults")
d = parts.read_option("defaults")
L.check("root defaults to False", d["root"] is False, d)
for flag in (True, False):
    spec(f"flag_{flag}", root=flag)
    L.check(f"root {flag} is kept", parts.read_option(f"flag_{flag}")["root"] is flag)
for bad in ("yes", "no", 1, 0, None, [], {}):
    name = f"bad_root_{type(bad).__name__}"
    spec(name, root=bad)
    try:
        parts.read_option(name)
        got = None
    except ValueError as e:
        got = str(e)
    L.check(f"root of type {type(bad).__name__} is a broken option", got == "root", got)

ROOT = Path(tempfile.mkdtemp(prefix="corec-root-"))
CALLS = ROOT / "calls"
CALLS.mkdir(mode=0o700)
(CALLS / "option.json").write_text(json.dumps({
    "name": "calls", "title": "Calls", "says": "The calls option.", "phone": False, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": True, "tested": ""}))
(CALLS / "__init__.py").write_text(
    "from pathlib import Path\n"
    "import os\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    def __init__(self, svc):\n"
    "        super().__init__(svc)\n"
    "        self.rule_missing = (Path(os.environ['FAKE_DIR']) / 'rule_missing').exists()\n"
    "        self.started = False\n"
    "    def installed(self):\n"
    "        return not self.rule_missing and (Path(os.environ['FAKE_DIR']) / 'calls_installed').exists()\n"
    "    def names(self):\n"
    "        return ['calls']\n"
    "    def need(self):\n"
    "        if self.rule_missing:\n"
    "            return {'code': 'sound_rule_missing', 'text': \"Calls aren't set up on this computer: the sound rule is missing.\",\n"
    "                    'action': 'setup', 'label': 'Set up'}\n"
    "        return None\n"
    "    def start(self):\n"
    "        self.started = True\n"
    "    def state(self):\n"
    "        return {'calls': {'started': self.started}}\n")
INTERNET = ROOT / "internet"
INTERNET.mkdir(mode=0o700)
(INTERNET / "option.json").write_text(json.dumps({
    "name": "internet", "title": "Internet", "says": "The internet option.", "phone": False, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": True, "tested": ""}))
(INTERNET / "__init__.py").write_text(
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    def installed(self):\n"
    "        raise ValueError('made to fail')\n"
    "    def names(self):\n"
    "        return ['internet']\n")

# without its files a root option is refused, is not ready and not started
box = L.Box(settings={"on": {"calls": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    s = box.wait_state(lambda s: "calls" not in s.get("ready", []) and s.get("on") is not None, 8)
    L.check("a root option on without its files is not ready", bool(s) and "calls" not in s["ready"]
            and "calls" not in s["broken"], (s and s.get("ready"), s and s.get("broken")))
    L.check("a root option without its files is not started", bool(s) and (s.get("calls") or {}).get("started") is False,
            s and s.get("calls"))
finally:
    box.close()

box = L.Box(settings={"on": {}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    before = (box.config / "settings.json").read_text()
    r = box.cli("option", "calls", "on")
    L.check("switching on a root option without its system files is refused with its title and command",
            r.returncode == 1
            and r.stdout.strip() == "Calls needs its system files. Run: sudo pocketside system calls",
            (r.returncode, r.stdout))
    L.check("the refused switch writes nothing", (box.config / "settings.json").read_text() == before)
    r = box.cli("option", "internet", "on")
    L.check("a fault in installed() means not installed: the switch is refused",
            r.returncode == 1
            and r.stdout.strip() == "Internet needs its system files. Run: sudo pocketside system internet",
            (r.returncode, r.stdout))
    L.until(3, lambda: "internet failed in installed (ValueError)" in box.log())
    L.check("a fault in installed() is a part_fault", "internet failed in installed (ValueError)" in box.log(),
            box.log()[-300:])
finally:
    box.close()

# with its system files a root option loads, starts and is ready
box = L.Box(settings={"on": {"calls": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
(box.fake_dir / "calls_installed").write_text("")
# the marker was made after start: restart the service on the same folders
box.stop()
box.proc = None
box.start()
try:
    s = box.wait_state(lambda s: "calls" in s.get("ready", []), 8)
    L.check("a root option with its system files is ready and started",
            bool(s) and "calls" in s["ready"] and (s.get("calls") or {}).get("started") is True,
            (s and s.get("ready"), s and s.get("calls")))
finally:
    box.close()

# calls is not ready while rule_missing
box = L.Box(settings={"on": {"calls": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
(box.fake_dir / "calls_installed").write_text("")
(box.fake_dir / "rule_missing").write_text("")
box.stop()
box.proc = None
box.start()
try:
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "sound_rule_missing", 8)
    L.check("calls is not ready while rule_missing and its need says so",
            bool(s) and "calls" not in s["ready"]
            and (s.get("needs") or {}).get("code") == "sound_rule_missing",
            (s and s.get("ready"), s and s.get("needs")))
finally:
    box.close()

# a loaded root option whose installed() faults: never ready, not broken, a part_fault
box = L.Box(settings={"on": {"internet": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    s = box.wait_state(lambda s: "internet" not in s.get("ready", []) and "on" in s, 8)
    L.check("a loaded root option whose installed() faults is not ready and not broken",
            bool(s) and "internet" not in s["ready"] and "internet" not in s["broken"],
            (s and s.get("ready"), s and s.get("broken")))
    L.until(3, lambda: "internet failed in installed (ValueError)" in box.log())
    L.check("its installed() fault is a part_fault", "internet failed in installed (ValueError)" in box.log(),
            box.log()[-300:])
finally:
    box.close()
L.finish()
