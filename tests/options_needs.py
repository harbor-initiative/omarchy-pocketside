# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option's `needs`: an option that needs another that is off is broken and says so; switching it on needs the
other on first; switching the other off needs this one off first."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

root = L.make_options(tempfile.mkdtemp(prefix="options-needs-"))
box = L.Box(settings={"on": {"apps": True}}, patch={"parts.OPTIONS_DIR": str(root)}).start()
try:
    s = box.wait_state(lambda s: s is not None, 8)
    L.check("needs: apps is on while lock is off: apps is broken", bool(s) and "apps" in s["broken"], s and s["broken"])
    L.check("needs: the log says what is missing", "option apps is broken: needs" in box.log())
    r = box.cli("option", "apps", "on")
    L.check("needs: apps on without lock is refused, with the sentence, exit 1", r.returncode == 1
            and r.stdout.strip() == "apps needs lock first. Turn that on first.", r.stdout)
    r = box.cli("option", "lock", "on")
    L.check("needs: lock on is accepted, exit 0", r.returncode == 0, r.stdout)
    r = box.cli("option", "lock", "off")
    L.check("needs: lock off while apps is on is refused, with the sentence, exit 1", r.returncode == 1
            and r.stdout.strip() == "apps needs lock. Turn that off first.", r.stdout)
    box.stop()
    box.proc = None
    box.start()
    s = box.wait_state(lambda s: "apps" in s["ready"] and "lock" in s["ready"], 8)
    L.check("needs: a new run with lock on loads apps after lock", bool(s), s and s["ready"])
finally:
    box.close()
L.finish()
