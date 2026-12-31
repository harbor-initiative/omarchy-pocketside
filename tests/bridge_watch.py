# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The watchdog thread never waits for a line that is being sent: a control write that stands while the lock changes
still ends that link within 25 s on a busy computer (the limit is 12 s on a quiet one). The silence limit is at least
10 s, and the watchdog looks every 2 s while an option's window is up."""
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


def stalled_write_and_lock_change():
    h = hub.Hub().start()
    try:
        h.phone_file("lock.json", {"locked": True, "secure": True})
        r = h.ask("hello")
        L.check("hello is answered ok", r and r.get("ok") is True, r)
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
        # the write stands once the program stops reading: the lines sent stop growing for 2 s
        last, still = -1, 0
        for _ in range(120):
            time.sleep(0.5)
            still = still + 1 if sent[0] == last else 0
            last = sent[0]
            if still >= 4:
                break
        L.check("the program stops reading, so its writes stand before the lock changes", still >= 4, sent[0])
        h.phone_file("lock.json", {"locked": False, "secure": True})      # the lock changes while the write stands
        L.check("with a write standing and the lock changed, the link closes within 25 s",
                h.wait(lambda: "write stalled" in h.log(), 25) is not None, h.log()[-200:])
        h.paused = False
        L.check("the program makes a new link after that", h.wait(lambda: h.links >= 2, 25) is not None, h.links)
        r = h.ask("ping")
        L.check("the new link answers ping", r and r.get("ok") is True, r)
    finally:
        h.paused = False
        h.close()


def watchdog_limit_and_look():
    h = hub.Hub().start(options=["upopt"], lost=3)       # asked for 3 s: the program keeps 10 s
    try:
        r = h.ask("hello", options=["upopt"])
        L.check("the option with a window up loads", r and r.get("failed") == [], r)
        time.sleep(7)
        L.check("a silence limit of 3 s is raised to 10 s: no watchdog line at 7 s",
                "watchdog" not in h.log(), h.log()[-200:])
        L.check("the watchdog ends the silence within 9 s more (it looks every 2 s with a window up)",
                h.wait(lambda: "watchdog: nothing from the computer for 10 s" in h.log(), 9) is not None,
                h.log()[-200:])
    finally:
        h.close()


stalled_write_and_lock_change()
watchdog_limit_and_look()
L.finish()
