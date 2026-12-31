#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A phone that accepts this computer's key with no code proves nothing. The code is left out only when an earlier run
on this computer began the pairing (phone-pairing in the record) and adb's list of paired phones names the phone's
announced name as a whole name. The device here accepts everything, as a stranger's device would."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

ASK = "Check that this is your phone, then type the six digits it shows now and press Enter:"
ACCEPTS = "Your phone accepts this computer already, so no code is needed."
AT = [{"address": "192.0.2.10:37003"}]
PHONE_JSON = ".config/pocketside/phone.json"
KNOWN = ".config/pocketside/adb/.android/adb_known_hosts.pb"
MINE = b"adb-PKTEST0001-abcdef"      # the announced name of the stand's phone
OTHER = b"adb-PKTEST0002-abcdef"     # the name of another phone

box = B.SetupBox()
src = box.src


def calls(name):
    return [c for c in box.calls() if c["argv"][:1] == [name]]


def known_hosts(*names):
    path = box.home / KNOWN
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(bytes([len(n)]) + n for n in names))


def written():
    return (box.home / PHONE_JSON).exists()


box.fresh()
box.phone_set(accepts_all=True, pairing=AT)
code, text = B.child(src, "pair", 0, stdin="000001\n")
S.check("a device that accepts everything, no earlier run: the code is still asked", ASK in text,
        text.strip()[-300:])
S.check("no connection is made before the code is right", not calls("connect"),
        [c["argv"] for c in calls("connect")][:2])
S.check("a wrong code leaves nothing written, and the run fails", code != 0 and not written(), code)

box.fresh()
box.phone_set(accepts_all=True, pairing=[{"address": "192.0.2.10:37003"}, {"address": "192.0.2.11:37004"}])
code, text = B.child(src, "pair", 0, stdin="123456\n")
S.check("two pairing pages: refused with both addresses named, and no digits sent",
        code != 0 and "Devices at 192.0.2.10, 192.0.2.11" in text and not calls("pair"),
        (code, text.strip()[-200:]))

box.fresh()
box.phone_set(accepts_all=True, pairing=AT,
              announced=[{"address": "192.0.2.10:37001", "serial": S.SERIAL},
                         {"address": "192.0.2.11:37001", "serial": S.OTHER_SERIAL}])
known_hosts(MINE)
code, text = B.child(src, "pair", 0, stdin="123456\n", preset="phone-pairing")
S.check("two serials announce: the earlier run still asks for the code",
        code == 0 and ASK in text and "accepts this computer already" not in text, text.strip()[-200:])

box.fresh()
box.phone_set(accepts_all=True, pairing=AT)
known_hosts(OTHER)
code, text = B.child(src, "pair", 0, stdin="000001\n", preset="phone-pairing")
S.check("an interrupted run, adb's list names another phone only: the code is asked, no connection",
        ASK in text and not calls("connect"), text.strip()[-300:])
S.check("... nothing is written and the run fails", code != 0 and not written(), code)

box.fresh()
box.phone_set(accepts_all=True, pairing=AT)
known_hosts(MINE + b"X")
code, text = B.child(src, "pair", 0, stdin="000001\n", preset="phone-pairing")
S.check("an interrupted run, the name is only a part of a longer name in adb's list: the code is asked",
        ASK in text and code != 0 and not written(), text.strip()[-300:])

box.fresh()
box.phone_set(accepts_all=True, pairing=AT)
code, text = B.child(src, "pair", 0, stdin="000001\n", preset="phone-pairing")
S.check("an interrupted run and no list from adb: the code is asked, and nothing is written",
        ASK in text and code != 0 and not written(), text.strip()[-300:])

box.fresh()
box.phone_set(accepts_all=True, pairing=AT)
known_hosts(OTHER, MINE)
code, text = B.child(src, "pair", 0, stdin="", preset="phone-pairing")
S.check("an interrupted run and adb's list names this phone: accepted with no code, the run goes on",
        code == 0 and ACCEPTS in text and ASK not in text, text.strip()[-300:])
S.check("no digits were sent to the phone", not calls("pair"), len(calls("pair")))
S.check("the phone's facts are written", written())

box.fresh()
box.phone_set(accepts_all=False, pairing=AT)
code, text = B.child(src, "pair", 0, stdin="123456\n", preset="phone-pairing")
S.check("an interrupted run, the phone refuses now: the code is asked and the pairing goes on",
        code == 0 and ASK in text and written(), text.strip()[-300:])
S.check("after the right code adb's list names this phone",
        (box.home / KNOWN).exists() and MINE in (box.home / KNOWN).read_bytes())

box.cleanup()
S.finish()
