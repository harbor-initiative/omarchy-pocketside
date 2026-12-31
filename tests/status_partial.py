# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`pocketside status` answers from a state file that has only its time: every key of the state may be missing, so
the answer is the sentence for no phone, and the command ends with 0 and no traceback."""
import json
import socket
import threading
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box()
box.pocketside_run.mkdir(parents=True, exist_ok=True)
(box.pocketside_run / "state.json").write_text(json.dumps({"time": int(time.time())}))
server = socket.socket(socket.AF_UNIX)
server.bind(str(box.pocketside_run / "ctl.sock"))
server.listen(1)


def answer():
    conn, _ = server.accept()
    with conn:
        conn.makefile("rb").readline()
        conn.sendall(json.dumps({"ok": True, "text": "Running."}).encode() + b"\n")


threading.Thread(target=answer, daemon=True).start()
try:
    r = box.cli("status")
    L.check("a state with only its time: status exits 0", r.returncode == 0, f"{r.returncode} {r.stderr[-200:]}")
    L.check("a state with only its time: the sentence for no phone, and no traceback",
            r.stdout.strip() == "Phone not connected." and "Traceback" not in r.stderr, repr(r.stdout + r.stderr))
finally:
    server.close()
    box.close()
L.finish()
