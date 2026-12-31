#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Pairing: the sentence for each way it can fail, the digits that never leave standard input, and Android 13 refused."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
src = box.src
DIGITS = "123456"
ANSWER = "Check that this is your phone, then type the six digits it shows now and press Enter:"
AT = {"pairing": [{"address": "192.0.2.10:37003"}]}
NO_TYPING = ("Type the six digits", ANSWER)


def fresh(**fields):
    box.fresh()
    box.phone_set(**dict(AT, **fields))


def paired_before():
    return (box.home / ".config/pocketside/phone.json").exists()


def pairing_calls():
    return [c for c in box.calls() if c["argv"][:1] == ["pair"]]


def no_digits_anywhere_visible(text):
    """No digits of the code in the text, the stand's call log, or the files setup keeps outside the phone's files."""
    if DIGITS in text:
        return False
    for c in box.calls():
        if DIGITS in " ".join(c["argv"]):
            return False
    for name in ("placed.json", "events.log"):
        for p in (box.home / ".local/state/pocketside").glob(name):
            if DIGITS in p.read_text(errors="replace"):
                return False
    return True


def wrong(name, fields, typed, says, no_call=False):
    fresh(**fields)
    code, text = B.child(src, "pair", 0, stdin=typed + "\n")
    S.check(f"{name}: the sentence says what to do", any(x in text for x in says), text.strip()[-240:])
    S.check(f"{name}: the run ends with a failure code", code != 0, code)
    S.check(f"{name}: the code is not in the text, the log or the call log",
            no_digits_anywhere_visible(text) or typed.strip() != DIGITS)
    if "Android" in name:
        recorded = json.loads((box.home / ".config/pocketside/phone.json").read_text())
        S.check(f"{name}: the phone's level is recorded, so uninstall can reach it to take the pairing back",
                recorded.get("sdk") == 33 and recorded.get("serial") == S.SERIAL, recorded)
    else:
        S.check(f"{name}: nothing is written as paired", not paired_before())
    if no_call:
        S.check(f"{name}: nothing is sent to the phone", not pairing_calls(), pairing_calls())


wrong("wrong code", {}, "000000", ["That code was not right"])
wrong("expired code", {"pair_code": "999999"}, DIGITS, ["That code was not right"])
wrong("typed letters", {}, "12ab56", ["That code was not right"], no_call=True)
wrong("two phones", {"pairing": [{"address": "192.0.2.10:37003"}, {"address": "192.0.2.11:37004"}]}, DIGITS,
      ["Devices at 192.0.2.10, 192.0.2.11 all show a pairing code"])
wrong("other network: no pairing page", {"pairing": []}, DIGITS, ["isn't showing its pairing code"])
wrong("pairing page, but the phone is not answering", {"announced": []}, DIGITS, ["isn't answering yet"])
wrong("Android 13", {"sdk": 33}, DIGITS, ["Pocketside needs Android 14 or newer"])

fresh()
code, text = B.child(src, "pair", 0, stdin="")
S.check("no code typed: setup says what to do and asks no second time",
        code != 0 and "Pairing needs the six digits" in text and text.count(ANSWER) == 1, text.strip()[-200:])

fresh()

fresh()
code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
S.check("the code goes on standard input, never as an argument", code == 0 and any(
    c["stdin_len"] == 7 for c in pairing_calls()), pairing_calls())
S.check("the code is in no file the setup keeps", no_digits_anywhere_visible(text))

fresh()
code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
again_code, again = B.child(src, "pair", 0, stdin="")
S.check("paired before: a second pairing asks nothing", again_code == 0 and not any(x in again for x in NO_TYPING),
        again.strip()[-200:])

box.cleanup()
S.finish()
