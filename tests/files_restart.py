# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A held file of before a restart is offered again once: after the start when the computer is unlocked, and after the
unlock when it was not. The card keeps the phone's name, as a card that waited does."""
import json
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

NAME = "Example phone"


def rows(b):
    p = b.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def cards(b):
    return [r for r in rows(b) if "A file from your phone" in r["body"]]


def waiting(b):
    return (b.state() or {}).get("ask", [])


def restart(b):
    """Stops the service and starts it again, and the phone dials again. A start does not trust the lock state kept
    before: the bar reports it."""
    listening = b.log().count("listening on the Tailscale address")
    b.stop()
    b.start()
    L.until(15, lambda: b.log().count("listening on the Tailscale address") > listening)   # the new service
    P.connect(b)


b = P.box(stand_ins={"bus": str(Path(__file__).resolve().parent / "_alerts_bus.py")})   # the phone's name shows
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    data = b"made-up bytes\n"
    app.items = [({"name": "kept.bin", "mime": "application/octet-stream", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "files", 1)
    L.until(10, lambda: len(cards(b)) == 1)
    restart(b)
    time.sleep(2)
    L.check("after a restart, before the bar reports the lock state: the held file is not offered yet",
            len(cards(b)) == 1 and [w["kept"] if False else w["kind"] for w in waiting(b)] == ["file"], cards(b)[-1:])
    b.cli("locked", "no")                   # the bar reports the unlock
    L.until(10, lambda: len(cards(b)) == 2)
    time.sleep(2)
    L.check("the unlock after a restart offers the held file once, under the phone's name",
            len(cards(b)) == 2 and cards(b)[-1]["app"] == NAME and [w["name"] for w in waiting(b)] == ["kept.bin"],
            (cards(b)[-1:], waiting(b)))

    b.cli("locked", "yes")
    restart(b)
    time.sleep(2)
    L.check("after a restart while locked: the held file is not offered", len(cards(b)) == 2, cards(b)[-1:])
    b.cli("locked", "no")
    L.until(10, lambda: len(cards(b)) == 3)
    time.sleep(1.5)
    L.check("the unlock after that restart offers the held file once more, under the phone's name",
            len(cards(b)) == 3 and cards(b)[-1]["app"] == NAME, cards(b)[-1:])
finally:
    b.close()
L.finish()
