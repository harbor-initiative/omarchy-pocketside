# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Hooks that never return do not stop the link: a linked hook that hangs on the options' thread still lets the
computer's ping be answered within 1 s on the new link."""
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

import socket  # noqa: E402

h = hub.Hub().start(options=["hunklink"])
try:
    r = h.ask("hello", options=["hunklink"])
    L.check("hunklink loads", r and r.get("failed") == [], r)
    h.control.shutdown(socket.SHUT_RDWR)             # a real end of the link: the program makes a new one
    L.check("the program makes a new link", h.wait(lambda: h.links >= 2, 10) is not None, h.links)
    t0 = time.monotonic()
    r = h.ask("ping", limit=3)
    took = time.monotonic() - t0
    L.check("ping is answered ok on the new link, within 1 s, while the linked hook hangs",
            r and r.get("ok") is True and took < 1.0, (r, round(took, 2)))
    L.check("the hanging hook is logged as the option's call", "hunklink linked" in h.options_log(), h.options_log())
finally:
    h.close()
L.finish()
