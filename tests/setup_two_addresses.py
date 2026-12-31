#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""One address for the paired phone: when its name is announced at two addresses, no address is tried and setup says so.
The same holds for the pairing pages: two devices that show a code are named by their addresses, and no digits go to
either of them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

TWO = "Two devices answer to your phone's name. Do this on a network you trust."
PAGES = "Devices at 192.0.2.10, 192.0.2.11 all show a pairing code on this network"
MINE = b"adb-PKTEST0001-abcdef"              # the announced name of the stand's phone
KNOWN = ".config/pocketside/adb/.android/adb_known_hosts.pb"
PHONE_JSON = ".config/pocketside/phone.json"
TWO_ADDRESSES_ANNOUNCED = [{"address": "192.0.2.10:37001", "serial": S.SERIAL},
                           {"address": "192.0.2.11:37001", "serial": S.SERIAL}]
DIGITS = "123456\n"

box = B.SetupBox()
src = box.src


def tried(*addresses):
    """Whether adb was asked about any of these addresses."""
    return any(a in " ".join(c["argv"]) for c in box.calls() for a in addresses)


def pairing_calls():
    return [c for c in box.calls() if "pair" in c["argv"]]


def known_hosts():
    path = box.home / KNOWN
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes([len(MINE)]) + MINE)


try:
    # a pairing run that began earlier, and a phone that announces its name at two addresses: nothing is tried
    box.fresh()
    box.phone_set(announced=TWO_ADDRESSES_ANNOUNCED)
    known_hosts()
    code, text = B.child(src, "pair", 0, preset="phone-pairing", stdin="")
    S.check("pairing: two addresses for the phone's name are refused with one sentence", TWO in text and code != 0,
            text.strip()[-200:])
    S.check("pairing: no address of the two is tried, and no code is sent",
            not tried("192.0.2.10", "192.0.2.11") and not pairing_calls(), box.calls()[:3])

    # a phone that is already paired: connecting to it is refused the same way
    box.fresh()
    box.phone_set(announced=TWO_ADDRESSES_ANNOUNCED)
    (box.home / PHONE_JSON).parent.mkdir(parents=True, exist_ok=True)
    (box.home / PHONE_JSON).write_text('{"v": 1, "serial": "%s", "model": "Example-One", "sdk": 37, "android": "17"}'
                                       % S.SERIAL)
    code, text = B.child(src, "bridge", 0)
    S.check("bridge: a paired phone with two addresses is refused with the same sentence", TWO in text and code != 0,
            text.strip()[-200:])
    S.check("bridge: no address of the two is tried", not tried("192.0.2.10", "192.0.2.11"), box.calls()[:3])

    # two devices with different serials announce and an earlier run began the pairing: the code is still asked
    box.fresh()
    box.phone_set(accepts_all=True, pairing=[{"address": "192.0.2.10:37003"}],
                  announced=[{"address": "192.0.2.10:37001", "serial": S.SERIAL},
                             {"address": "192.0.2.11:37001", "serial": S.OTHER_SERIAL}])
    known_hosts()
    code, text = B.child(src, "pair", 0, preset="phone-pairing", stdin=DIGITS)
    S.check("two phones announce: the code is asked and no phone is accepted without it",
            code == 0 and "Check that this is your phone, then type the six digits" in text
            and "accepts this computer already" not in text,
            text.strip()[-240:])

    # two devices show a pairing code: both are named, the one that is not the phone is to be turned off, no digits sent
    box.fresh()
    box.phone_set(pairing=[{"address": "192.0.2.10:37003"}, {"address": "192.0.2.11:37004"}])
    code, text = B.child(src, "pair", 0, stdin=DIGITS)
    S.check("two pairing pages: the sentence names both addresses, and does not blame your own phone",
            PAGES in text and "the one that is not your phone" in text and code != 0, text.strip()[-240:])
    S.check("two pairing pages: no digits go to either device", not pairing_calls(), box.calls()[:3])
finally:
    box.cleanup()
S.finish()
