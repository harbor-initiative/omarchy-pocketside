# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Files both ways at 0 B, 1 B and 5 MB: each arrives whole with the same bytes, a file that comes from the phone is
kept private (0600), and each transfer is logged by its sizes only. The phone is a stand-in with made-up content."""
import hashlib
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

SIZES = [("empty", 0), ("one", 1), ("five", 5 << 20)]


def made_up(n):
    return (b"pocketside made-up content, not anyone's data\n" * (n // 45 + 1))[:n]


def sha(b):
    return hashlib.sha256(b).hexdigest()


root = Path(tempfile.mkdtemp(prefix="pk-w2e-"))
photos, files, src = root / "photos", root / "files", root / "src"
for d in (photos, files, src):
    d.mkdir()
b = P.box(settings={"folders": {"photos": str(photos), "files": str(files)}}, options=("photos",))
try:
    ph = P.connect(b)
    for i, (label, n) in enumerate(SIZES, start=1):
        data = made_up(n)
        ph.stock[f"img:{i}"] = (f"sample-{label}.jpg", "image/jpeg", data)
    b.command(["photos", "refresh"])
    time.sleep(0.5)
    for i, (label, n) in enumerate(SIZES, start=1):
        data = made_up(n)
        f = src / f"to-phone-{label}.bin"
        f.write_bytes(data)
        t0 = time.monotonic()
        ok, _ = b.command(["send", str(f)])
        L.until(20, lambda: f.name in ph.received)
        got = ph.received.get(f.name)
        ms = int((time.monotonic() - t0) * 1000)
        L.check(f"send {label} ({n} B) to the phone: it arrives whole", bool(ok and got is not None and sha(got) == sha(data)),
                f"{ms} ms")
        ok, _ = b.command(["photo", "get", f"img:{i}"])
        target = photos / "From phone" / f"sample-{label}.jpg"
        t0 = time.monotonic()
        arrived = L.until(20, lambda: target.exists() and target.stat().st_size == n and target)
        ms = int((time.monotonic() - t0) * 1000)
        same = bool(arrived and sha(target.read_bytes()) == sha(data))
        L.check(f"get {label} ({n} B) from the phone: it arrives whole", bool(ok and same), f"{ms} ms")
        if arrived:
            mode = stat.S_IMODE(target.stat().st_mode)
            L.check(f"get {label}: the file is private (0600)", mode == 0o600, oct(mode))
    log = b.log()
    L.check("the log names each transfer by its size and time only", "a file went to the phone: 5242880 bytes" in log
            and "a file came from the phone: 0 bytes" in log and "made-up" not in log, "log checked")
finally:
    b.close()
    shutil.rmtree(root, ignore_errors=True)
L.finish()
