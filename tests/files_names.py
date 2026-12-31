# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A file from the phone is saved under one safe name in its folder, whatever name the phone sent: no folder part, no
line break, no direction mark, no leading dot, no more than 255 bytes. A second file with the same name gets a number."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

HOSTILE = [
    ("img:1", "../../escape.jpg"),
    ("img:2", "two\nlines.jpg"),
    ("img:3", "rtl\u202egpj.jpg"),
    ("img:4", "n" * 300 + ".jpg"),
    ("img:5", ".hidden.jpg"),
    ("img:6", "same.jpg"),
    ("img:7", "same.jpg"),
]

root = Path(tempfile.mkdtemp(prefix="pk-w2e-"))
photos = root / "photos"
photos.mkdir()
b = P.box(settings={"folders": {"photos": str(photos), "files": str(photos)}}, options=("photos",))
try:
    ph = P.connect(b)
    for item, name in HOSTILE:
        ph.stock[item] = (name, "image/jpeg", b"made-up picture bytes")
    b.command(["photos", "refresh"])
    time.sleep(0.5)
    results = {}
    for item, _ in HOSTILE:
        results[item] = b.command(["photo", "get", item])[0]
    folder = photos / "From phone"
    L.until(20, lambda: folder.exists() and len(list(folder.iterdir())) >= len(HOSTILE))
    saved = sorted(p.name for p in folder.iterdir()) if folder.exists() else []
    L.check("every hostile name is taken, under a safe name", all(results.values()) and len(saved) == len(HOSTILE), saved)
    L.check("nothing was written outside the folder", not (root / "escape.jpg").exists()
            and not any(p.is_dir() for p in folder.rglob("*")) and all(p.parent == folder for p in folder.rglob("*")))
    L.check("no name has a line break or a direction mark",
            not any(("\n" in n or "\u202e" in n) for n in saved), saved)
    L.check("no name is longer than 255 bytes, and none starts with a dot",
            all(len(n.encode()) <= 255 and not n.startswith(".") for n in saved), [len(n) for n in saved])
    L.check("the same name twice: the second one gets a number, nothing is overwritten",
            "same.jpg" in saved and "same (2).jpg" in saved, saved)
finally:
    b.close()
    shutil.rmtree(root, ignore_errors=True)
L.finish()
