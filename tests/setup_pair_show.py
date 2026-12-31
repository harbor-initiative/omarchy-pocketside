# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What pairing shows before it asks for the six digits: the pairing address, the announced serial and the model or
name from mDNS, with a check that it is the person's phone. A second pairing page is still refused without showing a
single phone as the one to confirm."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

FOUND = "The network lists a phone at 192.0.2.10:37003: serial PKTEST0001, model Example-One."
NO_MODEL = "The network lists a phone at 192.0.2.10:37003: serial PKTEST0001."
ASK = "Check that this is your phone, then type the six digits it shows now and press Enter:"
DIGITS = "123456\n"
AT = [{"address": "192.0.2.10:37003"}]

box = B.SetupBox()
src = box.src


def pairing_calls():
    return [c for c in box.calls() if c["argv"][:1] == ["pair"]]


try:
    box.fresh()
    box.phone_set(pairing=AT)
    code, text = B.child(src, "pair", 0, stdin=DIGITS)
    S.check("pairing shows the address, serial and model from mDNS before asking for the digits",
            code == 0 and FOUND in text and ASK in text and text.index(FOUND) < text.index(ASK),
            text.strip()[-300:])
    S.check("the shown line does not claim a verification the pairing does not give",
            "verified" not in text.lower() and "confirmed" not in text.lower())

    box.fresh()
    box.phone_set(pairing=AT, model="")
    code, text = B.child(src, "pair", 0, stdin=DIGITS)
    S.check("without an announced model or name the address and serial are still shown",
            code == 0 and NO_MODEL in text and ASK in text, text.strip()[-300:])

    box.fresh()
    box.phone_set(pairing=AT, model="Rogue-Phone")
    code, text = B.child(src, "pair", 0, stdin="")
    rogue = "The network lists a phone at 192.0.2.10:37003: serial PKTEST0001, model Rogue-Phone."
    S.check("a rogue device's self-announced model is shown before the question, so the person can reject it",
            code != 0 and rogue in text and ASK in text and text.index(rogue) < text.index(ASK)
            and not (box.home / ".config/pocketside/phone.json").exists(),
            text.strip()[-300:])

    box.fresh()
    box.phone_set(pairing=[{"address": "192.0.2.10:37003"}, {"address": "192.0.2.11:37004"}])
    code, text = B.child(src, "pair", 0, stdin=DIGITS)
    S.check("two pairing pages: refused with both addresses and no identity question or digits",
            code != 0 and "Devices at 192.0.2.10, 192.0.2.11" in text
            and "The network lists a phone" not in text and ASK not in text and not pairing_calls(),
            text.strip()[-300:])
finally:
    box.cleanup()
S.finish()
