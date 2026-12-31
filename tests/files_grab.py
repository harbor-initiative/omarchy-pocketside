# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A photo grabbed while the computer locks in between is kept in the From phone folder, not copied while locked, and
said once unlocked, also when the list of waiting answers is full and no card can be made."""
import json
import secrets
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(HERE / "_files_limits.py")
BUS = str(HERE / "_alerts_bus.py")
PHOTO = secrets.token_bytes(24 << 20)           # made-up bytes; large, so that the lock lands during the transfer
SAID = "Saved in your From phone folder."


def said(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


root = Path(tempfile.mkdtemp(prefix="pk-w2e-grab-"))
try:
    (root / "photos").mkdir()
    (root / "files").mkdir()
    b = P.box(settings={"folders": {"photos": str(root / "photos"), "files": str(root / "files")}},
              stand_ins={"files": LIMITS, "bus": BUS}, env={"PK_LIMITS": json.dumps({"WAITING_MAX": 1})},
              options=("photos",))
    try:
        ph = P.connect(b)
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        ph.stock["img:1"] = ("made-up.jpg", "image/jpeg", PHOTO)
        started, go = threading.Event(), threading.Event()
        real_get = ph.verb_get

        def held_get(m):                                    # the transfer waits halfway until the lock has landed
            started.set()
            go.wait(10)
            return real_get(m)
        ph.verb_get = held_get
        data = b"made-up bytes\n"
        app.items = [({"name": "held.bin", "mime": "application/octet-stream", "size": len(data)}, data)]
        app.offer(secrets.token_hex(16), "files", 1)
        L.until(10, lambda: len((b.state() or {}).get("ask", [])) == 1)     # the list of waiting answers is full

        b.command(["photo", "grab"])
        L.until(10, lambda: started.is_set())
        b.cli("locked", "yes")                                              # the lock lands during the transfer
        go.set()
        kept = root / "photos" / "From phone" / "made-up.jpg"
        L.until(60, lambda: kept.exists())
        time.sleep(1)
        b.cli("locked", "no")
        L.until(15, lambda: SAID in said(b))
        time.sleep(1)
        L.check("a photo grabbed while locked is kept, whole, in the From phone folder",
                kept.exists() and kept.read_bytes() == PHOTO, kept.stat().st_size if kept.exists() else None)
        L.check("a photo grabbed while locked is not copied: the copy's line is not said",
                "copied" not in said(b).lower(), said(b)[-300:])
        L.check("a photo kept while the list is full is said once unlocked, as a line without a card",
                SAID in said(b) and said(b).count(SAID) == 1, said(b)[-300:])
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
