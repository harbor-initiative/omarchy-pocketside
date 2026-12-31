# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A save into a folder on another file system than the held files, through the real save: the file arrives whole;
a write that runs out of room in the middle leaves no half file under the name and no part, and the held file stays;
a kill in the middle leaves a part, which the next start removes, and the held file is still there to be saved."""
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

NO_SPACE = "This computer is out of space."          # a full disk, and a file-size limit (EFBIG), are both this
SHM = Path(tempfile.mkdtemp(prefix="pk-w2e-shm-", dir="/dev/shm"))


def share_file(app, name, body):
    app.items = [({"name": name, "mime": "application/octet-stream", "size": len(body)}, body)]
    app.offer(secrets.token_hex(16), "files", 1)


def waiting(b):
    return (b.state() or {}).get("ask", [])


def notes(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


def held_dir(b):
    return b.dir / "cache" / "pocketside" / "held"


def parts(folder):
    return sorted(p.name for p in folder.glob(".pocketside-*")) if folder.is_dir() else []


try:
    # the whole file through the real save, into a folder on the other file system
    body = secrets.token_bytes(300_000)
    (SHM / "one").mkdir()          # the chosen folder exists, as the chooser offers it
    folder = SHM / "one" / "From phone"
    b = P.box(settings={"folders": {"files": str(SHM / "one")}})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share_file(app, "across.bin", body)
        L.until(10, lambda: waiting(b))
        n = waiting(b)[0]["n"]
        other = os.stat(held_dir(b)).st_dev != os.stat(SHM).st_dev
        ok = b.command(["ask", "yes", str(n)])[0]
        L.until(15, lambda: (folder / "across.bin").exists() and not waiting(b))
        L.check("a save into a folder on another file system arrives whole, through the real save",
                other and ok and (folder / "across.bin").exists() and (folder / "across.bin").read_bytes() == body
                and parts(folder) == []
                and not waiting(b), (other, ok, parts(folder), waiting(b)))
    finally:
        b.close()

    # the room runs out in the middle (a file-size limit set on the running service stands in for a full disk)
    body = secrets.token_bytes(3 << 20)
    (SHM / "two").mkdir()          # the chosen folder exists, as the chooser offers it
    folder = SHM / "two" / "From phone"
    b = P.box(settings={"folders": {"files": str(SHM / "two")}})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share_file(app, "full.bin", body)
        L.until(10, lambda: waiting(b))
        n = waiting(b)[0]["n"]
        subprocess.run(["prlimit", f"--pid={b.proc.pid}", "--fsize=1048576"], check=True)
        b.command(["ask", "yes", str(n)])
        L.until(15, lambda: NO_SPACE in notes(b))
        L.check("a write that runs out of room in the middle: no half file under the name, no part, the held file kept",
                NO_SPACE in notes(b) and not (folder / "full.bin").exists() and parts(folder) == []
                and [w["n"] for w in waiting(b)] == [n], (parts(folder), waiting(b)))
    finally:
        b.close()

    # a kill in the middle: the part is left, and the next start removes it; the held file is offered again
    body = secrets.token_bytes(48 << 20)
    (SHM / "three").mkdir()          # the chosen folder exists, as the chooser offers it
    folder = SHM / "three" / "From phone"
    b = P.box(settings={"folders": {"files": str(SHM / "three")}})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share_file(app, "killed.bin", body)
        L.until(10, lambda: waiting(b))
        n = waiting(b)[0]["n"]
        b.command(["ask", "yes", str(n)])
        caught = False
        end = time.monotonic() + 15
        while time.monotonic() < end and not (folder / "killed.bin").exists():
            left = [p for p in folder.glob(".pocketside-*.part")] if folder.is_dir() else []
            if left:
                try:
                    size = left[0].stat().st_size
                except OSError:
                    size = 0
                if 0 < size < len(body):
                    caught = True
                    b.proc.kill()
                    break
        b.proc.wait(10)
        half = (folder / "killed.bin").exists()
        left_after_kill = parts(folder)
        L.check("a kill in the middle of a save: no half file under the name, and a part is left",
                caught and not half and len(left_after_kill) == 1, (caught, half, left_after_kill))
        b.start()
        L.until(15, lambda: b.log().count("service started") >= 2)     # the new service, not the old socket
        b.cli("locked", "no")               # the shell reports the unlock after a start: the lock state is not kept
        L.until(10, lambda: parts(folder) == [])
        L.check("the next start removes the part; the held file is still waiting",
                parts(folder) == [] and [w["n"] for w in waiting(b)] == [n], (parts(folder), waiting(b)))
        b.command(["ask", "yes", str(n)])
        L.until(20, lambda: (folder / "killed.bin").exists() and not waiting(b))
        L.check("after the restart the held file is saved whole", (folder / "killed.bin").exists()
                and (folder / "killed.bin").read_bytes() == body and parts(folder) == [], parts(folder))
    finally:
        b.close()
finally:
    shutil.rmtree(SHM, ignore_errors=True)
L.finish()
