# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app's side of the share tests: an offer on its control stream, then, when the computer asks with
share-go for item n, that item on a data stream dialled with the ticket. Each item is a head line, pieces of up to
64 KB, a zero length, and the SHA-256 of the item. Made-up content only."""
import hashlib
import json
import socket
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402


class App(P.Phone):
    def __init__(self, box, **kw):
        kw.setdefault("who", "app")
        super().__init__(box, **kw)
        self.items = []          # (head, bytes) for the next share-go, in order
        self.refused = []        # the "why" of each share-no
        self.answers = []        # the computer's answer to each item, as it sent it
        self.gone = []           # share-go asks the app answered "gone" to (never, unless a test sets it)

    def dial(self, reading=True):
        """Dials, then says what it can do: the alerts part gives the share verbs to an app that says `share`."""
        super().dial(reading)
        self.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
        return self

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "share-go":
            if m.get("share") is None:
                return {"re": m["id"], "ok": False, "error": "gone"}
            threading.Thread(target=self.give, args=(m,), daemon=True).start()
            return {"re": m["id"], "ok": True}
        if do == "share-no":
            self.refused.append(m.get("why"))
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def offer(self, sid, kind, count):
        self.send({"type": "share", "id": sid, "kind": kind, "count": count})

    def give(self, m):
        try:
            head, body = self.items[m["n"] - 1]
        except (KeyError, IndexError, TypeError):
            return
        sock = self.dial_data(m["ticket"])
        reader = sock.makefile("rb")
        try:
            sock.sendall(json.dumps(head).encode() + b"\n")
            for at in range(0, len(body), 65536):
                piece = body[at:at + 65536]
                sock.sendall(len(piece).to_bytes(4, "big") + piece)
            sock.sendall(bytes(4) + hashlib.sha256(body).digest())
            line = reader.readline()
            self.answers.append(json.loads(line) if line else None)
        except OSError:
            self.answers.append({"ok": False, "error": "cut"})
        finally:
            sock.close()
