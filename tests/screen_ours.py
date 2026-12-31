# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window's checks on a loopback connection, in this process. ours(): with no scrcpy process held, nothing is
ours; a connection held by the process is ours; one held by another process is not. standin(): a port opened for a
window that closed while the port was opening is closed again and not kept, and the stand-in answers 1."""
import asyncio
import importlib.util
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SERVICE = HERE.parent / "service"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SERVICE))
import _lib as L  # noqa: E402

spec = importlib.util.spec_from_file_location("screen_ours_real", str(SERVICE / "screen.py"))
real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)


class Writer:
    """Only what ours() asks of a stream writer: the two ends of its connection."""

    def __init__(self, sock):
        self.ends = {"peername": sock.getpeername(), "sockname": sock.getsockname()}

    def get_extra_info(self, name):
        return self.ends.get(name)


def pair():
    """A connection on loopback: (the client end, the accepted end), both in this process."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    client = socket.create_connection(listener.getsockname())
    accepted, _ = listener.accept()
    listener.close()
    return client, accepted


client, accepted = pair()
mine = Writer(accepted)
L.check("no scrcpy process held: a connection is not ours",
        real.Part.ours(SimpleNamespace(proc=None), mine) is False, "proc None")
L.check("a connection held by the process is ours",
        real.Part.ours(SimpleNamespace(proc=SimpleNamespace(pid=os.getpid())), mine) is True, "own pid")
other = subprocess.Popen(["sleep", "20"])
try:
    L.check("a connection held by another process is not ours",
            real.Part.ours(SimpleNamespace(proc=SimpleNamespace(pid=other.pid)), mine) is False, "other pid")
finally:
    other.kill()
    other.wait()
client.close()
accepted.close()


class Reader:
    def __init__(self, line):
        self.line = line

    async def readline(self):
        return self.line


class Server:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def part(session_ends_during_open):
    """A window part with one session open, and a port the stand-in may open for it."""
    p = object.__new__(real.Part)
    p.session = {"forward": None, "over": asyncio.Event(), "writers": [], "tickets": [], "count": 0}
    p.svc = SimpleNamespace(spawn=lambda coro: coro.close())
    made = Server()

    async def start_server(*args, **kwargs):
        if session_ends_during_open:
            p.session = None
        return made
    real.asyncio.start_server = start_server
    return p, made


async def forward(p):
    out = []

    class Out:
        def write(self, data):
            out.append(json.loads(data))

        async def drain(self):
            pass

        def close(self):
            pass
    line = json.dumps(["forward", "tcp:20001", "localabstract:scrcpy_0a1b2c3d"]).encode() + b"\n"
    await p.standin(Reader(line), Out())
    return [x["code"] for x in out if "code" in x]


original = real.asyncio.start_server
try:
    p, made = part(session_ends_during_open=False)
    codes = asyncio.run(forward(p))
    L.check("a window that stays open: its port is kept and the stand-in answers 0",
            codes == [0] and p.session["forward"] is made and not made.closed, codes)

    p, made = part(session_ends_during_open=True)
    codes = asyncio.run(forward(p))
    L.check("a window that closed while the port opened: the port is closed, not kept, the answer is 1",
            codes == [1] and made.closed and p.session is None, codes)
finally:
    real.asyncio.start_server = original
L.finish()
