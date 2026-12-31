#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The sensitive-notifications right the rights step changes, over stand-ins: codes on gives appops allow with the
listener taken off and given again, codes off sets default with the listener kept, a refusal is False and restores the
listener, and a listener that does not come back is Refused(listener_back)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone(sdk=35)
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
p = phone.Phone(S.SERIAL, home)
p.connect(S.ADDRESS)
box.stand_phone(installed=phone.PKG, listeners=[phone.LISTENER], appops={})

S.check("codes on: the sensitive right is given and appops is allow",
        p.give("sensitive") is True and p.has("sensitive") is True
        and box.phone_state()["appops"].get(phone.SENSITIVE) == "allow", box.phone_state()["appops"])
S.check("codes on: the notification listener is still on after the change",
        phone.LISTENER in box.phone_state()["listeners"], box.phone_state()["listeners"])
S.check("codes off: the sensitive right is taken back and appops is default",
        p.take("sensitive") is True and p.has("sensitive") is False
        and box.phone_state()["appops"].get(phone.SENSITIVE) == "default", box.phone_state()["appops"])
S.check("codes off: the notification listener is still on after the change",
        phone.LISTENER in box.phone_state()["listeners"], box.phone_state()["listeners"])

box.stand_phone(refuse=["sensitive"], appops={}, listeners=[phone.LISTENER])
S.check("a phone that refuses the sensitive right returns False and leaves it unset",
        p.give("sensitive") is False and p.has("sensitive") is False, box.phone_state()["appops"])
S.check("a refused sensitive right restores the notification listener",
        phone.LISTENER in box.phone_state()["listeners"], box.phone_state()["listeners"])
box.stand_phone(refuse=["listener_back"], appops={}, listeners=[phone.LISTENER])
try:
    p.give("sensitive")
    S.check("a listener that does not come back is reported, not passed over", False)
except phone.Refused as e:
    S.check("a listener that does not come back is refused with listener_back and a clear sentence",
            e.code == "listener_back" and "notification listener" in e.text, (e.code, e.text))
S.check("after listener_back the phone's listener is off, as the sentence says",
        phone.LISTENER not in box.phone_state()["listeners"], box.phone_state()["listeners"])
box.stand_phone(refuse=[], listeners=[phone.LISTENER], appops={})
p.close()
S.finish()
