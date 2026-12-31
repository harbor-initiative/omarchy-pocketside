# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option whose window question never returns (hangup) does not keep the watch from closing a link with a stalled write,
and stop ends the program within 10 s."""
import secrets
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
h = hub.Hub().start(options=["hangup"])
try:
    h.phone_file("lock.json", {"locked": True, "secure": True})
    r = h.ask("hello", options=["hangup"])
    L.check("hangup loads", r and r.get("failed") == [], r)
    t = time.monotonic()
    r = h.ask("ping")
    L.check("ping is answered within 1 s while the question is stuck", r and r.get("ok") is True
            and time.monotonic() - t < 1, time.monotonic() - t)
    h.paused = True                                # the computer stops reading: the program's writes stand
    control = h.control
    sent = [0]

    def flood():
        try:
            for i in range(400_000):
                control.sendall(b'{"id":"%032x","do":"ping"}\n' % i)
                sent[0] = i
        except OSError:
            pass

    threading.Thread(target=flood, daemon=True).start()
    last, still = -1, 0                            # the write stands once the lines sent stop growing for 2 s
    for _ in range(120):
        time.sleep(0.5)
        still = still + 1 if sent[0] == last else 0
        last = sent[0]
        if still >= 4:
            break
    L.check("the program stops reading, so its writes stand before the lock changes", still >= 4, sent[0])
    h.phone_file("lock.json", {"locked": False, "secure": True})
    L.check("with the question stuck and a write standing, the link closes within 25 s",
            h.wait(lambda: "write stalled" in h.log(), 25) is not None, h.log()[-200:])
    h.paused = False
    L.check("the program makes a new link after that", h.wait(lambda: h.links >= 2, 25) is not None, h.links)
    t = time.monotonic()
    r = h.ask("ping")
    L.check("the new link answers ping within 1 s", r and r.get("ok") is True and time.monotonic() - t < 1,
            time.monotonic() - t)
    r = h.ask("stop")
    L.check("stop is answered ok", r and r.get("ok") is True, r)
    try:
        code = h.proc.wait(10)
    except Exception:
        code = None
    L.check("stop ends the program within 10 s, with the stuck question", code == 0, code)
finally:
    h.paused = False
    h.close()
L.finish()
