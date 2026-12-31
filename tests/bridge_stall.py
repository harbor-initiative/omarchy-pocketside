# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A link whose computer stops reading, on a computer: the program's writes stand still, so it closes that link after
10 s, logs it once, and makes a new link; nothing is left waiting for a write that never ends."""
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def main():
    h = hub.Hub().start()
    try:
        L.check("the program has its first link", h.first is not None, h.first)
        h.paused = True                                # the computer's reader stops; the program's replies pile up
        control = h.control

        def flood():
            try:
                for i in range(80_000):
                    control.sendall(b'{"id":"%032x","do":"ping"}\n' % i)
            except OSError:
                pass

        threading.Thread(target=flood, daemon=True).start()
        L.check("the program says its write stalled and closes that link",
                h.wait(lambda: "write stalled" in h.log(), 30) is not None, h.log()[-200:])
        h.paused = False
        L.check("the program makes a new link after the stall", h.wait(lambda: h.links >= 2, 25) is not None, h.links)
        r = h.ask("ping")
        L.check("the new link answers ping", r and r.get("ok") is True, r)
        L.check("the stall is logged once", h.log().count("write stalled") == 1, h.log().count("write stalled"))
    finally:
        h.paused = False
        h.close()


main()
L.finish()
