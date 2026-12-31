#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A go-between for one Wayland client, for the session test: Hyprland asks for xdg_wm_base version 6 and the
compositor behind it offers 5 (sway does). Here the client is told 6 and its bind is changed to the version the
compositor has. Usage: wayland_bump.py REAL_SOCKET NEW_SOCKET. Tests only; nothing else in the repository runs it."""
import array
import os
import selectors
import socket
import struct
import sys

NAME = b"xdg_wm_base"
REAL_VERSION, CLIENT_VERSION = 5, 6
WL_DISPLAY, GET_REGISTRY = 1, 1
REGISTRY_BIND, REGISTRY_GLOBAL = 0, 0


def fix(buf, state, server):
    """Whole messages of buf, with the version of xdg_wm_base changed where it is announced or bound; the rest."""
    at, out = 0, bytearray(buf)
    while len(buf) - at >= 8:
        obj, word = struct.unpack_from("<II", buf, at)
        size, op = word >> 16, word & 0xFFFF
        if size < 8 or len(buf) - at < size:
            break
        if not server and obj == WL_DISPLAY and op == GET_REGISTRY:
            state["registries"].add(struct.unpack_from("<I", buf, at + 8)[0])
        if obj in state["registries"] and size > 16:
            n = struct.unpack_from("<I", buf, at + 12)[0]
            name_at = at + 16
            if bytes(buf[name_at:name_at + n]).rstrip(b"\0") == NAME:
                version_at = name_at + (n + 3 & ~3)
                if server and op == REGISTRY_GLOBAL:
                    struct.pack_into("<I", out, version_at, CLIENT_VERSION)
                elif not server and op == REGISTRY_BIND:
                    struct.pack_into("<I", out, version_at, REAL_VERSION)
        at += size
    return bytes(out[:at]), buf[at:]


def pump(client, real):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(real)
    sel = selectors.DefaultSelector()
    state = {"registries": set()}
    sel.register(client, selectors.EVENT_READ, (sock, False, [b""]))
    sel.register(sock, selectors.EVENT_READ, (client, True, [b""]))
    while True:
        for key, _ in sel.select():
            to, server, rest = key.data
            data, anc, _, _ = key.fileobj.recvmsg(65536, socket.CMSG_SPACE(4 * 28))
            fds = array.array("i")
            for _level, _kind, d in anc:
                fds.frombytes(d[:len(d) - len(d) % 4])
            if not data:
                return
            whole, rest[0] = fix(rest[0] + data, state, server)
            extra = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, fds)] if fds else []
            if whole or fds:
                sent = to.sendmsg([whole or b""], extra)
                to.sendall(whole[sent:])
            for f in fds:
                os.close(f)


if __name__ == "__main__":
    real, new = sys.argv[1:]
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(new)
    listener.listen(4)
    while True:
        conn, _ = listener.accept()
        if os.fork() == 0:
            try:
                pump(conn, real)
            finally:
                os._exit(0)
        conn.close()
