# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the touch translator has written is not kept for a replay after a fault: the message is taken out of the
unsent bytes when it is written on, so a fault after that sends nothing twice."""
import asyncio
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

KEY = struct.pack(">BBIII", 0, 0, 4, 0, 0)     # one key message: 14 bytes


class Reader:
    def __init__(self, data):
        self.data = data

    async def read(self, n):
        out, self.data = self.data, b""
        return out


class Writer:
    def __init__(self):
        self.sent = b""

    def write(self, data):
        self.sent += data

    async def drain(self):
        pass


async def scenario():
    tap = touch.Tap(Reader(KEY), Writer())
    await tap.read(65536)
    tap.write(KEY)
    return tap.unsent, tap.writer.sent


unsent, sent = asyncio.run(scenario())
L.check("a whole message, once written on, is not kept as unsent", unsent == b"", unsent.hex())
L.check("and it went out once", sent == KEY, sent.hex())
L.finish()
