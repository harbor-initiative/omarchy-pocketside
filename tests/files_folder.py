# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A save into a From phone folder whose base folder is gone (deleted, or its drive pulled) writes nothing and makes
no folder: the person is told the folder is not there (the sentence says so), not that the folder is not writable."""
import json
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

BUS = str(HERE / "_alerts_bus.py")
GONE = "The From phone folder is not there. Check that its drive is connected."
DATA = b"made-up bytes for a folder that is gone\n"


def said(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


root = Path(tempfile.mkdtemp(prefix="pk-w2e-gone-"))
try:
    (root / "files").mkdir()
    b = P.box(settings={"folders": {"files": str(root / "files")}}, stand_ins={"bus": BUS})
    try:
        P.connect(b)
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        app.items = [({"name": "gone.bin", "mime": "application/octet-stream", "size": len(DATA)}, DATA)]
        app.offer(secrets.token_hex(16), "files", 1)
        L.until(10, lambda: (b.state() or {}).get("ask"))
        n = b.state()["ask"][0]["n"]
        shutil.rmtree(root / "files")                             # the folder the person chose is gone
        b.command(["ask", "yes", str(n)])
        L.until(15, lambda: GONE in said(b) or (root / "files").exists())
        time.sleep(1)
        L.check("a save into a From phone folder whose base is gone says so, writes nothing, and makes no folder",
                GONE in said(b) and not (root / "files").exists() and "writable" not in said(b),
                (said(b)[-240:], (root / "files").exists()))
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
