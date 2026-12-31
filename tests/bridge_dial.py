# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The program's links to the computer, on a computer: a connection that is refused before its handshake leaves no
socket of the program's open, and a data stream that cannot be dialed leaves no timer thread behind."""
import os
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def fds(pid):
    return len(os.listdir(f"/proc/{pid}/fd"))


def timers(pid):
    n = 0
    for task in os.listdir(f"/proc/{pid}/task"):
        try:
            name = Path(f"/proc/{pid}/task/{task}/comm").read_text().strip()
        except OSError:
            continue
        n += name.startswith("Timer-")
    return n


def closed_port():
    """A port that nothing listens on: a connection to it is refused by the system."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    h = hub.Hub().start()
    try:
        pid = h.proc.pid
        L.check("the program has its first link", h.first is not None, h.first)

        base_timers = timers(pid)
        h.refuse = True
        refused = h.refused
        for i in range(3):
            rid, sock = h.stream("put", name=f"refused-{i}.jpg", size=4, to="downloads")
            h.answer(rid)
        L.check("three stream dials were refused by the computer", h.refused - refused >= 3, h.refused - refused)
        L.check("a data stream that cannot be dialed leaves no timer thread: the count is the same as before the puts",
                timers(pid) == base_timers, (base_timers, timers(pid)))
        h.refuse = False

        h.kill_bridge()
        (h.bridge / "config").write_text(f"host=127.0.0.1\nport={closed_port()}\nlost=60\nbuild=test\n")
        h.launch()                                    # every dial is now refused by the system, before any handshake
        pid = h.proc.pid
        time.sleep(4)                                 # the first attempts (at once, then after 1 s and 2 s) are made
        base = fds(pid)
        time.sleep(22)                                # more attempts: after 5 s, then 15 s
        after = fds(pid)
        L.check("refused dials leave no socket of the program's open: descriptors are the same after more dials",
                after - base <= 1 and h.proc.poll() is None, (base, after))

        h.kill_bridge()
        (h.bridge / "config").write_text(f"host=127.0.0.1\nport={h.port}\nlost=60\nbuild=test\n")
        h.launch()
        L.check("the link comes back once the port is right again", h.wait(lambda: h.first, 25) is not None, h.first)
        r = h.ask("ping")
        L.check("the link answers ping", r and r.get("ok") is True, r)
    finally:
        h.close()


main()
L.finish()
