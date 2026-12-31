# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""This computer locked: a window is not opened (the sentence says why, and no scrcpy starts); a window that is
open stays, and its keep-awake bytes stop until the computer is unlocked. A lock state that is unknown does not
refuse. The phone is made up and answers from this computer."""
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
listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
listener.bind(("127.0.0.1", 0))
got = []
lock = threading.Lock()


def listen():
    while True:
        data, _ = listener.recvfrom(64)
        with lock:
            got.append(data)


threading.Thread(target=listen, daemon=True).start()


def count():
    with lock:
        return len(got)


def quiet_for(seconds):
    before = count()
    time.sleep(seconds)
    return count() - before


box = W.new_box(FAKE_AWAKE_PORT=str(listener.getsockname()[1]))
phone = None
try:
    phone = W.start_phone(box, **PHONE)
    box.command(["locked", "yes"])
    L.check("this computer locked: the state says so", L.until(5, lambda: (box.state() or {}).get("locked") is True,
                                                               0.05), str((box.state() or {}).get("locked")))
    ok, text = box.command(["screen", "open"])
    L.check("locked: opening the window is refused with the reason", not ok and text == "Unlock this computer first.",
            (ok, text))
    ok, text = box.command(["screen", "toggle"])
    L.check("locked: the toggle that would open is refused too", not ok and text == "Unlock this computer first.",
            (ok, text))
    time.sleep(1)
    L.check("locked and refused: no scrcpy started, the state is closed",
            W.scrcpy_runs(box) == 0 and W.screen(box)["state"] == "closed", (W.scrcpy_runs(box), W.screen(box)))

    box.command(["locked", "no"])
    box.command(["screen", "open"])
    opened = W.wait_screen(box, "open", 15)
    L.check("unlocked: the window opens", bool(opened) and W.scrcpy_runs(box) == 1, (opened, W.scrcpy_runs(box)))
    time.sleep(0.5)

    box.command(["locked", "yes"])
    time.sleep(1)
    L.check("locked while open: the window stays open and nothing is started again",
            W.screen(box)["state"] == "open" and W.scrcpy_runs(box) == 1, W.screen(box)["state"])
    during = quiet_for(1.5)
    L.check("locked while open: no keep-awake byte goes out", during == 0, during)

    box.command(["locked", "no"])
    after = quiet_for(1)
    L.check("unlocked: the keep-awake bytes go on, about 20 a second", 14 <= after <= 24, after)
    box.command(["screen", "close"])
    W.wait_screen(box, "closed")
    box.command(["locked", "yes"])
    (box.pocketside_run / "locked").unlink()
    time.sleep(0.2)
    ok, text = box.command(["screen", "open"])
    opened = W.wait_screen(box, "open", 15)
    L.check("a lock state that is unknown does not refuse: the window opens", ok and bool(opened), (ok, text))
finally:
    if phone:
        phone.close()
    box.close()
    listener.close()
L.finish()
