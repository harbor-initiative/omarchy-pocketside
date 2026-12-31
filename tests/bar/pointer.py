# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A mouse for the hidden desktop: presses the left button at a point, holds it, and lets go, over Wayland's virtual
pointer protocol. A headless sway has no pointer of its own, and a press made inside Qt never reaches the handlers that
a real one reaches. It speaks only to the display named by WAYLAND_DISPLAY, which the test sets to its own.
With DX DY AFTER the pointer moves by that much AFTER milliseconds into the hold.
Usage: python3 -I pointer.py X Y MILLISECONDS [DX DY AFTER]"""
import os
import socket
import struct
import sys
import time

WIDTH, HEIGHT = 1400, 2600        # the hidden desktop's output
LEFT = 0x110


def text(s):
    raw = s.encode() + b"\0"
    return struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


class Display:
    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(10)
        self.sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        self.data = b""

    def send(self, obj, opcode, body=b""):
        self.sock.sendall(struct.pack("<II", obj, (8 + len(body)) << 16 | opcode) + body)

    def event(self):
        while len(self.data) < 8 or len(self.data) < struct.unpack_from("<I", self.data, 4)[0] >> 16:
            more = self.sock.recv(4096)
            if not more:
                raise RuntimeError("the desktop closed the connection")
            self.data += more
        obj, word = struct.unpack_from("<II", self.data)
        size, opcode = word >> 16, word & 0xFFFF
        body, self.data = self.data[8:size], self.data[size:]
        return obj, opcode, body

    def sync(self, number, seen=lambda *a: None):
        """Waits until the desktop has handled everything sent so far."""
        self.send(1, 0, struct.pack("<I", number))
        while True:
            obj, opcode, body = self.event()
            if obj == number:
                return
            if obj == 1 and opcode == 0:
                raise RuntimeError("the desktop refused a request")
            seen(obj, opcode, body)


def main(x, y, ms, dx=0, dy=0, after=0):
    d = Display()
    offered = {}

    def note(obj, opcode, body):
        if obj == 2 and opcode == 0:
            name, length = struct.unpack_from("<II", body)
            offered[body[8:8 + length - 1].decode()] = name

    d.send(1, 1, struct.pack("<I", 2))                       # the registry is object 2
    d.sync(3, note)
    interface = "zwlr_virtual_pointer_manager_v1"
    d.send(2, 0, struct.pack("<I", offered[interface]) + text(interface) + struct.pack("<II", 1, 4))
    d.send(4, 0, struct.pack("<II", 0, 5))                   # a pointer on the default seat: object 5
    d.sync(6)
    time.sleep(0.3)                                          # the programs take note that there is a mouse now

    def now():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(to_x, to_y):
        d.send(5, 1, struct.pack("<IIIII", now(), to_x, to_y, WIDTH, HEIGHT))
        d.send(5, 4)

    def button(state):
        d.send(5, 2, struct.pack("<III", now(), LEFT, state))
        d.send(5, 4)

    move(x - 1, y)
    d.sync(7)
    time.sleep(0.1)
    move(x, y)
    d.sync(8)
    time.sleep(0.1)
    button(1)
    d.sync(9)
    if dx or dy:
        time.sleep(after / 1000)
        move(x + dx, y + dy)
        d.sync(10)
        ms -= after
    time.sleep(ms / 1000)
    button(0)
    d.sync(11 if dx or dy else 10)      # the desktop takes new numbers only in order
    time.sleep(0.2)


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
