# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""File names, folders and placement, in-process: a name keeps at most 200 bytes; a backslash in a name is replaced;
a folder that is a link is refused; a file that cannot be given its name leaves nothing under it; a picture larger
than 64 MB is not copied by a click."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import files  # noqa: E402

root = Path(tempfile.mkdtemp(prefix="pk-w2e-paths-"))
try:
    name = files.safe_name("a\\b.txt")
    L.check("a backslash in a name is replaced", "\\" not in name and name == "a_b.txt", name)

    long = files.safe_name("x" * 300 + ".bin", "application/octet-stream")
    L.check("a name keeps at most 200 bytes, and its ending",
            len(long.encode()) <= 200 and long.endswith(".bin"), (len(long.encode()), long[-8:]))

    target = root / "real"
    target.mkdir()
    link = root / "link"
    os.symlink(target, link)
    try:
        files.safe_folder(link)
        refused = False
    except files.Fail:
        refused = True
    L.check("a folder that is a link is refused, and nothing is written there",
            refused and list(target.iterdir()) == [], list(target.iterdir()))

    folder = root / "folder"
    folder.mkdir()
    try:
        files.place(folder / "missing.part", folder, "shared.bin")
        left = list(folder.iterdir())
    except OSError:
        left = list(folder.iterdir())
    L.check("a file that cannot be given its name leaves nothing under the shared name",
            left == [], left)

    real = folder / "held.part"
    real.write_bytes(b"made-up bytes\n")
    placed = files.place(real, folder, "shared.bin")
    L.check("a file that can be given its name is placed under it, and the next free name is used when taken",
            placed.name == "shared.bin" and placed.read_bytes() == b"made-up bytes\n"
            and files.place(real, folder, "shared.bin").name == "shared (2).bin", placed)

    big = root / "big.jpg"
    with open(big, "wb") as f:
        f.truncate(files.CLIP_PICTURE + 1)
    clip = files.Clipboard(None)
    L.check("a picture larger than 64 MB is not copied by a click", clip.too_big(big, "image/jpeg") is True,
            big.stat().st_size)
    L.check("a PDF is copied as its address and is not held to the picture cap",
            clip.too_big(big, "application/pdf") is False)
    small = root / "small.jpg"
    small.write_bytes(b"made-up")
    L.check("a small picture is copied", clip.too_big(small, "image/jpeg") is False)
finally:
    import shutil
    shutil.rmtree(root, ignore_errors=True)
L.finish()
