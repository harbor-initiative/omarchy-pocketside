# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the link keeps and shows: with no Tailscale address it looks once a minute and says a change once; a phone's
battery and charging are not shown after it has gone."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def at_rest_without_tailscale():
    box = L.Box(env={"FAKE_TS_OFF": "1"}).start()
    try:
        time.sleep(25)
        looks = len([c for c in box.calls("tailscale") if c[:1] == ["status"]])
        L.check("Tailscale off at rest: it is looked at about once a minute, not every ten seconds",
                looks <= 2, looks)
        L.check("Tailscale off at rest: the state of the link is logged once", box.log().count("listen") <= 1
                and box.log().count("not listening") + box.log().count("not tailnet") <= 1, box.log()[-300:])
    finally:
        box.close()


class Charged(L.Peer):
    def answer(self, m):
        r = super().answer(m)
        if isinstance(r, dict) and m.get("do") == "ping":
            r["battery"], r["charging"] = 80, True
        return r


def battery_cleared_on_drop():
    box = L.Box().start()
    phone = None
    try:
        (box.pocketside_run / "locked").write_text("no")
        phone = Charged(box).dial()
        ok = L.until(8, lambda: ((box.state() or {}).get("phone") or {}).get("battery") == 80)
        L.check("the phone reports a battery: it is shown", bool(ok), (box.state() or {}).get("phone"))
        phone.close()
        phone = None
        ok = L.until(8, lambda: ((box.state() or {}).get("phone") or {}).get("battery") is None)
        ph = (box.state() or {}).get("phone") or {}
        L.check("the phone is gone: its battery and charging are not shown", bool(ok)
                and ph.get("charging") in (None, False), ph)
    finally:
        if phone:
            phone.close()
        box.close()


at_rest_without_tailscale()
battery_cleared_on_drop()
L.finish()
