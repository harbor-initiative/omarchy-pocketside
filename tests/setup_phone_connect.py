#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Finding and connecting to one phone by its exact serial: a phone that is not announced, a second phone that is
announced, a wrong phone at the address, reconnecting after the address changed; pairing with the code on standard
input."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"


def refused_with(code, call):
    try:
        call()
    except phone.Refused as e:
        return e.code == code, e.text
    return False, "no refusal"


p = phone.Phone(S.SERIAL, home)
S.check("announced: the phone's address is found by its exact serial",
        p.announced() == [(S.ADDRESS, S.SERIAL)], p.announced())
addr = p.connect()
S.check("connect: finds the announced address and connects", addr == S.ADDRESS and p.address == S.ADDRESS)
S.check("connect: the phone's serial is read from the phone and matches",
        p.sh(["getprop ro.serialno"])[1].strip() == S.SERIAL)
p.close()

# a second phone announces here too: only the one with our serial is tried
box.stand_phone(announced=[{"address": S.ADDRESS, "serial": S.SERIAL},
                           {"address": "192.0.2.11:37002", "serial": S.OTHER_SERIAL}],
                reachable=[S.ADDRESS, "192.0.2.11:37002"])
q = phone.Phone(S.SERIAL, home)
S.check("second phone: its address is not tried", q.connect() == S.ADDRESS)
S.check("second phone: no call went to its address",
        not any("192.0.2.11:37002" in c["argv"] for c in box.calls()))
q.close()

# nothing announced with our serial
box.stand_phone(announced=[{"address": "192.0.2.11:37002", "serial": S.OTHER_SERIAL}], reachable=[])
ok, text = refused_with("not_announced", lambda: phone.Phone(S.SERIAL, home).connect())
S.check("not announced: refused in a sentence that says what to turn on", ok and "Wireless debugging" in text, text[:60])

# announced with our serial, but the phone at the address is another one
box.stand_phone(serial=S.OTHER_SERIAL, announced=[{"address": S.ADDRESS, "serial": S.SERIAL}],
                reachable=[S.ADDRESS])
w = phone.Phone(S.SERIAL, home)
ok, text = refused_with("wrong_phone", lambda: w.connect())
S.check("wrong phone: refused, and the connection is dropped", ok and w.address is None
        and box.phone_state()["connected"] == [], text[:60])
box.stand_phone(serial=S.SERIAL)

# the address changed: reconnect finds the new one from the announcements
box.stand_phone(announced=[{"address": "192.0.2.12:37003", "serial": S.SERIAL}], reachable=["192.0.2.12:37003"])
r = phone.Phone(S.SERIAL, home)
S.check("reconnect: the new address is found and used", r.connect() == "192.0.2.12:37003")
r.close()

# reconnect after the phone moved: the old connection is dropped, the new address is used
box.stand_phone(announced=[{"address": S.ADDRESS, "serial": S.SERIAL}], reachable=[S.ADDRESS])
moved = phone.Phone(S.SERIAL, home)
S.check("reconnect: first connection at the old address", moved.connect() == S.ADDRESS)
box.stand_phone(announced=[{"address": "192.0.2.13:37004", "serial": S.SERIAL}], reachable=["192.0.2.13:37004"])
S.check("reconnect: the phone moved, and reconnect uses the new address", moved.reconnect() == "192.0.2.13:37004"
        and moved.address == "192.0.2.13:37004")
S.check("reconnect: the old address was disconnected first",
        any(c["argv"] == ["disconnect", S.ADDRESS] for c in box.calls()))
moved.close()

# the address is given: it must still be the phone with our serial
box.stand_phone(reachable=[S.ADDRESS])
S.check("explicit address: connects when the serial matches", phone.Phone(S.SERIAL, home).connect(S.ADDRESS) == S.ADDRESS)
ok, text = refused_with("not_reached", lambda: phone.Phone(S.SERIAL, home).connect("192.0.2.99:37009"))
S.check("explicit address that is not reachable: refused in a sentence", ok and "Can't reach" in text)
ok, _ = refused_with("wrong_phone", lambda: (box.stand_phone(serial=S.OTHER_SERIAL),
                                              phone.Phone(S.SERIAL, home).connect(S.ADDRESS))[1])
S.check("explicit address with another phone on it: refused", ok)
box.stand_phone(serial=S.SERIAL)

# pairing: the code goes in on standard input; never as an argument
box.stand_phone(pair_code="654321")
pp = phone.Phone(S.SERIAL, home)
ok, text = refused_with("code", lambda: pp.pair("192.0.2.10:41000", "111111"))
S.check("pair: a wrong code is refused with the sentence for it", ok and "not right" in text)
box.stand_phone(pair_code="654321", mode="pair_exit0")
ok, text = refused_with("code", lambda: pp.pair("192.0.2.10:41000", "111111"))
S.check("pair: a wrong code with exit 0 is refused too", ok, text[:50])
box.stand_phone(pair_code="654321", mode="")
ok, text = refused_with("code", lambda: pp.pair("192.0.2.10:41000", "12345"))
S.check("pair: a code that is not six digits is refused before adb runs", ok)
calls_before = len(box.calls())
paired = refused_with("none", lambda: pp.pair("192.0.2.10:41000", "654321"))
new_calls = box.calls()[calls_before:]
pair_call = [c for c in new_calls if c["argv"][:1] == ["pair"]]
S.check("pair: the right code pairs without an error", paired == (False, "no refusal"), paired)
S.check("pair: the code is sent on standard input (six digits and a new line)",
        pair_call and pair_call[0]["stdin_len"] == 7, pair_call)
S.check("pair: the code is never an argument", pair_call and not any("654321" in a for a in pair_call[0]["argv"]))
S.check("pair: this computer's key is now paired on the phone", len(box.phone_state()["paired"]) == 1)

# the serial: the text record whose key is exactly serial; without one, the service name's adb-<serial>-<six letters or digits>
def announced_by(record):
    box.stand_phone(announced=[record], reachable=[S.ADDRESS])
    return phone.Phone(S.SERIAL, home).announced()


S.check("serial: with a serial record, the record's serial is taken",
        announced_by({"address": S.ADDRESS, "serial": S.SERIAL}) == [(S.ADDRESS, S.SERIAL)])
S.check("serial: without a serial record (Android 14 to 16), the service name's serial is taken",
        announced_by({"address": S.ADDRESS, "serial": None, "name_serial": S.SERIAL}) == [(S.ADDRESS, S.SERIAL)])
box.stand_phone(model="Example serial=OTHER")
S.check("serial: a phone name that holds serial=OTHER is not read as the serial",
        announced_by({"address": S.ADDRESS, "serial": None, "name_serial": S.SERIAL}) == [(S.ADDRESS, S.SERIAL)])
S.check("serial: with a serial record and a name that holds serial=OTHER, the record's serial is taken",
        announced_by({"address": S.ADDRESS, "serial": S.SERIAL}) == [(S.ADDRESS, S.SERIAL)])
box.stand_phone(model="Example-One")
DASHED = "PK-TEST-0001"
S.check("serial: a serial with dashes is taken whole, from the name",
        announced_by({"address": S.ADDRESS, "serial": None, "name_serial": DASHED}) == [(S.ADDRESS, DASHED)])
S.check("serial: a serial with dashes is taken whole, from the record",
        announced_by({"address": S.ADDRESS, "serial": DASHED}) == [(S.ADDRESS, DASHED)])
S.check("serial: escaped letters in the service name are read as the letters",
        announced_by({"address": S.ADDRESS, "serial": None, "name_serial": S.SERIAL, "escape_name": True})
        == [(S.ADDRESS, S.SERIAL)])
S.check("serial: a name without the adb- start, or without six letters at its end, gives no serial",
        phone._serial_of("PKTEST0001-abcdef", "") is None and phone._serial_of("adb-PKTEST0001", "") is None
        and phone._serial_of("adb-PKTEST0001-abcde", "") is None)
S.check("serial: digits among the six, and the (2) of a name that was taken, give the serial",
        phone._serial_of("adb-PKTEST0001-4bC9e0", "") == "PKTEST0001"
        and phone._serial_of("adb-PKTEST0001-abcdef (2)", "") == "PKTEST0001"
        and phone._serial_of("adb-PKTEST0001-abcdef\\032\\0402\\041", "") == "PKTEST0001"
        and phone._serial_of("adb-PKTEST0001-abcdef (x)", "") is None)
S.check("serial: a serial with a dash before the six letters is taken whole, as documented",
        phone._serial_of("adb-PKTEST0001-ab-abcdef", "") == "PKTEST0001-ab")
S.check("serial: a record that is not the exact key serial is not taken",
        announced_by({"address": S.ADDRESS, "serial": None, "name_serial": S.SERIAL}) != []
        and announced_by({"address": S.ADDRESS, "serial": "", "name_serial": S.SERIAL}) == [(S.ADDRESS, S.SERIAL)])

# two phones, both with their names: only ours is tried, and the other one's address is not called
box.stand_phone(announced=[{"address": S.ADDRESS, "serial": None, "name_serial": S.SERIAL},
                           {"address": "192.0.2.11:37002", "serial": None, "name_serial": S.OTHER_SERIAL}],
                reachable=[S.ADDRESS, "192.0.2.11:37002"])
S.check("two phones by name: both are found, with their own serials",
        sorted(phone.Phone(S.SERIAL, home).announced()) == sorted([(S.ADDRESS, S.SERIAL),
                                                                    ("192.0.2.11:37002", S.OTHER_SERIAL)]))
calls_before = len(box.calls())
S.check("two phones by name: our phone is connected, the other one is not called",
        phone.Phone(S.SERIAL, home).connect() == S.ADDRESS
        and not any("192.0.2.11:37002" in c["argv"] for c in box.calls()[calls_before:]))

# a stranger announces our serial: the phone that answers is the one that is not ours, so the serial check refuses
box.stand_phone(serial=S.OTHER_SERIAL, announced=[{"address": S.ADDRESS, "serial": S.SERIAL}], reachable=[S.ADDRESS])
ok, text = refused_with("wrong_phone", lambda: phone.Phone(S.SERIAL, home).connect())
S.check("stranger with our serial: the phone's own serial differs, so the sentence says it is the wrong phone",
        ok and box.phone_state()["connected"] == [], text[:60])
# a stranger announces our serial and its key is not one this computer is allowed: adb says unauthorized
box.stand_phone(serial=S.SERIAL, mode="unauthorized", announced=[{"address": S.ADDRESS, "serial": S.SERIAL}],
                reachable=[S.ADDRESS])
ok, text = refused_with("unauthorized", lambda: phone.Phone(S.SERIAL, home).connect())
S.check("stranger with our serial and another key: refused as unauthorized, in its sentence",
        ok and box.phone_state()["connected"] == [], text[:60])
box.stand_phone(mode="")

# this tool connects over IPv4 only: an announcement over IPv6 is not taken, and the IPv4 one still is
box.stand_phone(announced=[{"address": "2001:db8::10:37001", "serial": S.SERIAL, "family": "IPv6"},
                           {"address": S.ADDRESS, "serial": S.SERIAL, "family": "IPv4"}],
                reachable=[S.ADDRESS])
found = phone.Phone(S.SERIAL, home).announced()
S.check("announced: an IPv6 announcement is not taken, the IPv4 one is", found == [(S.ADDRESS, S.SERIAL)], found)

S.finish()
