# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window's chords (Ctrl and Super with a key) are on only when the keys switch is on. With it off, no Home key
is sent for them; Escape still means Back."""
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

CTRL_SUPER = 0x11 | 0x88


def key(mods, *keys):
    ks = (list(keys) + [0] * 6)[:6]
    return bytes([13, 0, 0]) + struct.pack(">H", 8) + bytes([mods, 0, *ks])


chord = key(CTRL_SUPER, 0x1E)                  # Ctrl+Super+1: Home
on = touch.Fingers(chords=True).feed(chord, 1.0)
off = touch.Fingers(chords=False).feed(chord, 1.0)
L.check("with the keys switch on, Ctrl+Super+1 sends the Home key before the same report",
        on.endswith(off) and len(on) > len(off), on.hex())
L.check("with the keys switch off, Ctrl+Super+1 sends no Home key: the report alone",
        off == key(0x11), off.hex())            # Super is taken out of the report; Ctrl stays
escape = key(0, 0x29)
L.check("Escape means Back with the switch off too",
        touch.Fingers(chords=False).feed(escape, 1.0) == touch.Fingers(chords=True).feed(escape, 1.0)
        and touch.Fingers(chords=False).feed(escape, 1.0) != escape, "")
shift = key(CTRL_SUPER | 0x02, 0x1E)           # Ctrl+Super+Shift+1 is not a chord: the report passes as the keys switch says
L.check("with Shift held, Ctrl+Super+1 is not a chord, on or off",
        touch.Fingers(chords=True).feed(shift, 1.0) == touch.Fingers(chords=False).feed(shift, 1.0), "shift")
alt = key(CTRL_SUPER | 0x04, 0x1E)            # the same with Alt held
L.check("with Alt held, Ctrl+Super+1 is not a chord, on or off",
        touch.Fingers(chords=True).feed(alt, 1.0) == touch.Fingers(chords=False).feed(alt, 1.0), "alt")
L.finish()
