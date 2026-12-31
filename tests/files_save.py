# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Saving what the phone shared: a second Save, or a No after a Save, leaves no empty file under the shared name;
a folder that cannot be written says where and why; a From phone folder that is a link is refused; a saved picture
can be opened from its card, and a saved SVG cannot. The app's pop-ups are read from its messages."""
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "_files_fake"))

JPEG = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00" + b"made-up picture bytes\n" * 20
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>made-up</script></svg>\n'
FAKE = Path(__file__).resolve().parent / "_files_fake"
LIMITS = str(Path(__file__).resolve().parent / "_files_limits.py")
WRITE_FAILED = "Couldn't write to your From phone folder. Check that it is writable."


def share(app, name, body, mime, count=1):
    before = len([a for a in app.answers if a is not None])
    app.items = [({"name": name, "mime": mime, "size": len(body)}, body)]
    app.offer(secrets.token_hex(16), "files", count)
    L.until(15, lambda: len([a for a in app.answers if a is not None]) >= before + count)
    time.sleep(0.3)


def waiting(b):
    return (b.state() or {}).get("ask", [])


def notes(b):
    p = b.fake_dir / "notify.log"
    return p.read_text() if p.exists() else ""


def cards(b):
    """The pop-up cards the computer has shown, each as its notification: body, and actions (label, argv)."""
    out = []
    for line in notes(b).splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        out.append({"body": d.get("body", ""), "actions": [(a[0], a[1]) for a in d.get("actions", [])]})
    return out


def actions_of(card):
    return [a[0] for a in card["actions"]][:1]


root = Path(tempfile.mkdtemp(prefix="pk-w2e-save-"))
try:
    files_dir = root / "files"
    files_dir.mkdir()
    (root / "photos").mkdir()          # a folder the person chose exists, as the chooser offers it
    settings = {"folders": {"photos": str(root / "photos"), "files": str(files_dir)}}

    # Save twice, and Save then No: one file, the second answer says gone, no empty file under the shared name
    b = P.box(settings=settings)
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share(app, "mine.bin", b"made-up bytes\n", "application/octet-stream")
        n = waiting(b)[0]["n"]
        first = b.command(["ask", "yes", str(n)])
        second = b.command(["ask", "yes", str(n)])
        third = b.command(["ask", "no", str(n)])
        L.until(10, lambda: (files_dir / "From phone" / "mine.bin").exists())
        time.sleep(0.5)
        left = sorted(p.name for p in (files_dir / "From phone").iterdir())
        empty = [p for p in (files_dir / "From phone").iterdir() if p.stat().st_size == 0]
        L.check("Save twice, then No: one file, the second and third answers say it is gone",
                first[0] and not second[0] and not third[0] and left == ["mine.bin"] and empty == [],
                (first, second, third, left))
    finally:
        b.close()

    # two answers sent at the same moment, six times over: one of each pair is taken, the other is told
    # it is gone; one file per item, no second copy, and no write failure
    b = P.box(settings=settings, stand_ins={"files": LIMITS},
              env={"PK_LIMITS": json.dumps({"FILE_TOOL": str(FAKE / "slow-file")})})
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        pairs = []
        for i in range(6):
            share(app, f"race{i}.jpg", JPEG, "image/jpeg")
            n = waiting(b)[0]["n"]
            got = []
            pair = [threading.Thread(target=lambda: got.append(b.command(["ask", "yes", str(n)]))) for _ in range(2)]
            for t in pair:
                t.start()
            for t in pair:
                t.join()
            pairs.append(sorted(ok for ok, _ in got))
        L.until(15, lambda: len([p for p in (root / "photos" / "From phone").iterdir() if p.name.startswith("race")]) >= 6)
        time.sleep(0.5)
        left = sorted(p.name for p in (root / "photos" / "From phone").iterdir() if p.name.startswith("race"))
        L.check("two answers at once: each pair has one taken and one refused, one file per item, no write failure",
                pairs == [[False, True]] * 6 and left == sorted(f"race{i}.jpg" for i in range(6))
                and WRITE_FAILED not in notes(b), (pairs, left))
    finally:
        b.close()

    # a folder that cannot be written says so, with its name
    b = P.box(settings=settings)
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        target = files_dir / "From phone"
        target.mkdir(exist_ok=True)
        os.chmod(target, 0o500)
        share(app, "readonly.bin", b"made-up bytes\n", "application/octet-stream")
        n = waiting(b)[0]["n"]
        b.command(["ask", "yes", str(n)])
        L.until(8, lambda: WRITE_FAILED in notes(b))
        os.chmod(target, 0o700)
        L.check("a folder that cannot be written says where and why",
                WRITE_FAILED in notes(b) and not (target / "readonly.bin").exists(), notes(b)[-160:])
    finally:
        os.chmod(files_dir / "From phone", 0o700)
        b.close()

    # a From phone folder that is a link is refused, and nothing goes to where it leads
    elsewhere = root / "elsewhere"
    elsewhere.mkdir()
    shutil.rmtree(files_dir / "From phone", ignore_errors=True)
    os.symlink(elsewhere, files_dir / "From phone")
    b = P.box(settings=settings)
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share(app, "linked.bin", b"made-up bytes\n", "application/octet-stream")
        n = waiting(b)[0]["n"]
        b.command(["ask", "yes", str(n)])
        L.until(8, lambda: WRITE_FAILED in notes(b))
        L.check("a From phone folder that is a link is refused: nothing goes where it leads",
                list(elsewhere.iterdir()) == [] and WRITE_FAILED in notes(b), list(elsewhere.iterdir()))
    finally:
        os.unlink(files_dir / "From phone")
        b.close()

    # with save on, a saved picture's card offers "Open"; a saved SVG's card does not
    b = P.box(settings=settings, options=("save",))
    try:
        app = A.App(b).dial()
        b.wait_state(lambda s: s["phone"]["app"], 8)
        share(app, "picture.jpg", JPEG, "image/jpeg")
        L.until(10, lambda: (root / "photos" / "From phone" / "picture.jpg").exists())    # pictures go to photos
        L.until(10, lambda: any(actions_of(c)[0] == "Show in folder" for c in cards(b)))
        picture = [c for c in cards(b) if c["body"].startswith("Saved in")]
        labels = [a[0] for a in picture[-1]["actions"]] if picture else []
        n = int(picture[-1]["actions"][-1][1][-1]) if labels[-1:] == ["Open"] else None
        L.check("a saved picture's card offers Open", labels == ["Show in folder", "Open"] and n is not None,
                labels)
        if n is not None:
            b.command(["ask", "open", str(n)])
            L.until(8, lambda: b.calls("xdg-open"))
            L.check("Open on a saved picture opens that file",
                    [c["args"] for c in b.calls("xdg-open")] == [[str(root / "photos" / "From phone" / "picture.jpg")]],
                    b.calls("xdg-open"))
        before = len(cards(b))
        share(app, "drawing.svg", SVG, "image/svg+xml")
        L.until(10, lambda: (files_dir / "From phone" / "drawing.svg").exists())
        L.until(10, lambda: len(cards(b)) > before)
        time.sleep(0.5)
        svg = cards(b)[before:]
        svg_labels = [a[0] for c in svg for a in c["actions"]]
        L.check("a saved SVG's card does not offer Open", svg and "Open" not in svg_labels, svg_labels)
        # Show in folder: with no file manager on the bus, the folder opens in the program that opens folders
        b.command(["share", "folder", str(n)])
        L.until(8, lambda: len(b.calls("xdg-open")) >= 2)
        L.check("Show in folder, with no file manager, opens the saved file's folder",
                b.calls("xdg-open")[-1]["args"] == [str(root / "photos" / "From phone")], b.calls("xdg-open")[-1:])
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
