# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Files from the phone's Share menu: with `save` on a file goes to its folder by itself; with `save` off it waits in
the held folder for the user's answer. An answer that comes late, twice, or with a number nothing waits under does
nothing. A share of more than 20 items is refused. The app is a test stand-in; the alerts part is the real one."""
import hashlib
import json
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

DATA = b"made-up shared file, not anyone's\n" * 2000


def share(app, kind, items):
    sid = secrets.token_hex(16)
    before = len(app.answers)
    app.items = items
    app.offer(sid, kind, len(items))
    L.until(15, lambda: len(app.answers) >= before + len(items))
    time.sleep(0.3)
    return sid


def item(name, body, mime="application/octet-stream"):
    return ({"name": name, "mime": mime, "size": len(body)}, body)


root = Path(tempfile.mkdtemp(prefix="pk-w2e-"))
photos, files = root / "photos", root / "files"
photos.mkdir()
files.mkdir()
folders = {"folders": {"photos": str(photos), "files": str(files)}}
try:
    # save on: the file goes to its folder, private, and it is told once
    b = P.box(settings=folders, stand_ins={}, options=("save",))
    try:
        app = A.App(b).dial()
        L.check("the alerts app is up for the service", bool(b.wait_state(lambda s: s["phone"]["app"], 8)))
        share(app, "files", [item("saved.bin", b"x")])
        target = files / "From phone" / "saved.bin"
        L.until(10, lambda: target.exists())
        L.check("save on: a shared file is saved in its folder by itself", target.exists() and target.read_bytes() == b"x")
        L.check("save on: the saved file is private (0600)", target.exists() and oct(target.stat().st_mode & 0o777) == "0o600")
        L.check("save on: the computer answered ok for the item", app.answers == [{"ok": True}], app.answers)
        L.check("save on: the log counts the share by its items, not by its names",
                "share: 1 of 1 files item(s)" in b.log(), b.log()[-200:])
        L.check("save on: nothing is held", b.wait_state(lambda s: s["ask"] == [], 3) is not False)
    finally:
        b.close()

    # save off: the file waits in the held folder until the user answers yes
    b = P.box(settings=folders, stand_ins={})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share(app, "files", [item("held.bin", DATA)])
        asks = L.until(10, lambda: (s := b.state()) and s["ask"] and s["ask"])
        L.check("save off: the file waits, and the state says what it is", bool(asks) and asks[0]["kind"] == "file"
                and asks[0]["name"] == "held.bin" and asks[0]["size"] == len(DATA), asks)
        n = asks[0]["n"] if asks else 0
        L.check("save off: nothing is saved yet", not (files / "From phone" / "held.bin").exists())
        ok, text = b.command(["ask", "yes", str(n)])
        target = files / "From phone" / "held.bin"
        L.until(10, lambda: target.exists() and target.stat().st_size == len(DATA))
        first = bool(ok and target.exists() and hashlib.sha256(target.read_bytes()).digest() == hashlib.sha256(DATA).digest()
                     and oct(target.stat().st_mode & 0o777) == "0o600")
        L.check("save off: the answer yes saves it, whole and private", first,
                (ok, text, target.exists(), target.stat().st_size if target.exists() else None, b.log()[-160:]))
        L.check("save off: an answer given twice does nothing the second time",
                first and b.command(["ask", "yes", str(n)])[0] is False)
        L.check("save off: a number that waits for nothing does nothing", first and b.command(["ask", "yes", "999999"])[0] is False)
    finally:
        b.close()

    # the time a held file waits is shortened for this test: a late answer finds nothing
    b = P.box(settings=folders, stand_ins={"files": str(L.HERE / "_files_limits.py")},
              env={"PK_LIMITS": json.dumps({"WAIT": 2})})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share(app, "files", [item("late.bin", b"late file\n")])
        asks = L.until(10, lambda: (s := b.state()) and s["ask"] and s["ask"])
        L.check("a late answer: the file waited first", bool(asks) and asks[0]["kind"] == "file", asks)
        n = asks[0]["n"] if asks else 0
        time.sleep(3)
        L.check("a late answer: the file is gone and the answer finds nothing",
                bool(asks) and b.command(["ask", "yes", str(n)])[0] is False
                and not (files / "From phone" / "late.bin").exists())
        held = b.dir / "cache" / "pocketside" / "held"
        L.check("a late answer: the held file is deleted from the held folder",
                not any(p.suffix == ".held" for p in held.iterdir()) if held.exists() else True)
    finally:
        b.close()

    # a share of more than 20 items is refused, and the app is told why
    b = P.box(settings=folders, stand_ins={})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        app.offer(secrets.token_hex(16), "files", 21)
        L.until(10, lambda: app.refused)
        L.check("a share of 21 items is refused with why 'limit'", app.refused == ["limit"], app.refused)
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
