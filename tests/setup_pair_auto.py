#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`--auto` never asks a question and never pairs, in the states that need a code; after a full setup it runs its two
steps only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
src = box.src
DIGITS = "123456"
AT = {"pairing": [{"address": "192.0.2.10:37003"}]}
NO_TYPING = ("Type the six digits", "Check that this is your phone, then type the six digits")


def fresh(**fields):
    box.fresh()
    box.phone_set(**dict(AT, **fields))


def pairing_calls():
    return [c for c in box.calls() if c["argv"][:1] == ["pair"]]


for auto_name, fields in (("two phones", {"pairing": [{"address": "192.0.2.10:37003"},
                                                      {"address": "192.0.2.11:37004"}]}),
                          ("wrong code", {}), ("not paired", {"pairing": []}), ("Android 13", {"sdk": 33})):
    fresh(**fields)
    code, text = B.child(src, "", 0, auto=True, stdin=DIGITS + "\n")
    S.check(f"--auto, {auto_name}: never asks a question", not any(x in text for x in NO_TYPING), text.strip()[-200:])
    S.check(f"--auto, {auto_name}: never starts a new pairing", not pairing_calls())

fresh()
code, text = B.child(src, "", 0, stdin=DIGITS + "\n\n")
code, text = B.child(src, "", 0, auto=True, stdin="")
S.check("--auto after a full setup: runs its two steps only, and asks nothing",
        code == 0 and "Helper on your phone:" in text and "Connection:" in text and "This computer:" not in text
        and "Pairing:" not in text and not any(x in text for x in NO_TYPING), text.strip()[-240:])

box.cleanup()
S.finish()
