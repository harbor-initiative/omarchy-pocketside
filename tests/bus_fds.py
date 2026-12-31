# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The bus's descriptors, on the real parser: a read that brings three descriptors and a message that names one keeps
that one for its handler and closes the two no message named; a count that is a boolean or negative names none. Built
from the bus module's own encoder, with a socket stand-in that delivers the bytes and the descriptors. No bus, no
network, no desktop."""
import array
import os
import socket
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import bus  # noqa: E402


def message(kind, serial, fields, sig, args):
    """One D-Bus message, as the bus module lays it out (little endian)."""
    body = bytearray()
    for t, v in zip(bus._types(sig), args):
        bus._pack(body, t, v)
    if sig:
        fields = fields + [(8, bus.Variant("g", sig))]
    head = bytearray(struct.pack("<cBBBII", b"l", kind, 1, 1, len(body), serial))
    bus._pack(head, "a(yv)", fields)
    bus._pad(head, 8)
    return bytes(head + body)


class Feed:
    """A socket that hands out one read: the bytes and the descriptors that came with them."""

    def __init__(self, data, fds):
        self.data, self.fds, self.done = data, fds, False

    def recvmsg(self, size, control, flags):
        if self.done:
            raise BlockingIOError()
        self.done = True
        ancillary = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", self.fds).tobytes())]
        return self.data, ancillary, 0, None


def is_open(fd):
    try:
        os.fstat(fd)
        return True
    except OSError:
        return False


def read_with(data, fds):
    """The bus reads once: returns what the handler got, and which of the descriptors are still open."""
    got = []
    b = bus.Bus("unix:path=/unused")
    b.sock = Feed(data, fds)
    b.handlers.append(lambda path, interface, member, args: got.append(args))
    b._read()
    still = [fd for fd in fds if is_open(fd)]
    return got, still


def pipes(n):
    return [fd for _ in range(n) for fd in os.pipe()]


# one of three descriptors that came with the read is named by the message: the others are closed
fds = pipes(3)
signal = message(4, 1, [(1, bus.Variant("o", "/x")), (2, bus.Variant("s", "x.y")), (3, bus.Variant("s", "Z")),
                        (9, bus.Variant("u", 1))], "h", [0])
got, still = read_with(signal, fds)
L.check("a read of three descriptors, one named: the named one is kept, the two unnamed are closed",
        got and got[0] and len(still) == 1 and still[0] == fds[0], (got, still, fds))
for fd in still:
    os.close(fd)
for fd in fds[1:]:
    if is_open(fd):
        os.close(fd)

# two messages name one each: the first two are kept for them, the third is closed
fds = pipes(3)
two = (message(4, 1, [(1, bus.Variant("o", "/x")), (2, bus.Variant("s", "x.y")), (3, bus.Variant("s", "Z")),
                      (9, bus.Variant("u", 1))], "h", [0])
       + message(4, 2, [(1, bus.Variant("o", "/x")), (2, bus.Variant("s", "x.y")), (3, bus.Variant("s", "Z")),
                        (9, bus.Variant("u", 1))], "h", [0]))
got, still = read_with(two, fds)
L.check("two messages that each name a descriptor keep two, and the third is closed",
        len(got) == 2 and len(still) == 2 and still == fds[:2], (len(got), still))
for fd in still:
    os.close(fd)
for fd in fds[2:]:
    if is_open(fd):
        os.close(fd)

# a count that is a boolean or negative names no descriptor
L.check("a boolean count names no descriptor", bus._fd_count({9: True}) == 0)
L.check("a negative count names no descriptor", bus._fd_count({9: -2}) == 0)
L.check("a count of two names two", bus._fd_count({9: 2}) == 2)
fds = pipes(2)
flag = message(4, 3, [(1, bus.Variant("o", "/x")), (2, bus.Variant("s", "x.y")), (3, bus.Variant("s", "Z")),
                      (9, bus.Variant("u", True))], "", [])
got, still = read_with(flag, fds)
L.check("a message whose count is a boolean keeps no descriptor: both are closed", still == [], still)
L.finish()
