# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""While the window shows its picture, one byte goes to the phone's address every 0.05 s, so
that the phone's Wi-Fi does not nap. None while the window is closed, opening or locked, and none after the link is
lost. The phone is made up and answers from this computer; the byte goes to a port the test listens on. The CPU
cost of the service over 20 s is printed in the note of its check."""
import os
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
PORT = listener.getsockname()[1]
got = []                                  # (time, bytes) of each datagram that arrived
lock = threading.Lock()


def listen():
    while True:
        data, _ = listener.recvfrom(64)
        with lock:
            got.append((time.monotonic(), data))


threading.Thread(target=listen, daemon=True).start()


def count():
    with lock:
        return len(got)


def quiet_for(seconds):
    """How many datagrams came in during `seconds`."""
    before = count()
    time.sleep(seconds)
    return count() - before


def cpu_seconds(pid):
    """User and system time of the process, in seconds, from /proc."""
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


box = W.new_box(FAKE_AWAKE_PORT=str(PORT))
phone = None
try:
    phone = W.start_phone(box, **PHONE)
    L.check("closed: no datagram", quiet_for(1) == 0, W.screen(box)["state"])

    (box.fake_dir / "window.mode").write_text("silent")
    box.command(["screen", "open"])
    opening = W.wait_screen(box, "opening")
    L.check("opening, no picture yet: no datagram", bool(opening) and quiet_for(1) == 0, W.screen(box)["state"])
    box.command(["screen", "close"])
    W.wait_screen(box, "closed")
    (box.fake_dir / "window.mode").unlink()

    box.command(["screen", "open"])
    W.wait_screen(box, "open")
    L.check("open: a datagram every 0.05 s (about 20 in a second)", 14 <= quiet_for(1) <= 24, count())
    with lock:
        sizes = {len(d) for _, d in got}
        body = {d for _, d in got}
    L.check("each datagram is one zero byte", sizes == {1} and body == {b"\0"}, (sizes, body))

    cpu_open = cpu_seconds(box.proc.pid)
    time.sleep(20)
    spent_open = cpu_seconds(box.proc.pid) - cpu_open
    box.command(["screen", "close"])
    W.wait_screen(box, "closed")
    time.sleep(0.5)
    cpu_closed = cpu_seconds(box.proc.pid)
    time.sleep(20)
    spent_closed = cpu_seconds(box.proc.pid) - cpu_closed
    L.check("CPU of the service over 20 s, picture open and closed (measured)", True,
            f"open {spent_open:.2f} s = {spent_open / 20 * 100:.1f} % of a core; "
            f"closed {spent_closed:.2f} s = {spent_closed / 20 * 100:.1f} %")

    L.check("closed by the person: no datagram", quiet_for(1) == 0, W.screen(box)["state"])

    box.command(["screen", "open"])
    W.wait_screen(box, "open")
    time.sleep(0.5)
    box.command(["probe", "refuse"])
    locked = W.wait_screen(box, "locked")
    L.check("the lock gate refuses: the window shows a lock and no datagram comes",
            bool(locked) and quiet_for(1) == 0, W.screen(box)["state"])
    box.command(["probe", "allow"])
    W.wait_screen(box, "open")
    time.sleep(0.5)

    phone.close()
    phone = None
    L.until(10, lambda: W.screen(box).get("state") == "closed", 0.05)
    time.sleep(0.2)
    L.check("the link is lost: no datagram after the window has closed", quiet_for(1) == 0, W.screen(box)["state"])
finally:
    if phone:
        phone.close()
    box.close()
    listener.close()
L.finish()
