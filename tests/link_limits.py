# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The limits of the link: an oversized line ends the helper's connection; connections that have not proven
themselves are capped per address; a data stream takes its ticket once, from the side that asked for it."""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

STAND_IN = L.FAKE / "stand_in.py"
box = L.Box(stand_ins={"screen": str(STAND_IN)}).start()
try:
    p = L.Peer(box).dial()
    L.check("the helper is connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
    p.sock.sendall(b"x" * 70000 + b"\n")
    L.until(5, lambda: "phone disconnected: line_too_long" in box.log())
    L.check("an oversized line: the helper's connection ends, with its own reason",
            "phone disconnected: line_too_long" in box.log())
    L.check("an oversized line: the state has no helper", bool(box.wait_state(lambda s: not s["phone"]["bridge"], 5)))
    p.close()

    held = []
    for _ in range(8):
        held.append(socket.create_connection(("127.0.0.1", box.port), 3))
    time.sleep(0.3)
    extra = socket.create_connection(("127.0.0.1", box.port), 3)
    extra.settimeout(3)
    t0 = time.monotonic()
    try:
        got = extra.recv(10)
    except OSError:
        got = None
    waited = time.monotonic() - t0
    L.check("the ninth unproven connection from one address is closed at once", got == b"" and waited < 1,
            (got, round(waited, 2)))
    for s in held:
        s.close()

    ok, token = box.command(["ticket"])
    L.check("the stand-in screen part gives a ticket", ok and bool(token), token)
    data = L.Peer(box, stream="data", first=(
        '{"v":1,"who":"bridge","stream":"data","ticket":"' + token + '"}\n').encode()).dial(reading=False)
    data.sock.sendall(b"hello on the data stream\n")
    data.sock.settimeout(3)
    L.check("a data stream with its ticket reaches the part that asked", data.sock.recv(100) ==
            b"hello on the data stream\n")
    data.close()

    again = L.Peer(box, stream="data", first=(
        '{"v":1,"who":"bridge","stream":"data","ticket":"' + token + '"}\n').encode()).dial(reading=False)
    L.until(4, lambda: "refused a connection: unknown_ticket" in box.log())
    L.check("a used ticket is refused", "refused a connection: unknown_ticket" in box.log())
    again.close()

    ok, token = box.command(["ticket"])
    wrong = L.Peer(box, who="app", stream="data", first=(
        '{"v":1,"who":"app","stream":"data","ticket":"' + token + '"}\n').encode(), cert=box.config / "link/app.crt",
        key=box.config / "link/app.key").dial()
    L.until(4, lambda: "refused a connection: other_ticket" in box.log())
    L.check("a ticket of the other side is refused", "refused a connection: other_ticket" in box.log())
    wrong.close()
finally:
    box.close()
L.finish()
