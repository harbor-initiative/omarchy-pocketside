# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The held files of the uninstall tests: files of the phone that wait in held/, as the service leaves them, and the
index that names some of them. Not a test itself (its name starts with _)."""
import json
import os
import time

import _w8 as W

HEX = ["3f9a0c51d2e84b7f9a1c0e5d7b2f4a61", "8e2d7c04b1a94f63a0d5e9c2b7f1a835", "c0ffee00aa11bb22cc33dd44ee55ff66"]
PICTURE = b"\x89PNG w8 held picture, not a real image\n"
DOCUMENT = b"w8 held document: a plain text file\n"


def held_dir():
    return W.home() / ".cache/pocketside/held"


def plant(index_text=None, named=True):
    """Puts the held files in held/ (a picture and two documents), and an index that names the picture only when
    `named` (or the `index_text` given). Each file's mode is the service's: 0600."""
    d = held_dir()
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    for name, body in ((HEX[0], PICTURE), (HEX[1], DOCUMENT), (HEX[2], DOCUMENT)):
        path = d / (name + ".held")
        path.write_bytes(body)
        os.chmod(path, 0o600)
    if index_text is not None:
        (d / "index.json").write_text(index_text)
    elif named:
        entry = {"n": 1, "name": "trip.png", "size": len(PICTURE), "mime": "image/png", "came": time.time(),
                 "file": HEX[0] + ".held"}
        (d / "index.json").write_text(json.dumps({"v": 1, "files": [entry]}) + "\n")
    return d


def from_phone(kind):
    """The From phone folder for pictures (kind "image") or for other files (kind "file")."""
    return W.home() / ("Pictures" if kind == "image" else "Downloads") / "From phone"


def setup_phone_and_service(box):
    """An installed copy 0.1.0 with its service running and its helper dialling, as on a day of use."""
    copy = W.make_copy(box.root / "copy")
    W.install_copy(copy, "0.1.0")
    (W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
    W.systemctl(box, "start", W.UNIT)
    W.fake_phone(box, pub_line=W.TEST_PUB)
    W.start_helper(box, "0.1.0")
    W.wait_for(lambda: W.running("0.1.0"))
    return copy
