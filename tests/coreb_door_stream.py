# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A data stream with a door and no ticket is handed to one task that owns the writer and closes it in every
case; wrong side, bad port or no kit closes it with no byte; at most 48 door tasks run."""
import json
import socket
import ssl
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-door-option-"))
KIT = ROOT / "kit"
KIT.mkdir(mode=0o700)
(KIT / "option.json").write_text(json.dumps({"name": "kit", "title": "Kit", "says": "The kit option.",
                                             "phone": False, "app": False, "needs": [], "programs": [],
                                             "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(KIT / "__init__.py").write_text(
    "import asyncio\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    async def door(self, port, reader, writer):\n"
    "        if port == 1024:\n"
    "            writer.write(b'hi')\n"
    "            await writer.drain()\n"
    "            return True\n"
    "        if port == 1025:\n"
    "            return False\n"
    "        if port == 1026:\n"
    "            raise RuntimeError('door fault')\n"
    "        if port == 1030:\n"
    "            await asyncio.sleep(30)\n"
    "            return True\n"
    "        return False\n")
EMPTY = Path(tempfile.mkdtemp(prefix="coreb-door-empty-"))


def door_peer(box, port, who="bridge"):
    first = json.dumps({"v": 1, "who": who, "stream": "data", "door": port}).encode() + b"\n"
    return L.Peer(box, who=who, stream="data", first=first).dial(reading=False)


def until_eof(sock, timeout=2.0):
    sock.settimeout(timeout)
    out = b""
    try:
        while True:
            piece = sock.recv(4096)
            if not piece:
                return out, True
            out += piece
    except (socket.timeout, TimeoutError):
        return out, False
    except (ssl.SSLError, OSError):
        return out, True


def fresh_box(**kw):
    return L.Box(settings={"on": {"kit": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                 patch={"parts.OPTIONS_DIR": str(ROOT)}, **kw).start()


box = fresh_box()
try:
    p = door_peer(box, 1024)
    data, eof = until_eof(p.sock)
    L.check("a door that writes and returns True sends its bytes and then closes",
            data == b"hi" and eof, (data, eof))
    p.close()

    p = door_peer(box, 1025)
    data, eof = until_eof(p.sock)
    L.check("a door that returns False: the peer sees the end of the stream and nothing else",
            data == b"" and eof, (data, eof))
    p.close()

    p = door_peer(box, 1026)
    data, eof = until_eof(p.sock)
    L.check("a door that throws: the peer sees the end of the stream and nothing else",
            data == b"" and eof, (data, eof))
    p.close()

    for port in ("1024", 1023, 65536, True):
        p = door_peer(box, port)
        data, eof = until_eof(p.sock)
        L.check(f"a door of {port!r} is closed with no byte", data == b"" and eof, (data, eof))
        p.close()

    p = door_peer(box, 1024, who="app")
    data, eof = until_eof(p.sock)
    L.check("a door line from the app is closed with no byte", data == b"" and eof, (data, eof))
    p.close()

    live = [door_peer(box, 1030) for _ in range(48)]
    time.sleep(0.3)
    bad = False
    for x in live:
        x.sock.settimeout(0.01)
        try:
            chunk = x.sock.recv(1)
            if chunk == b"":
                bad = True
        except (socket.timeout, TimeoutError):
            pass
        except (ssl.SSLError, OSError):
            bad = True
    L.check("48 door streams stay open while their tasks wait", not bad, bad)
    extra = door_peer(box, 1030)
    data, eof = until_eof(extra.sock)
    L.check("the 49th door stream is closed at once with no byte", data == b"" and eof, (data, eof))
    for x in live + [extra]:
        x.close()
finally:
    box.close()

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}, patch={"parts.OPTIONS_DIR": str(EMPTY)}).start()
try:
    p = door_peer(box, 1024)
    data, eof = until_eof(p.sock)
    L.check("a door with no kit loaded is closed with no byte", data == b"" and eof, (data, eof))
    p.close()
finally:
    box.close()
L.finish()
