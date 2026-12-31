# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for the session bus and its notification server: a socket in the test's folder that answers
Notify. Each pop-up is written to <folder>/notify.log, one JSON list a line, in the words of
notify-send's options, so that a test reads what it would have read on the command line."""
import importlib.util
import json
import socket
import struct
import threading
from pathlib import Path



def load_bus():
    """The message format of service/bus.py, loaded by itself: the stand-in needs no other part of the service."""
    spec = importlib.util.spec_from_file_location("bus_for_tests", Path(__file__).resolve().parents[2] / "service/bus.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bus = None

ID = 41


def words(app, replaces, icon, summary, body, actions, hints, expire):
    out = ["--app-name", app, "-u", ("low", "normal", "critical")[hints["urgency"]]]
    out += ["--transient"] if hints.get("transient") else []
    out += ["--image", hints["image-path"]] if hints.get("image-path") else []
    out += ["--icon", icon] if icon else []
    out += ["-p", *(["-t", str(expire)] if expire >= 0 else []), *(["-r", str(replaces)] if replaces else []),
            summary, body]
    rows = json.loads(hints.get("omarchy-actions", "[]"))
    for row in rows:
        out += ["--action", row["label"], *row["argv"]]
    click = hints.get("omarchy-exec-argv")          # none: a click on the card does nothing, only its buttons do
    if rows and click is not None and json.loads(click) != rows[0]["argv"]:
        out += ["a click on the card runs something else"]
    if rows and click is None:
        out += ["no click"]
    return out


def reply(serial, signature, value):
    body = bytearray()
    bus._pack(body, signature, value)
    msg = bytearray(struct.pack("<cBBBII", b"l", 2, 1, 1, len(body), serial))
    bus._pack(msg, "a(yv)", [(5, bus.Variant("u", serial)), (8, bus.Variant("g", signature))])
    bus._pad(msg, 8)
    return bytes(msg + body)


def client(conn, log):
    with conn, conn.makefile("rb") as f:
        for answer in (b"OK 0123456789abcdef\r\n", b"AGREE_UNIX_FD\r\n", None):
            f.readline()
            if answer:
                conn.sendall(answer)
        while head := f.read(16):
            body_len, serial, fields_len = struct.unpack_from("<III", head, 4)
            rest = f.read(fields_len + (-fields_len % 8) + body_len)
            message = head + rest
            fields = dict(bus._unpack(message, 12, "a(yv)", "<")[0])
            if fields.get(3) == "Hello":
                conn.sendall(reply(serial, "s", ":1.1"))
                continue
            args, at = [], len(message) - body_len
            for t in bus._types(fields.get(8, "")):
                v, at = bus._unpack(message, at, t, "<")
                args.append(v)
            if fields.get(3) == "Notify":
                with open(log, "a") as out:
                    out.write(json.dumps(words(*args)) + "\n")
            conn.sendall(reply(serial, "u", ID))


def serve(folder):
    """Start it for this process's life; the address to give as DBUS_SESSION_BUS_ADDRESS."""
    global bus
    bus = bus or load_bus()
    folder = Path(folder)
    path = folder / "notify.sock"
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(path))
    s.listen()

    def accept():
        while True:
            try:
                conn = s.accept()[0]
            except OSError:
                return
            threading.Thread(target=client, args=(conn, folder / "notify.log"), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return f"unix:path={path}"
