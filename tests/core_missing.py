# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The core runs without each of the modules that the others build (quick): a missing one, or one that fails on
import, is logged once and its names are missing from ready; the link, the commands and the state work."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

def service_without(box, name):
    """Starts the service from a copy of service/ with this one module taken away: the copy has its own launcher, so
    the module is really missing there and the repository's files stay as they are."""
    root = Path(box.dir) / "copy"
    shutil.copytree(L.SERVICE, root / "service", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "service" / f"{name}.py").unlink(missing_ok=True)
    (root / "tests").mkdir()
    for f in ("_service.py", "_trace.py"):
        shutil.copy(L.HERE / f, root / "tests" / f)
    patch = dict(box.patch, stand_ins=box.stand_ins, broken=box.broken)
    box.proc = subprocess.Popen([sys.executable, "-I", str(root / "tests" / "_service.py"), json.dumps(patch)],
                                env=box.env, stdout=subprocess.DEVNULL, stderr=open(box.dir / "stderr", "a"))
    L.until(10, box.up)
    return box

MODULES = ("alerts", "alerting", "files", "share", "page")     # screen is in this package: it is not missing

for name in MODULES:
    box = service_without(L.Box(), name)
    try:
        s = box.wait_state(lambda s: s["ready"] is not None, 8)
        L.check(f"{name} missing: the service is up and publishes its state", bool(s))
        L.check(f"{name} missing: it is logged once, as missing", box.log().count(f"{name} is off: missing") == 1,
                box.log().count(f"{name} is off: missing"))
        p = L.Peer(box).dial()
        L.check(f"{name} missing: the link still connects", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
        p.close()
    finally:
        box.close()

box = L.Box(broken=["screen"]).start()
try:
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    L.check("a module that fails on import: the service is up", bool(s))
    L.check("a module that fails on import: logged by its kind of error",
            "screen is off: ValueError" in box.log())
    L.check("a module that fails on import: its names are not ready", bool(s) and "screen" not in s["ready"])
finally:
    box.close()

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: "screen" in (s.get("ready") or []), 8)
    L.check("a module that is there: its names are ready", bool(s) and "sound" in s["ready"], s and s["ready"])
    L.check("a module that is there: it is not logged as off", "screen is off" not in box.log())
finally:
    box.close()
L.finish()
