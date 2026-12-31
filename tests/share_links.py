# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Links from the phone: with the links switch on, five an hour open by themselves and the rest wait for a click, the
person being told once; a locked computer opens nothing from the phone; a waiting link's card names the site,
so a lookalike host shows as its punycode and not as it is written. The browser is a recorder."""
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(L.HERE / "_files_limits.py")


def offer(app, text):
    before = len([a for a in app.answers if a is not None])
    data = text.encode()
    app.items = [({"name": "shared.txt", "mime": "text/plain", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), "text", 1)
    L.until(15, lambda: len([a for a in app.answers if a is not None]) >= before + 1)
    time.sleep(0.3)


def opened(b):
    return [c["args"] for c in b.calls("omarchy-launch-browser")]


def waiting(b):
    return [(x["kind"], x["name"]) for x in (b.state() or {}).get("ask", [])]


def said(b, sentence):
    notes = b.fake_dir / "notify.log"
    return notes.read_text().count(sentence) if notes.exists() else 0


SAID = "More links from your phone wait for a click."

# five open by themselves in the hour; the sixth and the seventh wait, and the person is told once
b = P.box(options=("links",), env={"PK_LIMITS": '{"OPEN_GAP": 0}'}, stand_ins={"share": LIMITS})
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    for i in range(7):
        offer(app, f"https://example.test/page-{i}")
    L.until(10, lambda: len(opened(b)) >= 5)
    time.sleep(0.5)
    L.check("links on: five an hour open by themselves", len(opened(b)) == 5, opened(b))
    L.check("links on: the sixth and seventh wait for a click, and the person is told once",
            [k for k, _ in waiting(b)].count("link") == 2 and said(b, SAID) == 1,
            (waiting(b), said(b, SAID)))
finally:
    b.close()

# locked, an https link is not opened (and waits); the card names the site, the lookalike as punycode
b = P.box(options=("links",), env={"PK_LIMITS": '{"OPEN_GAP": 0}'}, stand_ins={"share": LIMITS}, locked="yes")
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    offer(app, "https://example.test/while-locked")
    time.sleep(1.0)
    L.check("locked: an https link from the phone is not opened", opened(b) == [], opened(b))
    L.check("locked: the link waits, and its name is not in the state while locked",
            waiting(b) == [("link", None)], waiting(b))
finally:
    b.close()

b = P.box(options=(), stand_ins={"share": LIMITS})
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    offer(app, "https://\u0430pple.example/login")               # Cyrillic a in the host
    L.until(5, lambda: waiting(b))
    names = [n for _, n in waiting(b)]
    L.check("a link's card names the site, a lookalike host as its punycode",
            names and names[0].startswith("xn--") and "\u0430" not in names[0], names)
finally:
    b.close()
L.finish()
