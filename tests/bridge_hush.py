# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A sound stream that was being dialed while the sound was hushed is discarded when the dial returns: it is closed
and never kept as the sound's link."""
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def main():
    h = hub.Hub().start(options=["hushjoin"])
    try:
        r = h.ask("hello", options=["hushjoin"])
        L.check("hushjoin loads", r and r.get("failed") == [], r)
        ticket = secrets.token_hex(16)
        r = h.ask("start", ticket=ticket)
        L.check("the sound stream starts to dial", r and r.get("ok") is True, r)
        sock = h.wait(lambda: h.tickets.pop(ticket, None), 8)
        L.check("the data stream is connected, and join waits at the seam", sock is not None, sock)
        r = h.ask("hush")
        L.check("the sound is hushed while the stream is at the seam", r and r.get("ok") is True, r)
        h.phone_file("dial-go", "")
        time.sleep(0.5)
        r = h.ask("state")
        L.check("the late sound stream is not kept as the sound's link",
                r and r.get("ok") is True and r.get("link") is False, r)
        closed = False
        try:
            sock.settimeout(3)
            closed = sock.recv(1) == b""
        except OSError:
            closed = True
        L.check("the late sound stream is closed", closed)
    finally:
        h.close()


main()
L.finish()
