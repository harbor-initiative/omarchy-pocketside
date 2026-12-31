#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Phone-controlled text in pop-ups is escaped once: a shared text with markup, & and :// copies and its Copied
pop-up reaches the shell escaped instead of being refused, and the phone's name in an alert's own pop-up and in
alerting.say cannot form markup or a shell code word."""
import asyncio
import json
import re
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_app as A  # noqa: E402
import _files_phone as P  # noqa: E402

BAD = re.compile(r"[<>]|&[#a-zA-Z0-9]+;?|://")
BUS = str(HERE / "_alerts_bus.py")


def rows(b, name):
    p = b.fake_dir / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


b = P.box(stand_ins={"bus": BUS}, options=("clipboard",))
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    text = "made-up <b>bold</b> & https://example.test/page"
    data = text.encode()
    app.items = [({"name": "shared.txt", "mime": "text/plain", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "text", 1)
    row = L.until(15, lambda: next((r for r in rows(b, "notify.log") if "Copied:" in r["body"]), None))
    L.check("a shared text with markup, & and :// is copied and its Copied pop-up is shown, not refused",
            bool(row) and rows(b, "notify.refused") == [], (row, rows(b, "notify.refused")))
    body = row["body"] if row else ""
    L.check("the Copied pop-up body has no markup, & entity or link", not BAD.search(body), body)
    L.check("the Copied pop-up keeps the words in escaped form",
            "\u2039b\u203abold\u2039/b\u203a" in body and "\uff06" in body and ":\u200b//" in body, body)
finally:
    b.close()

sys.path.insert(0, str(L.SERVICE))
import common  # noqa: E402
import alerts  # noqa: E402
import alerting  # noqa: E402

common.PHONE["name"] = "<i>Phone</i> & https://phone.test code"
model = alerts.Alerts(None, locked=False)
card = model.popup("p", "<b>body</b> & pin://", [])
L.check("an alert part's pop-up escapes the phone's name as well as its body",
        not BAD.search(card["headline"]) and not BAD.search(card["body"])
        and not alerts.SHELL_WORDS.search(card["headline"]) and not alerts.SHELL_WORDS.search(card["body"]),
        (card["headline"], card["body"]))


class FakeParts:
    def open_command(self, alert, seen):
        return None


class FakeSvc:
    def __init__(self):
        self.parts = FakeParts()

    def locked(self):
        return False

    def option(self, name):
        return False


class FakePopups:
    def __init__(self):
        self.shown = None

    def show(self, d):
        self.shown = d


async def say_case():
    part = alerting.Part(FakeSvc())
    part.popups = FakePopups()
    part.say("<b>a code & x://</b>")
    return part.popups.shown


said = asyncio.run(say_case())
L.check("alerting.say escapes its headline and body (phone name included)",
        bool(said) and not BAD.search(said["headline"]) and not BAD.search(said["body"])
        and not alerts.SHELL_WORDS.search(said["headline"]) and not alerts.SHELL_WORDS.search(said["body"]),
        said and (said["headline"], said["body"]))
L.finish()
