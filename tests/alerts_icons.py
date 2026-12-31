# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/icons.py: an app's picture is a 96 x 96 PNG we can read; its requests stay few and bounded; what the app
never answers is not waited for; the folder is ours alone. Also the Do Not Disturb state the shell writes, as the
pop-ups read it. Works on a temporary folder; touches no real state."""
import base64
import json
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import alerting  # noqa: E402
import icons  # noqa: E402


def sample(seed=3):
    return bytes((seed * 31 + i * 7) % 256 for i in range(icons.SIZE * icons.SIZE * 4))


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png_with(width=96, height=96, depth=8, color=6, interlace=0, extra=b""):
    raw = b"".join(b"\0" + bytes(width * 4) for _ in range(height))
    return (icons.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, color, 0, 0, interlace))
            + extra + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


# the picture round trip: what we write reads back as the same pixels
rgba = sample()
L.check("our PNG reads back as the same 96 x 96 pixels", icons.pixels(icons.png(rgba)) == rgba)
for label, data in (("a 95 x 96 picture", png_with(width=95)),
                    ("a 16-bit picture", png_with(depth=16)),
                    ("a grey picture", png_with(color=0)),
                    ("an interlaced picture", png_with(interlace=1)),
                    ("an animated picture", png_with(extra=chunk(b"acTL", struct.pack(">II", 2, 0)))),
                    ("a file that is not a PNG", b"GIF89a" + bytes(20)),
                    ("a picture over the size limit", icons.png(rgba) + bytes(icons.MAX_BYTES))):
    try:
        icons.pixels(data)
        ok = False
    except ValueError:
        ok = True
    L.check(f"{label} is refused", ok)

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp) / "icons"
    ic = icons.Icons(folder)
    asks = ic.want("com.example.chat", "v1")
    L.check("an alert's app is asked for its picture once", len(asks) == 1 and asks[0]["do"] == "icon")
    L.check("the same app is not asked again while the request is out", ic.want("com.example.chat", "v1") == [])
    many = []
    for n in range(10):
        many += ic.want(f"com.example.app{n}", "v1")
    L.check("at most four requests are on their way (the rest wait)", len(ic.asked) == icons.AT_ONCE)
    rid = asks[0]["id"]
    new, more = ic.answer({"re": rid, "ok": True, "png": base64.b64encode(icons.png(rgba)).decode()})
    L.check("an answered picture is kept, and the next request is sent", new is True and len(more) == 1
            and ic.path("com.example.chat", "v1") is not None)
    L.check("the kept picture is ours, in a folder only we read", oct(folder.stat().st_mode & 0o777) == "0o700"
            and oct(Path(ic.path("com.example.chat", "v1")).stat().st_mode & 0o777) == "0o600")
    ic.lost()
    bad = ic.want("com.example.bad", "v9")[0]["id"]
    new, _ = ic.answer({"re": bad, "ok": True, "png": base64.b64encode(b"not a picture").decode()})
    L.check("an answer that is not a picture is refused, and not asked again",
            new is False and ic.want("com.example.bad", "v9") == [] and ic.path("com.example.bad", "v9") is None)
    L.check("an answer nobody asked for is ignored", ic.answer({"re": "nope", "ok": True}) == (False, []))
    ic.lost()
    none = ic.want("com.example.none", "v2")[0]["id"]
    L.check("an app that says it has no picture is not waited for",
            ic.answer({"re": none, "ok": False}) == (False, []) and "com.example.none" not in str(ic.asked))
    ic.lost()
    L.check("when the app's connection ends, what it never answered is cleared", ic.asked == {} and not ic.waiting)
    old = icons.MAX_FILES
    icons.MAX_FILES = 3
    try:
        for n in range(6):
            r = ic.want(f"com.example.many{n}", "x")
            if r:
                ic.answer({"re": r[0]["id"], "ok": True, "png": base64.b64encode(icons.png(sample(n))).decode()})
            ic.lost()
        L.check("at most the limit of pictures is kept (the newest)",
                len(list(folder.glob("*.png"))) == 3)
    finally:
        icons.MAX_FILES = old
    ic.clear()
    L.check("clearing removes the folder", not folder.exists())

# the Do Not Disturb state the shell writes: read as the pop-ups read it
with tempfile.TemporaryDirectory() as tmp:
    state = Path(tmp) / "quiet.json"
    quiet = alerting.Quiet.__new__(alerting.Quiet)
    quiet.dnd, quiet.outputs, quiet.focused, quiet.deck = False, {}, None, None
    alerting.Quiet.FILE = state
    state.write_text(json.dumps({"dnd": True}))
    L.check("Do Not Disturb on in the shell's file is read as on", quiet.read_dnd() is True)
    state.write_text(json.dumps({"dnd": False}))
    L.check("Do Not Disturb off is read as off", quiet.read_dnd() is False)
    state.write_text("{not json")
    L.check("a state file that is not JSON is read as Do Not Disturb off", quiet.read_dnd() is False)
    state.unlink()
    L.check("no state file is read as Do Not Disturb off", quiet.read_dnd() is False)
    quiet.dnd = True
    L.check("Do Not Disturb holds the pop-ups by itself", quiet.now() is True)
    quiet.dnd = False
    quiet.focused, quiet.outputs = "DP-1", {"DP-1": True, "DP-2": False}
    L.check("full screen on the target monitor holds the pop-ups by itself", quiet.now() is True)
    quiet.outputs = {"DP-1": False, "DP-2": True}
    L.check("full screen on another monitor does not hold them: the target's own is read", quiet.now() is False)
    quiet.outputs = {"DP-1": False, "DP-2": False}
    L.check("neither holds them", quiet.now() is False)

L.finish()
