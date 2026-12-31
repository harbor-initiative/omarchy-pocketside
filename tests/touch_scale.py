# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The distances of the two-finger gestures are fitted to a phone 1080 px wide. On another phone they scale with its
width, so that a gesture covers the same part of the screen: at 540 px half the distance, at 2160 px twice."""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "service"))
sys.path.insert(0, str(HERE))
import _trace  # noqa: E402
_trace.install()
import touch  # noqa: E402
import _lib as L  # noqa: E402


def swipe(w, h, dy):
    """A two-finger scroll at the centre of a w x h screen. Distances that are whole wheel notches pass as a wheel,
    so the gesture uses a distance that is not one."""
    return struct.pack(">BiiHHhhI", 3, w // 2, h // 2, w, h, 0, dy, 0)


def run(w, h):
    f = touch.Fingers()
    out = b""
    for i in range(4):
        out += f.feed(swipe(w, h, 900), 1.0 + i * 0.01)     # one way: the distances add up
    return f, out


for w, h, k in ((1080, 2340, 1.0), (540, 1170, 0.5), (2160, 4680, 2.0)):
    f, out = run(w, h)
    L.check(f"a {w} px wide screen: the layer scales its distances by {k}", abs(f.k - k) < 1e-9, str(f.k))
_, at_1080 = run(1080, 2340)
_, at_540 = run(540, 1170)
L.check("the same swipe on a narrower screen gives different output", at_540 != at_1080, "")
L.finish()
