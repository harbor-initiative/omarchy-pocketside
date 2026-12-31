# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""When a pop-up is loud: only an answer to the person's own hand a moment ago (a press here, or a share that has just
arrived). What waited for the unlock keeps the phone's name; a failure of what was pressed here is loud;
the result of a send, which may come minutes later, keeps the phone's name and is held. The bus is a stand-in that holds
and shows by the sender's name as the shell does; the phone and the app are stand-ins too."""
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import _files_app as A  # noqa: E402
import _files_phone as P  # noqa: E402

LOUD = "omarchy-action"
NAME = "Example phone"       # the name in the box's settings
BUS = {"bus": str(HERE / "_alerts_bus.py")}


def rows(name):
    p = b.fake_dir / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def names(words, log="notify.log"):
    return [r["app"] for r in rows(log) if words in r["body"]]


def quiet(on):
    f = b.home / ".local/state/omarchy/notifications/quiet.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dnd": on}))


def share(text):
    data = text.encode()
    app.items = [({"name": "shared.txt", "mime": "text/plain", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "text", 1)


b = P.box(stand_ins=BUS, options=("photos",))
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    share("made-up one")
    L.until(10, lambda: names("Text from your phone."))
    L.check("not quiet: a shared text's card has the phone's name", names("Text from your phone.") == [NAME],
            rows("notify.log"))

    quiet(True)
    share("made-up two")
    L.until(10, lambda: len(names("Text from your phone.")) > 1)
    L.check("quiet: a shared text's card is shown", names("Text from your phone.")[1:] == [LOUD], rows("notify.log"))
    b.command(["photo", "grab"])
    L.until(10, lambda: LOUD in [r["app"] for r in rows("notify.log")[2:]])
    L.check("quiet: a press for the newest photo is answered", [r["app"] for r in rows("notify.log")[2:]] == [LOUD],
            rows("notify.log")[2:])
    before = len(rows("notify.log"))
    b.command(["page"])
    L.until(10, lambda: len(rows("notify.log")) > before)
    L.check("quiet: a press for this page is answered", [r["app"] for r in rows("notify.log")[before:]] == [LOUD],
            rows("notify.log")[before:])

    gone = b.home / "gone.txt"
    gone.write_text("made-up")
    b.command(["send", str(gone)])
    L.until(10, lambda: rows("notify.held"))
    L.check("quiet: the result of a send (Sent ...) keeps the phone's name, and is held",
            rows("notify.held") and {r["app"] for r in rows("notify.held")} == {NAME}, rows("notify.held"))

    # a text that arrived while the computer was locked waits; its card, shown after the unlock, keeps the phone's name
    before = len(names("Text from your phone."))
    b.cli("locked", "yes")
    share("made-up while locked")
    time.sleep(1.0)
    L.check("locked: a text that arrives gets no card yet", len(names("Text from your phone.")) == before,
            rows("notify.log")[-1:])
    b.cli("locked", "no")
    L.until(10, lambda: names("Text from your phone.", "notify.held"))
    L.check("a card that waited for the unlock keeps the phone's name, and the quiet shell holds it",
            names("Text from your phone.", "notify.held") == [NAME] and len(names("Text from your phone.")) == before,
            rows("notify.held")[-1:])

    # the chooser fails on a press here: loud through Do Not Disturb
    b.command(["send"])
    L.until(10, lambda: names("file chooser"))
    L.check("a failed chooser, after a press here, is loud through Do Not Disturb",
            names("file chooser") == [LOUD], rows("notify.log")[-1:])
finally:
    b.close()

# a Save that fails on a press here is loud through Do Not Disturb (a folder that cannot be written)
work = Path(tempfile.mkdtemp(prefix="pk-w2e-popup-"))
try:
    folder = work / "files" / "From phone"
    folder.mkdir(parents=True)
    os.chmod(folder, 0o500)
    b = P.box(settings={"folders": {"files": str(work / "files")}}, stand_ins=BUS)
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    quiet(True)
    data = b"made-up bytes\n"
    app.items = [({"name": "held.bin", "mime": "application/octet-stream", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "files", 1)
    L.until(10, lambda: b.state() and b.state().get("ask"))
    n = b.state()["ask"][0]["n"]
    b.command(["ask", "yes", str(n)])
    L.until(10, lambda: names("From phone folder"))
    L.check("a Save that fails on a press here is loud through Do Not Disturb",
            names("From phone folder") == [LOUD], rows("notify.log")[-1:])
finally:
    os.chmod(folder, 0o700)
    b.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
