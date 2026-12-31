# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""With the clipboard switch off, nothing reads or writes the clipboard and no watch runs. Turning the switch off while
the watch runs stops that process at once."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "_files_fake"))
import _rec  # noqa: E402


def alive(pid):
    try:
        os.kill(pid, 0)
        return not Path(f"/proc/{pid}/status").read_text().split("State:")[1].split()[0] == "Z"
    except (OSError, IndexError):
        return False


b = P.box()
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    ph = P.connect(b)
    time.sleep(2)
    L.check("switch off: no watch process is started", not (b.fake_dir / "watch.pid").exists())
    _rec.store("regular", b"copied while the switch is off\n", "text/plain;charset=utf-8", False)
    ph.clip_changed("text the phone copied while the switch is off")
    time.sleep(2)
    L.check("switch off: the phone's text is not read", not any(m.get("op") == "read" for m in ph.seen
                                                                 if m.get("do") == "clip"), ph.seen[-3:])
    L.check("switch off: nothing is written to the clipboard", b.calls("wl-copy") == [], b.calls("wl-copy"))
    L.check("switch off: nothing is sent to the phone's clipboard", ph.clip_got == [], len(ph.clip_got))
finally:
    b.close()

b = P.box(options=("clipboard",))
os.environ["FAKE_DIR"] = str(b.fake_dir)
try:
    P.connect(b)
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    pid = int((b.fake_dir / "watch.pid").read_text())
    L.check("switch on: the watch process runs", pid > 0 and alive(pid), pid)
    b.cli("option", "clipboard", "off")
    gone = L.until(5, lambda: not alive(pid))
    L.check("switch turned off while running: the watch process ends", bool(gone), pid)
    time.sleep(1)
    before = len([c for c in b.calls("wl-paste") if c.get("watch")])
    _rec.store("regular", b"copied after the switch went off\n", "text/plain;charset=utf-8", False)
    time.sleep(2)
    after = len([c for c in b.calls("wl-paste") if c.get("watch")])
    L.check("switch turned off while running: nothing is started again", before == after, (before, after))
finally:
    b.close()
L.finish()
