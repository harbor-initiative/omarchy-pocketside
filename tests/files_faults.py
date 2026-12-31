# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A transfer that breaks leaves nothing behind: a wrong checksum, a stream cut half way, and a full disk here. The
full disk is met with a short free-space margin set through the stand-in for files (not by filling a disk)."""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

DATA = b"made-up picture bytes, enough to be cut half way through " * 400
root = Path(tempfile.mkdtemp(prefix="pk-w2e-"))


def fresh(name, **kw):
    photos = root / name
    photos.mkdir()
    return P.box(settings={"folders": {"photos": str(photos), "files": str(photos)}}, options=("photos",),
                 **kw), photos / "From phone"


def leftovers(folder):
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def get_case(label, fault, want, **kw):
    b, folder = fresh("get-" + label.replace(" ", "-"), **kw)
    try:
        ph = P.connect(b)
        ph.stock["img:1"] = ("made-up.jpg", "image/jpeg", DATA)
        ph.fault["get"] = fault
        b.command(["photos", "refresh"])
        time.sleep(0.5)
        b.command(["photo", "get", "img:1"])
        L.until(10, lambda: "failed" in b.log())
        time.sleep(0.5)
        L.check(f"get, {label}: nothing is saved and no part file is left", leftovers(folder) == [],
                leftovers(folder))
        L.check(f"get, {label}: the log says what failed, in words", want in b.log(), want)
        L.check(f"get, {label}: the transfer is over", b.wait_state(lambda s: s.get("transfer") is None, 5) is not False)
    finally:
        b.close()


def put_case(label, fault, want):
    b, _ = fresh("put-" + label.replace(" ", "-"))
    try:
        ph = P.connect(b)
        ph.fault["put"] = fault
        src = root / f"src-{label.replace(' ', '-')}.bin"
        src.write_bytes(DATA)
        b.command(["send", str(src)])
        L.until(10, lambda: "failed" in b.log())
        L.check(f"send, {label}: the phone keeps nothing", ph.received == {}, sorted(ph.received))
        L.check(f"send, {label}: the log says what failed, in words", want in b.log(), want)
    finally:
        b.close()


try:
    get_case("checksum", "digest", "a transfer from_phone failed: checksum")
    get_case("stream cut", "cut", "a transfer from_phone failed: cut")
    put_case("checksum", "digest", "a transfer to_phone failed: checksum")
    put_case("stream cut", "cut", "a transfer to_phone failed: cut")

    # a full disk: the free-space margin is set far above what this computer has, so the first file is refused
    b, folder = fresh("full-disk", stand_ins={"files": str(L.HERE / "_files_limits.py")},
                       env={"PK_LIMITS": json.dumps({"SPARE": 1 << 60})})
    try:
        ph = P.connect(b)
        ph.stock["img:1"] = ("made-up.jpg", "image/jpeg", DATA)
        b.command(["photos", "refresh"])
        time.sleep(0.5)
        b.command(["photo", "get", "img:1"])
        L.until(10, lambda: "failed" in b.log())
        L.check("a full disk here: nothing is saved and no part file is left", leftovers(folder) == [],
                leftovers(folder))
        L.check("a full disk here: the log says the computer is out of space",
                "a transfer from_phone failed: no_space_here" in b.log())
    finally:
        b.close()
finally:
    shutil.rmtree(root, ignore_errors=True)
L.finish()
