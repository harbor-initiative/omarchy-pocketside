# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The keep-awake address is looked up once, when the window's picture comes. A renewed bridge (from another address)
ends the open window, and nothing is sent to either address afterwards."""
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}
real_create = socket.create_connection
renewing = {"on": False}


def create(address, timeout=None, source_address=None, **kw):
    if renewing["on"] and address[0] == "127.0.0.1":
        source_address = ("127.0.0.2", 0)
    return real_create(address, timeout, source_address=source_address, **kw)


socket.create_connection = create
got = {"127.0.0.1": 0, "127.0.0.2": 0}
a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
a.bind(("127.0.0.1", 0))
port = a.getsockname()[1]
b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
b.bind(("127.0.0.2", port))


def listen(sock, key):
    while True:
        sock.recvfrom(64)
        got[key] += 1


threading.Thread(target=listen, args=(a, "127.0.0.1"), daemon=True).start()
threading.Thread(target=listen, args=(b, "127.0.0.2"), daemon=True).start()


def count(seconds):
    before = dict(got)
    time.sleep(seconds)
    return {k: got[k] - before[k] for k in got}


box = W.new_box(FAKE_AWAKE_PORT=str(port))
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    L.check("the window opens", bool(W.wait_screen(box, "open", 15)), "")
    before = count(1)
    L.check("before the renewal: the bytes go to the address the phone had", before["127.0.0.1"] > 0
            and before["127.0.0.2"] == 0, before)
    renewing["on"] = True
    phone = W.reconnect(box, phone, **PHONE)
    L.until(5, lambda: W.screen(box)["state"] == "closed")
    state = W.screen(box)
    L.check("the renewal ends the open window, with the lost sentence",
            state["error"] and state["error"]["code"] == "screen_lost", state["error"])
    after = count(1)
    L.check("after it nothing is sent to either address", after == {"127.0.0.1": 0, "127.0.0.2": 0}, after)
finally:
    phone.close()
    box.close()
    a.close()
    b.close()
L.finish()
