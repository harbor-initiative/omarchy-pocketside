#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The input filter between scrcpy and the phone: only listed keys to write and move pass, no home, power, search,
assistant or call keys and no Meta or Alt+Tab; Back becomes a key that does not wake; hover is not use; unknown
messages and kinds outside the allowlist close the connection; a filter whose window ended closes too."""
import asyncio
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(LAB := (HERE.parent / "service"))]
import _lib as L  # noqa: E402

import importlib.util
spec = importlib.util.spec_from_file_location("option_apps_input", HERE.parent / "options" / "apps" / "__init__.py")
M = importlib.util.module_from_spec(spec)
sys.modules["option_apps_input"] = M
spec.loader.exec_module(M)


class Writer:
    def __init__(self):
        self.out = bytearray()
        self.closed = False
        self.drained = 0

    def write(self, data):
        if self.closed:
            raise ConnectionResetError
        self.out += data

    async def drain(self):
        self.drained += 1

    def close(self):
        self.closed = True


class Apps:
    def __init__(self):
        self.closed = 0
        self.wish = {"id": "test-boot:1", "seen": "1.c1", "package": "com.example.chat", "n": 1}
        self.touched = 0.0
        self.n = 10

    def now(self):
        self.n += 1
        return float(self.n)


def key(action, code, held=0):
    return struct.pack(">BBIII", 0, action, code, 0, held)


def touch(action, x=10, y=10):
    # scrcpy 5.0.1 touch: type, action, then 30 bytes the filter does not read
    return bytes([2, action]) + b"\0" * 30


def text(s):
    b = s.encode()
    return struct.pack(">BI", 1, len(b)) + b


def fresh():
    w, a = Writer(), Apps()
    return M.Filter(w, a), w, a


# listed keys pass unchanged
f, w, a = fresh()
m = key(0, 29)                                  # A down
f.write(m)
L.check("a listed key passes unchanged", bytes(w.out) == m and not w.closed, bytes(w.out))
L.check("a key press counts as use", a.touched > 0, a.touched)

# home, power, search, assistant and call keys do not pass
for name, code in (("home", 3), ("power", 26), ("search", 84), ("assistant", 219), ("call", 5),
                   ("unknown key", 999)):
    f, w, a = fresh()
    f.write(key(0, code))
    L.check(f"{name} key passes nothing and the connection stays open",
            bytes(w.out) == b"" and not f.dead and not w.closed, (code, bytes(w.out), f.dead))

# Meta and Alt+Tab are refused, Tab alone passes
f, w, a = fresh()
f.write(key(0, 29, 0x10000))
L.check("a key with Meta held passes nothing", bytes(w.out) == b"", bytes(w.out))
f, w, a = fresh()
f.write(key(0, M.TAB, M.ALT))
L.check("Alt+Tab passes nothing", bytes(w.out) == b"", bytes(w.out))
f, w, a = fresh()
f.write(key(0, M.TAB))
L.check("Tab alone passes", bytes(w.out) == key(0, M.TAB), bytes(w.out))
f, w, a = fresh()
f.write(key(2, 29))
L.check("a key action above release closes the connection", f.dead and w.closed, (f.dead, w.closed))

# Back-or-on becomes a Back key that never wakes
f, w, a = fresh()
f.write(bytes([M.BACK_OR_ON, 0]))
L.check("Back-or-on becomes a Back key press",
        bytes(w.out) == struct.pack(">BBIII", 0, 0, 4, 0, 0), bytes(w.out))

# text and scroll pass; PLAIN panels pass; an unknown kind closes the connection
f, w, a = fresh()
m = text("hello")
f.write(m)
L.check("text passes unchanged and counts as use", bytes(w.out) == m and a.touched > 0, bytes(w.out))
f, w, a = fresh()
m = bytes([3]) + b"\0" * 20                                      # scroll, 21 bytes
f.write(m)
L.check("scroll passes unchanged", bytes(w.out) == m, (bytes(w.out), m))
f, w, a = fresh()
for kind in (7, 17):
    f.write(bytes([kind]))
L.check("plain panel messages pass", bytes(w.out) == bytes([7, 17]), bytes(w.out))
f, w, a = fresh()
f.write(bytes([8, 0]))
L.check("break: a kind not in the allowlist passes nothing and closes the connection",
        bytes(w.out) == b"" and f.dead and w.closed, (bytes(w.out), f.dead, w.closed))

# touch: hover does not count as use; a down does
f, w, a = fresh()
f.write(touch(7))
L.check("a hovering pointer passes and is not use", bytes(w.out) == touch(7) and a.touched == 0,
        (bytes(w.out), a.touched))
f.write(touch(0))
L.check("a finger down passes and is use", bytes(w.out) == touch(7) + touch(0) and a.touched > 0,
        (len(w.out), a.touched))

# partial message waits for the rest; an unknown length closes
f, w, a = fresh()
m = text("split")
f.write(m[:3])
L.check("a partial message waits", bytes(w.out) == b"" and not f.dead, bytes(w.out))
f.write(m[3:])
L.check("the rest completes it", bytes(w.out) == m, bytes(w.out))
f, w, a = fresh()
f.write(bytes([99]))
L.check("an unknown message type closes the connection", f.dead and w.closed, (f.dead, w.closed))
f, w, a = fresh()
huge = struct.pack(">BI", 1, M.MESSAGE_MOST + 1)
f.write(huge)
L.check("a message over the size limit closes the connection", f.dead and w.closed, (f.dead, w.closed))

# a filter for a closed window or without a wish closes and sends nothing
f, w, a = fresh()
a.closed += 1
f.write(key(0, 29))
L.check("a window already closed closes the filter", f.dead and w.closed and bytes(w.out) == b"",
        (f.dead, w.closed, bytes(w.out)))
f, w, a = fresh()
a.wish = None
f.write(key(0, 29))
L.check("a filter without a wish closes", f.dead and w.closed and bytes(w.out) == b"",
        (f.dead, w.closed, bytes(w.out)))

# dead writes are ignored; drain raises for the screen's pump
f, w, a = fresh()
f.close()
f.write(key(0, 29))
try:
    asyncio.run(f.drain())
    raised = False
except ConnectionResetError:
    raised = True
L.check("after close writes are ignored and drain raises", bytes(w.out) == b"" and raised, (bytes(w.out), raised))
L.finish()
