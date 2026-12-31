# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The service's memory and CPU with the alerts app connected: the resident memory of the service before and after
2,000 alerts from the app, and the CPU it uses over 60 s at rest. The app's keep-alive is at its real interval here
(the stand-in timings of the other tests are not used). Runs one at a time: the caller holds the shared heavy lock."""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
from _lib import Box, Peer  # noqa: E402
from _alerts_key import with_key  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")
TICK = os.sysconf("SC_CLK_TCK")
REST_SECONDS = 60
CPU_LIMIT = 0.02                   # a fifth of a percent over 60 s would be a loop: the limit is 2 %
MEMORY_LIMIT_KB = 25_000           # the growth of 2,000 alerts in the service


def rss_kb(pid):
    with open(f"/proc/{pid}/status") as f:
        return int(next(x for x in f if x.startswith("VmRSS")).split()[1])


def cpu_seconds(pid):
    with open(f"/proc/{pid}/stat") as f:
        fields = f.read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / TICK          # utime + stime, in clock ticks


def alert(n):
    return with_key({"type": "alert", "n": n, "pkg": f"com.example.app{n % 40}", "app": f"App {n % 40}",
            "title": f"Person {n}", "text": f"message {n}", "when": 1_800_000_000 + n, "ver": 1, "chat": "c",
            "reply": False, "clear": True, "open": False})


box = Box(settings={"on": {"codes": True, "replies": True}}, stand_ins={"bus": STAND},
          patch={"link.PING_REST": 240, "link.PING_OPEN": 30}).start()
try:
    box.command(["locked", "no"])
    app = Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["clear", "reply"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    pid = box.proc.pid
    app.send({"type": "synced", "ids": []})
    app.send({"id": "warm", "seq": 1, "type": "probe"})
    L.until(5, lambda: any(m.get("seq") == 1 for m in app.seen))
    before = rss_kb(pid)
    for n in range(1, 2001):
        app.send(alert(n))
    app.send({"type": "probe", "seq": 2})
    done = L.until(60, lambda: any(m.get("seq") == 2 for m in app.seen))
    L.check("2,000 alerts were all taken in", bool(done))
    after = rss_kb(pid)
    print(f"memory: service resident {before} kB before, {after} kB after 2,000 alerts")
    L.check("2,000 alerts grow the service's memory by less than 25 MB", after - before < MEMORY_LIMIT_KB,
            f"{before} -> {after} kB")
    items = len(box.state()["alerts"]) if box.state() else -1
    L.check("the state file holds the newest alerts, not all of them", 0 < items <= 50, items)

    # at rest: no alert comes, and the service does nothing much
    start, t0 = cpu_seconds(pid), time.monotonic()
    time.sleep(REST_SECONDS)
    used = cpu_seconds(pid) - start
    share = used / (time.monotonic() - t0)
    print(f"cpu: {used:.2f} s of CPU over {REST_SECONDS} s at rest ({share * 100:.2f} %)")
    L.check(f"the service uses under {CPU_LIMIT * 100:.0f} % of a CPU at rest", share < CPU_LIMIT, f"{share:.4f}")
    L.check("the app is still connected after the rest", any(m.get("do") == "ping" for m in app.seen)
            or box.command(["status"])[0] is True)
    app.close()
finally:
    box.close()
L.finish()
