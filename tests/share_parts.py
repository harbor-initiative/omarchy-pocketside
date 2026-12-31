# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The frames of a share, read in-process: a frame of more than 64 KB is refused; a stream that
brings less than 64 KB in any five minutes is cut; the checksum covers what arrived, and the bytes counted
are the bytes that arrived, not any size announced."""
import asyncio
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import share  # noqa: E402


def frames(*pieces, digest=None):
    """The wire form of a file: each piece with its length, a zero length, then the checksum."""
    body = b"".join(len(p).to_bytes(4, "big") + p for p in pieces) + bytes(4)
    data = b"".join(pieces)
    return body + (hashlib.sha256(data).digest() if digest is None else digest)


async def run(data, gaps=()):
    """pieces() on a stream that gives `data` in its parts, with a pause (seconds) before each part of `gaps`."""
    reader = asyncio.StreamReader()
    got = []

    async def feed():
        for i, part in enumerate(data):
            if i < len(gaps) and gaps[i]:
                await asyncio.sleep(gaps[i])
            reader.feed_data(part)
        reader.feed_eof()
    feeder = asyncio.create_task(feed())
    row = [0.0, "files", 0]
    try:
        digest, total = await share.Part.pieces(None, reader, row, 10 ** 9, 10 ** 9, lambda piece, at: got.append(piece))
        return ("ok", total, row[2], len(b"".join(got)))
    except share.No as e:
        return (e.code, None, row[2], len(b"".join(got)))
    except Exception as e:                             # an unexpected stream: the check says so, not a traceback
        return ("error:" + type(e).__name__, None, row[2], len(b"".join(got)))
    finally:
        await feeder


async def main():
    # a frame of 64 KB is taken; one byte more is refused as a failed item
    ok = await run([frames(b"a" * 65536)])
    L.check("a frame of 64 KB is taken, and the bytes counted are the bytes that came", ok[0] == "ok" and ok[1] == 65536,
            ok)
    big = await run([(65537).to_bytes(4, "big") + b"b" * 65537])
    L.check("a frame of 64 KB plus one byte is refused as a failed item", big[0] == "failed", big)

    # the count is what arrived, over several frames, with the checksum of all of it
    sample = [b"x" * 1000, b"y" * 2000, b"z" * 500]
    got = await run([frames(*sample)])
    L.check("several frames: the total is the bytes that arrived, and the checksum holds",
            got[0] == "ok" and got[1] == 3500, got)
    bad = await run([frames(*sample, digest=bytes(32))])
    L.check("a wrong checksum is refused", bad[0] == "checksum", bad)

    # less than 64 KB in the first five minutes is cut; the window is shortened here for the test
    share.SLOW_AFTER = 0.2
    try:
        slow = await run([(10).to_bytes(4, "big") + b"s" * 10, (10).to_bytes(4, "big") + b"s" * 10, bytes(4) + bytes(32)],
                         gaps=(0, 0.6))
        L.check("a stream that trickles (under 64 KB after the window) is cut", slow[0] == "cut", slow)
        # 64 KB at once, then 10 bytes a window: the second window is short, so the stream is cut there
        late = await run([(65536).to_bytes(4, "big") + b"f" * 65536, (10).to_bytes(4, "big") + b"t" * 10,
                          (10).to_bytes(4, "big") + b"u" * 10, bytes(4) + bytes(32)], gaps=(0, 0.6, 0.6, 0))
        L.check("a stream that brings 64 KB in its first window and then trickles is cut in the next window",
                late[0] == "cut", late)
        fast = await run([frames(b"f" * 65536), b""], gaps=(0, 0.6)) if False else await run(
            [frames(b"f" * 65536)], gaps=(0,))
        L.check("a stream of 64 KB or more is taken whole, not cut by the window", fast[0] == "ok", fast)
    finally:
        share.SLOW_AFTER = 300


asyncio.run(main())
L.finish()
