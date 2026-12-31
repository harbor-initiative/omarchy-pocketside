# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Pairing this computer with the phone: the phone's pairing page is found on the network, the six digits it shows
are asked for, and the phone is paired, connected and checked. The digits go to the phone on standard input only;
they are never kept, logged or put in a message.

A phone that accepts this computer's key with no code is taken as paired only when an earlier run of this step
already began the pairing (its record holds phone-pairing): any device on the network can announce itself and accept
every key. The result is written to phone.json in the config folder: the serial, model and Android level, which every
later step checks the phone against.
"""
import ipaddress
import json
import re
import time

import common
import phone
from placed import Refused

PAIRING = "_adb-tls-pairing._tcp"
CONNECT = "_adb-tls-connect._tcp"
SERIAL = re.compile(r"[A-Za-z0-9._-]{1,64}")
CODE = re.compile(r"\d{6}")
MIN_SDK = 34                                   # Android 14
PAGE_WAIT = 300                                # s the pairing page may take to show, counted from the first look
PAGE_LOOK = 2                                  # s between two looks at the network
TRIES = 3                                      # codes asked for in all

FOUND = "The network lists a phone at {address}: serial {serial}, model {model}."
FOUND_NO_MODEL = "The network lists a phone at {address}: serial {serial}."
ASK = "Check that this is your phone, then type the six digits it shows now and press Enter:"
WAITING = "Waiting for your phone to show its code again (Ctrl+C stops) ..."
NOT_SHOWING = ("Your phone isn't showing its pairing code on this network. Follow the steps above on the phone, keep "
               "it on the same Wi-Fi as this computer, then run setup again.")
NOT_ANNOUNCED = ("Your phone shows the code but isn't answering yet. Keep its pairing code on the screen, wait a "
                 "moment, then run setup again.")
TWO_PHONES = ("Devices at {} all show a pairing code on this network, so it is not clear which one is your phone. Turn "
              "off Wireless debugging on the one that is not your phone, or do this on a network you trust, then run "
              "setup again.")
NO_ANSWER = "Pairing needs the six digits your phone shows. Open setup in a terminal to pair it."
WRONG_CODE = ("That code was not right, or it has run out. Open the pairing code on your phone again and type the six "
              "digits it shows now.")
WRONG_LAST = "That code was not right three times, so setup stops here. Run setup again to start over."
NOT_PAIRED = "Couldn't pair with your phone. Open the pairing code on the phone again, then run setup again."
OLD_ANDROID = ("Your phone has Android {n}. Pocketside needs Android 14 or newer. Nothing more was changed; "
               "pocketside uninstall takes the pairing back.")
ACCEPTS = "Your phone accepts this computer already, so no code is needed."


def paired_serial():
    """The serial of the phone this computer was paired with, from phone.json; None when there is none."""
    d = common.phone_json()
    serial = d.get("serial") if d else None
    return serial if isinstance(serial, str) and SERIAL.fullmatch(serial) else None


def _entries(kind):
    """The announcements of one service on this network: IPv4 address, port, the text records and the name."""
    _, text = common.out("timeout", "10", "avahi-browse", "-rtp", kind, t=15)
    found = []
    for line in text.splitlines():
        f = line.split(";")
        if len(f) < 9 or f[0] != "=" or f[2] != "IPv4" or not f[8].isdigit():
            continue
        try:
            ipaddress.IPv4Address(f[7])
        except ValueError:
            continue
        found.append({"ip": f[7], "port": int(f[8]), "name": f[3], "txt": ";".join(f[9:])})
    return found


def _serial_of(entry):
    """The phone's serial, read the same way the phone's own announcement check reads it."""
    return phone._serial_of(entry["name"], entry["txt"])


def _connect_entries():
    return [dict(e, serial=_serial_of(e)) for e in _entries(CONNECT) if _serial_of(e)]


def _txt(entry):
    """The text records of an announcement as a dict; the first value of a key wins."""
    values = {}
    for quoted in phone.TXT_RECORD.findall(entry.get("txt", "")):
        key, sep, value = phone._avahi_unescape(quoted).partition("=")
        if sep and key in ("serial", "model", "name") and value:
            values.setdefault(key, value)
    return values


def _model_of(entry):
    """The model or name the phone itself announced, cleaned for display; "" when it gave none."""
    values = _txt(entry)
    return phone.clean(values.get("model") or values.get("name") or "", 80).strip()


def _found_line(entry, address):
    """What the network says about the phone before the code is asked, not a verification claim."""
    model = _model_of(entry)
    serial = phone.clean(entry["serial"], 80)
    if model:
        return FOUND.format(address=address, serial=serial, model=model)
    return FOUND_NO_MODEL.format(address=address, serial=serial)


def _write_phone_json(facts):
    common.private_dir(common.CONFIG)
    data = {"v": 1, "serial": facts["serial"], "model": facts["model"], "sdk": facts["sdk"],
            "android": facts.get("android")}
    common.write_file(common.CONFIG / "phone.json", json.dumps(data, indent=1) + "\n")


def check_stored_android():
    """The Android level of the paired phone, as phone.json keeps it. A stored level below Android 14 is read again
    when the phone answers, since the phone may have been updated since; when it does not answer, the stored level
    stands and the same sentence is said."""
    d = common.phone_json() or {}
    if (d.get("sdk") or 0) < MIN_SDK:
        same = {(e["ip"], e["port"]) for e in _connect_entries() if e["serial"] == d.get("serial")}
        if len(same) > 1:
            raise Refused(phone.TWO_ADDRESSES, "two_addresses")
        for entry in _connect_entries():
            if entry["serial"] != d.get("serial"):
                continue
            with phone.Phone(entry["serial"]) as p:
                try:
                    p.connect(f"{entry['ip']}:{entry['port']}")
                except Refused:
                    break
                facts = p.facts()
            _write_phone_json(dict(facts, serial=entry["serial"]))
            break
        d = common.phone_json() or {}
    _check_android({"sdk": d.get("sdk"), "android": d.get("android")})


def _check_android(facts):
    if facts["sdk"] is None or facts["sdk"] < MIN_SDK:
        raise Refused(OLD_ANDROID.format(n=facts.get("android") or "a version that could not be read"), "old_android")


KNOWN_HOSTS = ".android/adb_known_hosts.pb"      # adb's list of the phones it paired with, in the adb folder


def _adb_knows(name):
    """Whether adb's list of paired phones names this announced name as a whole name. A missing or unreadable list, or
    a name that is only a part of a longer one, means no."""
    try:
        data = (common.CONFIG / "adb" / KNOWN_HOSTS).read_bytes()
    except OSError:
        return False
    whole = rb"(?<![A-Za-z0-9_\-])" + re.escape(name.encode()) + rb"(?![A-Za-z0-9_\-])"
    return re.search(whole, data) is not None


def _connected_before(connects, rec):
    """The one announced phone, if it accepts this computer's key with no code. Only an earlier run that began the
    pairing (phone-pairing in the record), and whose phone adb's list of paired phones names, may skip the code; for
    any other run the code is always asked."""
    if not any(it["kind"] == "phone-pairing" for it in rec.items()):
        return False
    if len({e["serial"] for e in connects}) != 1:
        return False
    if len({(e["ip"], e["port"]) for e in connects}) > 1:     # one address only, as connect() wants
        raise Refused(phone.TWO_ADDRESSES, "two_addresses")
    entry = connects[0]
    if not _adb_knows(entry["name"]):
        return False
    with phone.Phone(entry["serial"]) as p:
        try:
            p.connect(f"{entry['ip']}:{entry['port']}")
        except Refused:
            return False
        facts = p.facts()
    _write_phone_json(dict(facts, serial=entry["serial"]))
    _check_android(facts)
    return True


def wait_for_page(after, wait):
    """The one pairing page on the network, as its entry. With `wait`, it is looked for every PAGE_LOOK seconds for up
    to PAGE_WAIT seconds; without it, only once. `after` is the port of the page just tried: the phone closes that page
    for a new code, so a page with another port is waited for."""
    end = time.monotonic() + (PAGE_WAIT if wait else 0)
    while True:
        found = _entries(PAIRING)
        ips = sorted({e["ip"] for e in found})
        if len(ips) > 1:
            raise Refused(TWO_PHONES.format(", ".join(ips)), "two_phones")
        fresh = [e for e in found if e["port"] != after]
        if fresh:
            return fresh[0]
        if time.monotonic() >= end:
            raise Refused(NOT_SHOWING, "not_announced")
        time.sleep(PAGE_LOOK)


def _pair_with(rec, ip, page, connect, digits):
    """Pair with the code, then connect and check the phone. The facts when the code was right; None when it was not."""
    if not any(it["kind"] == "phone-pairing" for it in rec.items()):
        rec.add("phone-pairing", "this computer", side="phone", had=False)
    with phone.Phone(connect["serial"]) as p:
        try:
            p.pair(f"{ip}:{page['port']}", digits)
        except Refused as e:
            if e.code == "code":
                return None
            raise Refused(NOT_PAIRED, "pair") from None
        p.connect(f"{ip}:{connect['port']}")
        facts = p.facts()
    _write_phone_json(facts)
    _check_android(facts)
    return facts


def run(rec, say, ask, wait=False):
    """Pair with one phone and write phone.json. `ask(question)` gives the typed answer, or None when no one can type
    one. With `wait`, the pairing page is waited for, and after a wrong code the page is waited for again; up to TRIES
    codes in all. Raises Refused with one sentence when it cannot."""
    if paired_serial():
        check_stored_android()
        return
    connects = _connect_entries()
    if _connected_before(connects, rec):
        say(ACCEPTS)
        return
    tried = None
    for attempt in range(1, TRIES + 1):
        page = wait_for_page(tried, wait)
        ip = page["ip"]
        mine = [e for e in connects if e["ip"] == ip] or [e for e in _connect_entries() if e["ip"] == ip]
        if not mine:
            raise Refused(NOT_ANNOUNCED, "not_announced")
        say(_found_line(mine[0], f"{ip}:{page['port']}"))
        answer = ask(ASK)
        if answer is None:
            raise Refused(NO_ANSWER, "code_needed")
        digits = answer.strip()
        facts = _pair_with(rec, ip, page, mine[0], digits) if CODE.fullmatch(digits) else None
        digits = None
        if facts is not None:
            say(f"Paired with {facts['model'] or 'your phone'}.")
            return
        if attempt == TRIES:
            raise Refused(WRONG_LAST, "code")
        say(WRONG_CODE)
        say(WAITING)
        tried = page["port"]
