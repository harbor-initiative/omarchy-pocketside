#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the options make is named by own.RUNTIME: the four state memories with their temporary names, the
paper scratch below CACHE/paper/<32 hex>/, and the camera program folder under DATA/camera. A sweep takes them all
and leaves a near miss of the person's."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import own  # noqa: E402
import placed  # noqa: E402

roots = {name: Path(os.path.realpath(p)) for name, p in own._roots().items()}
HEX = "0123456789abcdef0123456789abcdef"

VALID = [
    ("STATE", "camera.json"), ("STATE", ".camera.json.123"),
    ("STATE", "kit.json"), ("STATE", ".kit.json.4"),
    ("STATE", "quiet.json"), ("STATE", ".quiet.json.99"),
    ("STATE", "battery.json"), ("STATE", ".battery.json.0"),
    ("CACHE", f"paper/{HEX}/a.txt"), ("CACHE", f"paper/{HEX}/sub/b.txt"),
    ("CACHE", f"paper/{HEX}/sub/c.part"),
    ("DATA", "camera/pocketside-camera"), ("DATA", "camera/pocketside-camera.build.123"),
    ("DATA", "camera/source.sha256"),
]
PERSON = [
    ("STATE", "camera.json.bak"), ("CACHE", "paper/not-hex/file.bin"),
    ("DATA", "camera/the-person-s-file"), ("STATE", "battery.notes"),
]


def plant(entries):
    paths = []
    for root, rel in entries:
        p = roots[root] / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"stage b leftover\n")
        paths.append((root, rel, p))
    return paths


# 1. every named place is covered by the table
missing = [f"{root}/{rel}" for root, rel in VALID
           if not any(r == root and rx.fullmatch(rel) for r, rx, kind in own._RUNTIME)]
S.check("every file is named by own.RUNTIME", not missing, missing)

# 2. the sweep takes them all, and leaves the person's near misses
paths = plant(VALID + PERSON)
out = placed.Record().take_back()
still = [f"{root}/{rel}" for root, rel, p in paths[:len(VALID)] if os.path.lexists(p)]
S.check("sweep: every file is gone", not still, still)
S.check("sweep: paper and camera folders stay when a person's file is in them",
        (roots["CACHE"] / "paper" / "not-hex" / "file.bin").exists()
        and (roots["DATA"] / "camera" / "the-person-s-file").exists(), out)
S.check("sweep: a near miss with a close name stays", all(
    p.exists() for root, rel, p in paths[len(VALID):]), [f"{r}/{x}" for r, x, p in paths[len(VALID):] if not p.exists()])

# 3. without a person's file, the folders the table names go too
box.reset()
paths = plant(VALID)
out = placed.Record().take_back()
still = [f"{root}/{rel}" for root, rel, p in paths if os.path.lexists(p)]
S.check("sweep alone: all named files gone, and the paper and camera folders with them",
        not still and not (roots["CACHE"] / "paper").exists() and not (roots["DATA"] / "camera").exists(), (still, out))
S.finish()
