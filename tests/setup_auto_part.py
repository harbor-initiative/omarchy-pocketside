#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The service's own repair never downloads or builds the phone part. A phone part that is missing there gives the code
setup, and nothing is fetched; the same run started from a terminal fetches it."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

AT = {"pairing": [{"address": "192.0.2.10:37003"}]}
DIGITS = "123456\n"
PART = ".local/share/pocketside/phone"
PART_DIR = f"{PART}/{B.VERSION}"

box = B.SetupBox()
src = box.src
try:
    box.fresh()
    box.phone_set(**AT)
    code, text = B.child(src, "", 0, stdin=DIGITS + "\n\n")
    S.check("a full setup places the phone part", (box.home / PART / B.VERSION / "app.apk").is_file(), text.strip()[-200:])

    def downloads():
        return [p for p in (box.home / ".cache").rglob("download") if p.is_dir()]

    for old in downloads():                             # what the full setup left: the part is missing, nothing fetched
        shutil.rmtree(old)
    shutil.rmtree(box.home / PART_DIR)
    code, text = B.child(src, "bridge", 0, auto=True)
    S.check("the repair with the part missing ends with the code setup, and says to set up again",
            "code=setup" in text and "Set up Pocketside again." in text, text.strip()[-200:])
    S.check("the repair downloads nothing and places nothing",
            not downloads() and not (box.home / PART_DIR).exists(),
            (downloads(), (box.home / PART_DIR).exists()))

    code, text = B.child(src, "bridge", 0)
    S.check("a terminal setup with the part missing goes on past the repair's refusal: it fetches the part",
            "code=setup" not in text and "Set up Pocketside again." not in text, text.strip()[-300:])

    for old in downloads():
        shutil.rmtree(old)
    part = box.home / PART_DIR
    (part / "bridge.dex").write_bytes(b"broken")
    code, text = B.child(src, "bridge", 0, auto=True)
    S.check("the repair with a damaged part ends with the code setup, and downloads nothing",
            "code=setup" in text and "Set up Pocketside again." in text and not downloads(),
            (text.strip()[-200:], downloads()))

    release_file = src / "phone" / "release.json"
    saved = release_file.read_text()
    release_file.unlink()
    try:
        code, text = B.child(src, "bridge", 0, auto=True)
    finally:
        release_file.write_text(saved)
    S.check("the repair with no release file ends with the code setup, and downloads nothing",
            "code=setup" in text and "Set up Pocketside again." in text and not downloads(),
            (text.strip()[-200:], downloads()))
finally:
    box.cleanup()
S.finish()
