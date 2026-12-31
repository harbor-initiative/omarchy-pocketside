# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A transfer can be stopped, two can run one after the other without mixing, and a service restarted in the middle
of a transfer leaves no part file behind when it starts again."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

root = Path(tempfile.mkdtemp(prefix="pk-w2e-"))
photos, src = root / "photos", root / "src"
photos.mkdir()
src.mkdir()
DATA = b"made-up content for the cancel test\n" * 50000
b = P.box(settings={"folders": {"photos": str(photos), "files": str(photos)}}, options=("photos",))
try:
    ph = P.connect(b)
    ph.fault["put"] = "stall"                 # the phone takes half, then waits: the transfer is in the middle
    f = src / "stalled.bin"
    f.write_bytes(DATA)
    b.command(["send", str(f)])
    L.until(5, lambda: b.wait_state(lambda s: s.get("transfer") is not None, 1))
    ok, text = b.command(["cancel"])
    L.check("cancel in the middle: the command says it was cancelled", ok and text == "Cancelled.", text)
    L.check("cancel in the middle: the state has no transfer any more",
            bool(b.wait_state(lambda s: s.get("transfer") is None, 5)))
    time.sleep(5)
    L.check("cancel in the middle: the phone keeps nothing", "stalled.bin" not in ph.received, sorted(ph.received))

    ph.fault.clear()
    one, two = src / "first.bin", src / "second.bin"
    one.write_bytes(b"first made-up file\n" * 20000)
    two.write_bytes(b"second made-up file\n" * 20000)
    b.command(["send", str(one)])
    b.command(["send", str(two)])
    L.until(20, lambda: "first.bin" in ph.received and "second.bin" in ph.received)
    L.check("two at once: both arrive whole, one after the other",
            ph.received.get("first.bin") == one.read_bytes() and ph.received.get("second.bin") == two.read_bytes())

    ph.fault["get"] = "stall"
    ph.stock["img:1"] = ("restart.jpg", "image/jpeg", DATA)
    b.command(["photos", "refresh"])
    time.sleep(0.5)
    b.command(["photo", "get", "img:1"])
    folder = photos / "From phone"
    L.until(5, lambda: folder.exists() and any(p.name.endswith(".part") for p in folder.iterdir()))
    before = sorted(p.name for p in folder.iterdir()) if folder.exists() else []
    L.check("restart: a part file exists while the transfer is in the middle", any(
        n.endswith(".part") for n in before), before)
    b.stop()
    b.start()
    L.check("restart: the service is up again", bool(L.until(10, b.up)))
    after = sorted(p.name for p in folder.iterdir()) if folder.exists() else []
    L.check("restart: no part file is left after it starts", not any(n.endswith(".part") for n in after), after)
finally:
    b.close()
    shutil.rmtree(root, ignore_errors=True)
L.finish()
