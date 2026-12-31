#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The pairing steps that stop with a sentence, each with a second run that goes on: no pairing page, two phones, a phone
not answering, a wrong or expired code."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("no pairing page on the network",
       lambda: box.phone_set(pairing=[]), "pair", "123456\n",
       ["isn't showing its pairing code"], lambda: box.phone_set(**X.PHONE_AT), fix_stdin="123456\n")
C.case("two phones show a pairing code",
       lambda: box.phone_set(pairing=[{"address": "192.0.2.10:37003"}, {"address": "192.0.2.11:37004"}]),
       "pair", "123456\n", ["Devices at 192.0.2.10, 192.0.2.11 all show a pairing code"], lambda: box.phone_set(**X.PHONE_AT), fix_stdin="123456\n")
C.case("the pairing code shows but the phone is not answering yet",
       lambda: box.phone_set(announced=[]), "pair", "123456\n", ["isn't answering yet"],
       lambda: box.phone_set(announced=[{"address": S.ADDRESS, "serial": S.SERIAL}]), fix_stdin="123456\n")
C.case("wrong code: adb says protocol fault",
       lambda: None, "pair", "000000\n", ["That code was not right"], lambda: None, fix_stdin="123456\n")
C.case("expired code is the same sentence",
       lambda: box.phone_set(pair_code="999999"), "pair", "123456\n", ["That code was not right"],
       lambda: box.phone_set(pair_code="123456"), fix_stdin="123456\n")
box.cleanup()
S.finish()
