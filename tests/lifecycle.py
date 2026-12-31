# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The service's own lifecycle: the clock's sleep check, the link's woke and network bodies, a phone's lock message,
a request that is answered None when its phone drops, and a task that raises is logged as internal."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PROBE = {"screen": str(L.FAKE / "screen_probe.py")}


def clock_sees_sleep():
    box = L.Box(stand_ins=PROBE, patch={"link.SLEEP_GAP": -1}).start()
    try:
        ok = L.until(30, lambda: "woke from sleep" in box.log())
        L.check("the clock's tick sees a jump: the service logs that it woke", bool(ok), box.log()[-200:])
    finally:
        box.close()


def link_bodies_and_task_failure():
    box = L.Box(stand_ins=PROBE).start()
    phone = None
    try:
        (box.pocketside_run / "locked").write_text("no")
        box.command(["probe", "linkwoke"])
        L.check("the link's woke body: it is logged and the parts hear of it", "woke from sleep" in box.log(),
                box.log()[-200:])
        box.command(["probe", "linknet"])
        L.check("the link's network body: with no helper, a try is due soon",
                bool(L.until(8, lambda: "trying to start the phone's helper" in box.log())), box.log()[-200:])
        box.command(["probe", "boom"])
        L.check("a task that raises is logged as internal, with its class",
                bool(L.until(5, lambda: "internal error RuntimeError at line" in box.log())), box.log()[-200:])
        phone = L.Peer(box, silent=True).dial()
        L.check("the silent helper is connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
        box.command(["probe", "ask"])
        time.sleep(1)
        t0 = time.monotonic()
        phone.close()
        phone = None
        got = L.until(10, lambda: (box.fake_dir / "ask.json").exists())
        answer = json.loads((box.fake_dir / "ask.json").read_text()) if got else {}
        L.check("a request pending when the phone drops is answered None at once",
                got and answer.get("answer") is None and answer.get("at", 0) > 0 and
                time.monotonic() - t0 < 5, answer)
    finally:
        if phone:
            phone.close()
        box.close()


def phone_lock_message():
    box = L.Box().start()
    phone = None
    try:
        (box.pocketside_run / "locked").write_text("no")
        phone = W.start_phone(box)
        phone.send({"type": "lock", "locked": True, "secure": True})
        ok = L.until(5, lambda: (box.state() or {}).get("phone", {}).get("locked") is True)
        L.check("the phone says it is locked: the state says so", bool(ok), (box.state() or {}).get("phone"))
        phone.send({"type": "lock", "locked": False, "secure": False})
        ok = L.until(5, lambda: (box.state() or {}).get("phone", {}).get("locked") is False)
        L.check("the phone says it is unlocked: the state says so", bool(ok), (box.state() or {}).get("phone"))
    finally:
        if phone:
            phone.close()
        box.close()


clock_sees_sleep()
link_bodies_and_task_failure()
phone_lock_message()
L.finish()
