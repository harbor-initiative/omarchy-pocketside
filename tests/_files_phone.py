# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's side of the file, clipboard and page verbs, for the tests. A Phone is a Peer that answers those verbs,
dials the data stream it is given a ticket for, and keeps what it holds (its files and its clipboard) in memory.
Faults, set by name in `fault`: "digest" (a wrong checksum), "cut" (the stream ends half way), "silent" (no reply)."""
import hashlib
import contextlib
import json
import os
import queue
import socket
import ssl
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

FILES_FAKE = L.HERE / "_files_fake"
CAN = ["open-link", "newest", "clip", "put", "get"]
STALL_FOR = 4                    # seconds a "stall" fault waits half way


def read_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(65536, n - len(buf)))
        if not chunk:
            raise EOFError("cut")
        buf += chunk
    return bytes(buf)


class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.stock = {}         # item ("img:N", "doc:N") -> (name, mime, bytes), what a get gives
        self.received = {}      # name -> bytes the computer put on the phone (put)
        self.clip = None        # (bytes, sensitive) of the phone's clipboard, or None
        self.clip_got = []      # texts the computer set on the phone's clipboard
        self.opened = []        # addresses the phone was asked to open
        self.fault = {}         # verb -> fault name, see the module docstring
        self.lock = threading.Lock()

    def dial_data(self, ticket):
        raw = socket.create_connection(("127.0.0.1", self.box.port), 3)
        raw.settimeout(10)
        sock = self.box.tls(str(self.cert), str(self.key)).wrap_socket(raw, server_hostname=None)
        sock.sendall(json.dumps({"v": 1, "proto": 1, "version": "0.1.1", "who": self.who, "stream": "data",
                                 "ticket": ticket, "boot": "test-boot"}).encode() + b"\n")
        return sock

    def send(self, m):
        """Queued: the reader thread writes it, so that the TLS connection is never used by two threads at once."""
        self.outbox.put(json.dumps(m).encode() + b"\n")

    def read(self):
        """The one thread that reads and writes the control connection. The read waits 50 ms at most, then looks at the
        queue, so that a message sent from a test is written without a second thread touching the connection."""
        self.outbox = queue.Queue()
        self.sock.settimeout(0.05)
        try:
            while not self.leaving:
                with self.out:                          # close() waits for this, at most 50 ms
                    with contextlib.suppress(queue.Empty):
                        while True:
                            data = self.outbox.get_nowait()
                            self.sock.settimeout(5)             # a line goes out whole, or the connection is done
                            self.sock.sendall(data)
                            self.sock.settimeout(0.05)
                    try:
                        chunk = self.sock.recv(65536)
                    except socket.timeout:
                        continue
                if not chunk:
                    break
                self.buf += chunk
                while b"\n" in self.buf:
                    line, self.buf = self.buf.split(b"\n", 1)
                    m = json.loads(line)
                    self.seen.append(m)
                    reply = self.answer(m) if "id" in m else None
                    if reply:
                        self.send(reply)
        except (OSError, ValueError, ssl.SSLError):
            pass
        finally:
            self.closed.set()

    def clip_changed(self, text, sensitive=False):
        """The phone's clipboard changed: it tells the computer, which then reads it."""
        self.clip = (text.encode() if isinstance(text, str) else text, sensitive)
        self.send({"type": "clip"})

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            reply = super().answer(m)
            reply["can"] = CAN
            return reply
        if do == "newest":
            return {"re": m["id"], "ok": True, "item": "img:1", "kind": "image", "name": "example.jpg",
                    "mime": "image/jpeg", "when": 1700000000}
        if do == "open-link":
            url = m.get("url", "")
            if not (url.startswith("https://") or url.startswith("http://")):
                return {"re": m["id"], "ok": False, "error": "failed"}
            self.opened.append(url)
            return {"re": m["id"], "ok": True, "locked": False}
        if do in ("put", "get", "clip", "photos"):
            threading.Thread(target=self.work, args=(m,), daemon=True).start()
            return None
        return super().answer(m)

    def work(self, m):
        """The verbs that move bytes: each on its own thread, so that the control stream keeps answering."""
        try:
            reply = getattr(self, "verb_" + m["do"])(m)
        except (OSError, EOFError, ValueError):
            reply = {"ok": False, "error": "cut"}
        try:
            self.send({"re": m["id"], **reply})
        except OSError:
            pass

    def verb_put(self, m):
        sock = self.dial_data(m["ticket"])
        fault = self.fault.get("put")
        try:
            if fault == "cut":
                read_exact(sock, m["size"] // 2)
                return {"ok": False, "error": "cut"}
            first = read_exact(sock, m["size"] // 2) if fault == "stall" else b""
            if fault == "stall":
                time.sleep(STALL_FOR)
            body = first + read_exact(sock, m["size"] - len(first))
            digest = read_exact(sock, 32)
        finally:
            sock.close()
        if fault == "digest" or digest != hashlib.sha256(body).digest():
            return {"ok": False, "error": "checksum"}
        self.received[m["name"]] = body
        return {"ok": True, "name": m["name"], "listed": True}

    def verb_get(self, m):
        if m["item"] not in self.stock:
            return {"ok": False, "error": "not_found"}
        name, mime, body = self.stock[m["item"]]
        sock = self.dial_data(m["ticket"])
        try:
            sock.sendall(json.dumps({"name": name, "size": len(body), "mime": mime}).encode() + b"\n")
            if self.fault.get("get") == "cut":
                sock.sendall(body[: len(body) // 2])
                return {"ok": False, "error": "cut"}
            if self.fault.get("get") == "stall":
                sock.sendall(body[: len(body) // 2])
                time.sleep(STALL_FOR)
                body = body[len(body) // 2:]
            sock.sendall(body)
            digest = hashlib.sha256(body).digest()
            if self.fault.get("get") == "digest":
                digest = bytes(32)
            sock.sendall(digest)
        finally:
            sock.close()
        return {"ok": True}

    def verb_photos(self, m):
        """Every item of the stock, one line and a small thumbnail each, then the end line."""
        sock = self.dial_data(m["ticket"])
        count = 0
        try:
            for item, (name, mime, body) in list(self.stock.items())[: m.get("max", 40)]:
                thumb = b"t" * 8
                line = {"id": item, "kind": "pdf" if mime == "application/pdf" else "image", "name": name,
                        "when": 1700000000, "size": len(body), "thumb": len(thumb)}
                sock.sendall(json.dumps(line).encode() + b"\n" + thumb)
                count += 1
            sock.sendall(b'{"end":true}\n')
        finally:
            sock.close()
        return {"ok": True, "count": count}

    def verb_clip(self, m):
        op = m.get("op")
        if op == "watch":
            return {"ok": True}
        if op == "read":
            if self.clip is None:
                return {"ok": False, "error": "empty"}
            text, sensitive = self.clip
            if sensitive:
                return {"ok": False, "error": "sensitive"}
            sock = self.dial_data(m["ticket"])
            try:
                sock.sendall(json.dumps({"size": len(text)}).encode() + b"\n" + text)
            finally:
                sock.close()
            return {"ok": True}
        if op == "set":
            sock = self.dial_data(m["ticket"])
            try:
                body = read_exact(sock, m["size"])
            finally:
                sock.close()
            with self.lock:
                self.clip_got.append(body)
            self.clip = (body, False)
            return {"ok": True}
        return {"ok": False, "error": "bad_argument"}


def box(settings=None, env=None, stand_ins=None, locked="no", options=()):
    """A service on its own folders, with the files stand-ins first on PATH and the pop-up bus in place. `locked` is set
    as the computer's own state; `options` are switches turned on. The log forms are the service's own (common.FORMS)."""
    path = f"{FILES_FAKE}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    extra = {"PATH": path, **(env or {})}
    names = {"bus": str(L.HERE / "_files_bus.py"), **(stand_ins or {})}
    b = L.Box(settings=settings, env=extra, stand_ins=names).start()
    b.cli("locked", locked)
    for name in options:
        b.cli("option", name, "on")
    return b


def connect(b, **kw):
    """Dials the phone and waits until the service says so."""
    p = Phone(b, **kw).dial()
    if not b.wait_state(lambda s: s["phone"]["bridge"], 8):
        raise AssertionError("the phone did not connect")
    return p
