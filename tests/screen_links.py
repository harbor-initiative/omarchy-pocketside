# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Two things the window must not do. A connection to the window's port from another process of this computer is
refused at once (the window's own scrcpy is the only one let in). A window that breaks before any picture came is
not opened again by that break."""
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}

box = W.new_box(mode="hold_sound")               # the picture connects; the sound and the control do not yet
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    W.wait_screen(box, "open", 15)
    port = int((box.fake_dir / "window.port").read_text())
    foreign = socket.create_connection(("127.0.0.1", port), 3)
    foreign.settimeout(2)
    try:
        ended = foreign.recv(1) == b""
    except socket.timeout:
        ended = False
    finally:
        foreign.close()
    L.check("a connection to the window's port from another process: refused at once", ended, ended)
    L.check("the refusal is logged", "refused a connection: screen_port" in box.log(), box.log()[-120:])
finally:
    phone.close()
    box.close()

box = W.new_box(mode="silent")                   # the picture never comes
phone = W.start_phone(box, **PHONE)
try:
    box.command(["screen", "open"])
    W.wait_screen(box, "opening")
    L.until(10, lambda: W.scrcpy_runs(box) == 1)
    time.sleep(1)
    box.command(["probe", "woke"])
    time.sleep(4)
    L.check("a break before any picture: the window is not opened again",
            W.scrcpy_runs(box) == 1 and W.screen(box)["state"] == "closed", (W.scrcpy_runs(box), W.screen(box)))
finally:
    phone.close()
    box.close()
L.finish()
