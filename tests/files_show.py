# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Show in folder on a saved file, with a file manager that answers on the session bus: the file manager is asked to show
the file, and the computer opens no folder of its own."""
import json
import secrets
import sys
import tempfile
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(HERE / "_files_limits.py")
OK_BUS = str(HERE / "_files_bus_ok.py")
DATA = b"made-up bytes for the folder\n"


def rows(b):
    p = b.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


root = Path(tempfile.mkdtemp(prefix="pk-w2e-show-"))
try:
    (root / "files").mkdir()
    b = P.box(settings={"folders": {"files": str(root / "files")}}, stand_ins={"bus": OK_BUS})
    try:
        P.connect(b)
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        app.items = [({"name": "shown.bin", "mime": "application/octet-stream", "size": len(DATA)}, DATA)]
        app.offer(secrets.token_hex(16), "files", 1)
        L.until(10, lambda: (b.state() or {}).get("ask"))
        n = b.state()["ask"][0]["n"]
        b.command(["ask", "yes", str(n)])
        saved = root / "files" / "From phone" / "shown.bin"
        L.until(15, lambda: saved.exists())
        L.until(10, lambda: any(a[0] == "Show in folder" for r in rows(b) for a in r.get("actions", [])))
        act = [a for r in rows(b) for a in r.get("actions", []) if a[0] == "Show in folder"][-1]
        b.command(act[1][1:])
        L.until(10, lambda: (b.fake_dir / "showitems.log").exists())
        calls = [json.loads(x) for x in (b.fake_dir / "showitems.log").read_text().splitlines()]
        uri = saved.resolve().as_uri()
        L.check("show in folder: the file manager is asked to show the saved file, and no folder is opened here",
                any(c["method"] == "ShowItems" and c["args"] == [uri] for c in calls) and not b.calls("xdg-open"),
                (calls, b.calls("xdg-open")))
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
