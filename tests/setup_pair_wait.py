#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Pairing waits for the phone's page: a late page is found; after a wrong code the next page is waited for, three
codes in all; a page that never comes stops after the wait with one sentence; --auto never waits; once
paired, the run says so and asks for nothing. The look and the wait times are the ones the pairing module keeps."""
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

ASK = "Check that this is your phone, then type the six digits it shows now and press Enter:"
WRONG = "That code was not right, or it has run out."
LAST = "That code was not right three times, so setup stops here."
WAITING = "Waiting for your phone to show its code again"
NOT_SHOWING = "Your phone isn't showing its pairing code on this network."
ALREADY = "Your phone is paired already."
AT = [{"address": "192.0.2.10:37003"}]

box = B.SetupBox()
src = Path(box.src)


def pairs():
    return [c for c in box.calls() if c["argv"][:1] == ["pair"]]


def paired_file():
    return (box.home / ".config/pocketside/phone.json").exists()


def timed(fn):
    t = time.monotonic()
    out = fn()
    return out, time.monotonic() - t


pair_source = (src / "setup" / "pair.py").read_text()
S.check("the page is looked for every 2 seconds, for 5 minutes, and three codes are asked in all",
        re.search(r"^PAGE_LOOK = 2\b", pair_source, re.M) is not None
        and re.search(r"^PAGE_WAIT = 300\b", pair_source, re.M) is not None
        and re.search(r"^TRIES = 3\b", pair_source, re.M) is not None)

box.fresh()
box.phone_set(pairing=AT, pairing_after=2)
(code, text), _ = timed(lambda: B.child(src, "pair", 0, stdin="123456\n"))
S.check("a page that comes late is found, then the code is asked and the pairing is written",
        code == 0 and ASK in text and paired_file(), (code, text.strip()[-300:]))
before = len(pairs())
code, text = B.child(src, "pair", 0, stdin="")
S.check("paired already: the one sentence, no code asked, no digits sent",
        code == 0 and ALREADY in text and ASK not in text and len(pairs()) == before, text.strip()[-200:])

box.fresh()
box.phone_set(pairing=AT, page_moves=True)
code, text = B.child(src, "pair", 0, stdin="000001\n000002\n000003\n")
ports = [c["argv"][1].rsplit(":", 1)[1] for c in pairs()]
S.check("three wrong codes: the next page is waited for after each of the first two, then the sentence, exit 1",
        code == 1 and text.count(WRONG) == 2 and text.count(WAITING) == 2 and LAST in text and len(pairs()) == 3,
        (code, text.strip()[-300:]))
S.check("each try used the page the phone opened last", len(set(ports)) == 3, ports)

box.fresh()
box.phone_set(pairing=AT)
(code, text), took = timed(lambda: B.child(src, "pair", 0, stdin="000001\n"))
S.check("a wrong code and no new page: the wait runs out, then one sentence, exit 1",
        code == 1 and WRONG in text and WAITING in text and NOT_SHOWING in text and len(pairs()) == 1,
        (code, text.strip()[-300:]))
S.check("the wait for the new page ran for its time", took >= 2.5, round(took, 1))

box.fresh()
box.phone_set(pairing=[])
(code, text), took = timed(lambda: B.child(src, "pair", 0, stdin="123456\n"))
S.check("no page at all: the wait runs its time, then one sentence, and no question",
        code == 1 and NOT_SHOWING in text and ASK not in text and took >= 2.5, (code, text.strip()[-300:]))

os.environ["PK_TEST_PAGE_WAIT"] = "30"
box.fresh()
box.phone_set(pairing=[])
(code, text), took = timed(lambda: B.child(src, "pair", 0, auto=True))
S.check("--auto never pairs: the repair says what it runs, at once, and exit 1",
        code == 1 and "Pocketside's own repair only runs" in text and took < 20, (code, round(took, 1), text.strip()[-200:]))
os.environ.pop("PK_TEST_PAGE_WAIT", None)

box.cleanup()
S.finish()
