# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""When the service tries to start the phone's helper over adb, and what counts as a miss: never without a route,
never while the helper is connected, and once a helper drops it is tried again within half a minute; a silent
helper with no route is not dropped for it."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

TRY = "trying to start the phone's helper"
SKIP = "not trying to start the helper now: locked_or_unknown"


def no_route_no_try():
    box = L.Box(patch={"common.network_kind": {"returns": None}}).start()
    try:
        (box.pocketside_run / "locked").write_text("no")
        box.cli("reconnect")
        L.until(5, lambda: SKIP in box.log())
        L.check("no route: the helper is not tried over adb", TRY not in box.log() and SKIP in box.log(),
                box.log()[-200:])
    finally:
        box.close()


def connected_no_try():
    box = L.Box(network="wifi").start()
    phone = None
    try:
        (box.pocketside_run / "locked").write_text("no")
        phone = W.start_phone(box)
        time.sleep(0.5)
        box.cli("reconnect")
        time.sleep(5)
        setup = (box.fake_dir / "setup.log").read_text() if (box.fake_dir / "setup.log").exists() else ""
        L.check("the helper is connected: it is not tried over adb", TRY not in box.log() and "bridge" not in setup,
                (box.log()[-200:], setup))
    finally:
        if phone:
            phone.close()
        box.close()


def dropped_tried_again():
    box = L.Box(network="wifi").start()
    phone = None
    try:
        (box.pocketside_run / "locked").write_text("no")
        phone = W.start_phone(box)
        time.sleep(0.5)
        phone.close()
        ok = L.until(40, lambda: TRY in box.log())
        L.check("a dropped helper is tried again within half a minute", bool(ok), box.log()[-200:])
    finally:
        box.close()


def silent_no_route_not_dropped():
    box = L.Box(patch={"common.network_kind": {"returns": None}}).start()
    phone = None
    try:
        phone = L.Peer(box, silent=True).dial()
        L.check("the silent helper is connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
        time.sleep(8)
        L.check("no route: pings that fail are not counted as misses", "missed" not in box.log(),
                box.log()[-200:])
    finally:
        if phone:
            phone.close()
        box.close()


no_route_no_try()
connected_no_try()
silent_no_route_not_dropped()
dropped_tried_again()
L.finish()
