# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the files, clipboard and page stand-ins: each call is one JSON line in FAKE_DIR/NAME.log, and the
clipboard is two files in FAKE_DIR/clip (the clipboard and the selection) plus a counter that changes at each copy."""
import json
import os


def fake_dir():
    return os.environ["FAKE_DIR"]


def record(name, args, extra=None):
    with open(os.path.join(fake_dir(), name + ".log"), "a") as f:
        f.write(json.dumps({"args": args, **(extra or {})}) + "\n")


def clip_dir():
    d = os.path.join(fake_dir(), "clip")
    os.makedirs(d, exist_ok=True)
    return d


def read_clip(which="regular"):
    """(data, type, sensitive) of the clipboard or of the selection, or None when nothing is copied."""
    base = os.path.join(clip_dir(), which)
    try:
        with open(base, "rb") as f:
            data = f.read()
        with open(base + ".type") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return None
    return data, meta["mime"], meta["sensitive"]


def store(which, data, mime, sensitive):
    base = os.path.join(clip_dir(), which)
    with open(base, "wb") as f:
        f.write(data)
    with open(base + ".type", "w") as f:
        json.dump({"mime": mime, "sensitive": sensitive}, f)
    if which == "regular":
        bump()


def empty(which):
    """Nothing is copied any more: as the real wl-paste reports it, there is no data at all (not empty data)."""
    base = os.path.join(clip_dir(), which)
    for path in (base, base + ".type"):
        if os.path.exists(path):
            os.remove(path)
    if which == "regular":
        bump()


def bump():
    """The counter that wl-paste --watch looks at: it changes at each copy of the clipboard."""
    path = os.path.join(clip_dir(), "version")
    try:
        with open(path) as f:
            n = int(f.read() or 0)
    except (OSError, ValueError):
        n = 0
    with open(path + ".new", "w") as f:
        f.write(str(n + 1))
    os.replace(path + ".new", path)
