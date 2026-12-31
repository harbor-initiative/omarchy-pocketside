#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The documented rights, each given and taken back with a check after: given, refused by the phone,
already there, taken back again. Sensitive notifications exist from SDK 35 only; the listener is taken off and given
again around it."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
p = phone.Phone(S.SERIAL, home)
p.connect()

import phone as _phone_pkg  # noqa: E402
box.stand_phone(installed=_phone_pkg.PKG)          # a grant is made only to an installed app, as on the phone
for right in ("listener", "battery", "notifications"):
    box.stand_phone(refuse=[])
    S.check(f"{right}: not given at first", p.has(right) is False)
    S.check(f"{right}: given, and the phone has it afterwards", p.give(right) is True and p.has(right) is True)
    S.check(f"{right}: given again while there, still there", p.give(right) is True)
    S.check(f"{right}: taken back, and the phone no longer has it", p.take(right) is True and p.has(right) is False)
    S.check(f"{right}: taken back again while gone, still gone", p.take(right) is True)
    box.stand_phone(refuse=[right])
    S.check(f"{right}: a phone that refuses says so (False, not an error)", p.give(right) is False)
    box.stand_phone(refuse=[])

# sensitive notifications: from SDK 35 only
box.stand_phone(sdk=34, appops={})
S.check("sensitive: on SDK 34 there is no such right: give says None", p.give("sensitive") is None)
S.check("sensitive: on SDK 34 there is no such right: take says None", p.take("sensitive") is None)
S.check("sensitive: on SDK 34 nothing was changed", box.phone_state()["appops"] == {})

box.stand_phone(sdk=35, listeners=[phone.LISTENER], appops={})
mark = len(box.calls())
S.check("sensitive: given on SDK 35, and the phone has it", p.give("sensitive") is True and p.has("sensitive") is True)
S.check("sensitive: the listener was given again after the change", phone.LISTENER in box.phone_state()["listeners"])
during = "\n".join(c.get("stdin") or " ".join(c["argv"]) for c in box.calls()[mark:])
off = during.find("disallow_listener")
op = during.find("appops set")
on_after = during.find("notification allow_listener", off + 1) if off >= 0 else -1
S.check("sensitive: the listener came off, then the right was set, then the listener went on again",
        0 <= off < op < on_after, (off, op, on_after))

box.stand_phone(refuse=["listener_back"], listeners=[phone.LISTENER], appops={})
try:
    p.give("sensitive")
    S.check("sensitive: a listener that is not given back is reported, not passed over", False)
except phone.Refused as e:
    S.check("sensitive: a listener that is not given back is reported in a sentence",
            e.code == "listener_back" and "notification listener" in e.text, e.code)
S.check("sensitive: the listener is off after such a refusal, and that is what the sentence says",
        phone.LISTENER not in box.phone_state()["listeners"])
box.stand_phone(refuse=[], listeners=[phone.LISTENER])
S.check("sensitive: taken back on SDK 35, and the phone no longer has it", p.take("sensitive") is True
        and p.has("sensitive") is False)
S.check("sensitive: the listener is still on after taking it back", phone.LISTENER in box.phone_state()["listeners"])

p.close()
# the overlay right is never given or kept by setup; the bridge's moment-only path is not this one
for name in ("overlay", "SYSTEM_ALERT_WINDOW"):
    try:
        p.give(name)
        S.check(f"{name}: refused, it is not one of the rights setup gives", False)
    except ValueError as e:
        S.check(f"{name}: refused, it is not one of the rights setup gives", "not a right" in str(e), str(e))
S.check("overlay: not in the rights setup takes or gives", "overlay" not in phone.RIGHTS)

# battery: the whitelist entry must match exactly, a longer name does not count
p.connect(S.ADDRESS)
box.stand_phone(whitelist=[phone.PKG + ".other"])
S.check("battery: another app whose name starts the same is not ours", p.has("battery") is False)
box.stand_phone(whitelist=[phone.PKG])
S.check("battery: ours in the whitelist is seen", p.has("battery") is True)

# the sensitive right exists from SDK 35 only: on SDK 34 it is not there, and nothing is written
box.stand_phone(sdk=34)
S.check("sensitive: on SDK 34 the right does not exist here (None), nothing set",
        p.give("sensitive") is None and p.take("sensitive") is None)
box.stand_phone(sdk=35)

# local network permission: granted with pm grant and verified; refused stays refused with the taps
box.stand_phone(sdk=37, installed=phone.PKG, granted=[], refuse=[])
p.connect()
S.check("local_network: not given at first", p.has("local_network") is False)
S.check("local_network: given with pm grant and verified", p.give("local_network") is True
        and p.has("local_network") is True and any(
            "pm grant" in (c.get("stdin") or "") and phone.LOCAL in (c.get("stdin") or "")
            for c in box.calls()))
S.check("local_network: taken back and verified", p.take("local_network") is True
        and p.has("local_network") is False)
box.stand_phone(refuse=["local_network"])
S.check("local_network: a phone that refuses says False and is not assumed granted",
        p.give("local_network") is False and p.has("local_network") is False)
S.check("local_network: exact tap instructions are named", "Nearby devices" in phone.TAPS["local_network"])
box.stand_phone(refuse=[])

S.finish()
