# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Three Save answers: one from the panel, one from a pop-up's own button, and one after a restart, which finds the file
it waits for again. Each file is saved once, whole, with its own name."""
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(HERE / "_files_limits.py")
BUS = str(HERE / "_alerts_bus.py")
WRITE_FAILED = "Couldn't write to your From phone folder. Check that it is writable."
FILES = {"one.bin": b"made-up one\n", "two.bin": b"made-up two\n", "three.bin": b"made-up three\n"}


def rows(b):
    p = b.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def waiting(b):
    return (b.state() or {}).get("ask", [])


def restart(b):
    listening = b.log().count("listening on the Tailscale address")
    b.stop()
    b.start()
    L.until(15, lambda: b.log().count("listening on the Tailscale address") > listening)
    P.connect(b)


root = Path(tempfile.mkdtemp(prefix="pk-w2e-clicks-"))
try:
    (root / "files").mkdir()
    settings = {"folders": {"files": str(root / "files")}}
    b = P.box(settings=settings, stand_ins={"files": LIMITS, "bus": BUS})
    try:
        P.connect(b)
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        for name, data in FILES.items():
            app.items = [({"name": name, "mime": "application/octet-stream", "size": len(data)}, data)]
            app.offer(secrets.token_hex(16), "files", 1)
            L.until(10, lambda name=name: any(w.get("name") == name for w in waiting(b)))
        first = next(w["n"] for w in waiting(b) if w["name"] == "one.bin")
        b.command(["ask", "yes", str(first)])                                  # the panel's Save
        second = next(w["n"] for w in waiting(b) if w["name"] == "two.bin")
        card = [r for r in rows(b) if r["body"].endswith("two.bin")][-1]
        save_argv = [a for a in card["actions"] if a[0] == "Save"][0][1]
        b.command(save_argv[1:])                                               # the pop-up's own Save button
        L.until(15, lambda: (root / "files" / "From phone" / "two.bin").exists())
        restart(b)
        b.cli("locked", "no")
        L.until(15, lambda: any(w.get("name") == "three.bin" for w in waiting(b)))
        third = next(w["n"] for w in waiting(b) if w["name"] == "three.bin")
        b.command(["ask", "yes", str(third)])                                  # after the restart
        L.until(15, lambda: waiting(b) == [] and all(
            (root / "files" / "From phone" / name).exists() for name in FILES))
        got = {name: (root / "files" / "From phone" / name).read_bytes() for name in FILES
               if (root / "files" / "From phone" / name).exists()}
        extra = sorted(p.name for p in (root / "files" / "From phone").iterdir()) if (root / "files" / "From phone").exists() else []
        L.check("three Save answers, one panel, one pop-up, one after a restart: each file whole, once, under its name",
                got == FILES and extra == sorted(FILES) and WRITE_FAILED not in json.dumps(rows(b)),
                (sorted(got), extra))
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
