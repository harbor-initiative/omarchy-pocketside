# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Random orders of the window's operations, for the test files that run them: open, close, lost (the phone's
connection drops), back (it comes back), sleep (the phone wakes). After each operation the window must settle in the
state that the operation leaves, and after each order nothing of the window may be left running."""
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

OPS = ("open", "close", "lost", "back", "sleep")
TIMES = {}          # seconds spent on each operation, summed over the orders


def leftovers():
    """Processes of a window still running: scrcpy's arguments, or the stand-in for adb."""
    out = subprocess.run(["pgrep", "-f", "--keyboard=uhid|adb-standin"], capture_output=True, text=True).stdout
    return [p for p in out.split() if p.isdigit()]


def run(seed, orders, ops_per_order=6):
    rng = random.Random(seed)
    box = L.Box(env={"FAKE_SCREEN": "1"}, stand_ins={"screen": str(L.FAKE / "screen_probe.py")})
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    phone = W.start_phone(box, corner=108)
    failures = []
    connected = True                 # the phone's connection, as the orders leave it: only a lost one is made back
    try:
        for n in range(orders):
            want = False
            if not connected:
                phone = W.reconnect(box, phone, corner=108)
                connected = True
            for k in range(ops_per_order):
                op = rng.choice(OPS)
                t0 = time.monotonic()
                if op == "open" and connected and not want:
                    box.command(["screen", "open"])
                    want = True
                    settled = L.until(12, lambda: W.screen(box).get("state") == "open", 0.05)
                    if not settled:
                        failures.append((n, k, op, W.screen(box)))
                elif op == "close" and want:
                    box.command(["screen", "close"])
                    want = False
                    if not L.until(5, lambda: W.screen(box).get("state") == "closed", 0.05):
                        failures.append((n, k, op, W.screen(box)))
                elif op == "lost" and connected:
                    was_open = want
                    phone.close()
                    connected, want = False, False
                    settled = L.until(5, lambda: W.screen(box).get("state") == "closed" and (
                        W.screen(box).get("error") is not None or not was_open), 0.05)
                    if not settled:
                        failures.append((n, k, op, W.screen(box)))
                elif op == "back" and not connected:
                    phone = W.reconnect(box, phone, corner=108)
                    connected = True
                    time.sleep(0.3)
                    if W.screen(box).get("state") != "closed":
                        failures.append((n, k, op, W.screen(box)))
                elif op == "sleep" and connected:
                    before = W.scrcpy_runs(box)
                    box.command(["probe", "woke"])
                    if want:
                        again = L.until(12, lambda: W.scrcpy_runs(box) == before + 1
                                        and W.screen(box).get("state") == "open", 0.05)
                        if not again:
                            failures.append((n, k, op, W.screen(box)))
                    else:
                        time.sleep(0.2)
                        if W.screen(box).get("state") != "closed" or W.scrcpy_runs(box) != before:
                            failures.append((n, k, op, W.screen(box)))
                TIMES[op] = TIMES.get(op, 0) + time.monotonic() - t0
                state = W.screen(box).get("state")
                if (state == "open") != want and state not in ("opening", "locked"):
                    failures.append((n, k, "state", state, want))
            if want and connected:
                box.command(["screen", "close"])
                want = False
            if not L.until(5, lambda: W.screen(box).get("state") == "closed", 0.05):
                failures.append((n, "end", "closed", W.screen(box)))
            gone = L.until(5, lambda: not leftovers(), 0.1)
            if not gone:
                failures.append((n, "end", "leftover", leftovers()))
    finally:
        phone.close()
        box.close()
    L.check(f"{orders} random orders of open, close, lost, back and sleep: each settles, nothing is left running",
            not failures, str(failures[:3]))
