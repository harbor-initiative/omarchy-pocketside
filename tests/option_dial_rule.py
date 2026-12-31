#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial number rule: a tel: link is percent-decoded once, its ;... suffix dropped, (0) after + and separators
removed, and only the documented pattern of at most 20 characters is kept. Numbers that start with * or # are refused."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

folder = L.SRC / "options" / "dial"
parts.load_file("option_dial_rule", folder / "__init__.py", "Option", folder)
check = sys.modules["option_dial_rule"].check_number

GOOD = [
    ("5550100", "5550100"),
    ("tel:5550100", "5550100"),
    ("TEL:5550100", "5550100"),
    ("  tel:+15550100  ", "+15550100"),
    ("tel:+44%20(0)20%207946%200123", "+442079460123"),
    ("tel:555-0100", "5550100"),
    ("tel:555.0100", "5550100"),
    ("tel:555 0100", "5550100"),
    ("tel:555\u20130100", "5550100"),         # a dash category
    ("tel:+1 (555) 010-0100;ext=7", "+15550100100"),
    ("tel:1%2A%2306%23", "1*#06#"),          # percent-decoded once; * and # inside are kept
    ("tel:" + "1" * 20, "1" * 20),
    ("tel:+" + "1" * 19, "+" + "1" * 19),
    ("555*12#", "555*12#"),
]
BAD = [
    None, 123, "", "tel:", "5", "+", "abc", "tel:abc",
    "*123#", "#123", "tel:*#06#", "tel:%2A123%23",        # starts with * or #
    "tel:" + "1" * 21, "tel:+" + "1" * 20,               # longer than 20
    "tel:" + "1" * 197,                                  # longer than 200 characters of input
    "tel:12 34 56 78 90 12 34 56 78 901",                 # 21 digits
    "tel:12/34?56", "tel:12+34", "tel:++1234", "tel:12_34",
]

bad_list = []
for text, want in GOOD:
    got = check(text)
    if got != want:
        bad_list.append((text, want, got))
L.check("good numbers normalise as documented", not bad_list, bad_list)

wrong = []
for text in BAD:
    got = check(text)
    if got is not None:
        wrong.append((text, got))
L.check("bad numbers are refused", not wrong, wrong)
L.check("a 2-character number is the shortest accepted", check("12") == "12" and check("1") is None,
        (check("12"), check("1")))
L.check("more than 200 characters of input is refused before decoding", check("tel:" + "1" * 197) is None,
        len("tel:" + "1" * 197))
L.finish()
