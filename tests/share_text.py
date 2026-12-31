# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Text and links from the phone's Share menu, with the switches `clipboard` and `links` each on or off. A text is
copied by itself only while `clipboard` is on, at most once in 10 s; a link opens by itself only while `links` is on,
only when it is an https address with a plain name, and at most once in 30 s. Anything else waits for the user's answer,
and nothing is written to the clipboard or opened by the arrival of a text. The alerts part and the app are stand-ins."""
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "_files_fake"))
import _rec  # noqa: E402



def offer(b, app, kind, text):
    """One text or link shared: the app offers it and the test waits until the computer has answered it."""
    before = len(app.answers)
    data = text.encode()
    app.items = [({"name": "shared.txt", "mime": "text/plain", "size": len(data)}, data)]
    app.offer(secrets.token_hex(16), kind, 1)
    L.until(15, lambda: len(app.answers) >= before + 1)
    time.sleep(0.3)


def waiting(b):
    s = b.state() or {}
    return [(x["kind"], x["name"]) for x in s.get("ask", [])]


def opened(b):
    return [c["args"] for c in b.calls("omarchy-launch-browser")]


def box(options):
    b = P.box(stand_ins={}, options=options)
    import os
    os.environ["FAKE_DIR"] = str(b.fake_dir)
    return b


# 1. clipboard on, links on
b = box(("clipboard", "links"))
try:
    ph = P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    L.until(5, lambda: (b.fake_dir / "watch.ready").exists())
    offer(b, app, "text", "made-up text one")
    got = L.until(10, lambda: (_rec.read_clip("regular") or (b"",))[0].startswith(b"made-up text one"))
    L.check("clipboard on: a text shared here is copied by itself", bool(got))
    calls = b.calls("wl-copy")
    L.check("clipboard on: the copy takes the text on standard input, never as an argument",
            calls and not any("made-up" in " ".join(c["args"]) for c in calls), [c["args"] for c in calls])
    offer(b, app, "text", "made-up text two")
    L.check("clipboard on: a second text within 10 s is not copied by itself, it waits",
            ("text", "made-up text two") in waiting(b) and (_rec.read_clip("regular") or (b"",))[0]
            .startswith(b"made-up text one"), waiting(b))
    offer(b, app, "text", "https://example.test/made-up-page")
    L.until(10, lambda: opened(b))
    L.check("links on: an https address with a plain name opens by itself, as its one argument",
            opened(b) == [["https://example.test/made-up-page"]], opened(b))
    offer(b, app, "text", "https://example.test/second")
    L.check("links on: a second address within 30 s waits, it is not opened (its card names the site)",
            ("link", "example.test") in waiting(b) and len(opened(b)) == 1, (waiting(b), opened(b)))
    L.check("the addresses and texts are not in the log", "made-up" not in b.log() and "example.test" not in b.log())
finally:
    b.close()

# 2. clipboard off, links on: a text waits, and only the user's Copy writes it; a link that is not https waits
b = box(("links",))
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    offer(b, app, "text", "made-up text three")
    L.check("clipboard off: a text waits and nothing is written to the clipboard",
            ("text", "made-up text three") in waiting(b) and b.calls("wl-copy") == [], (waiting(b), b.calls("wl-copy")))
    n = (b.state() or {}).get("ask", [{}])[0].get("n", 0)
    ok, _ = b.command(["ask", "copy", str(n)])
    got = L.until(10, lambda: (_rec.read_clip("regular") or (b"",))[0].startswith(b"made-up text three"))
    L.check("clipboard off: the user's Copy writes the text, from standard input", bool(ok and got))
    for text in ("javascript:alert(1)", "file:///etc/hosts", "https://example.test/\nx"):
        offer(b, app, "text", text)
    L.check("links on: javascript:, file: and a line break in an address are never opened, they wait as text",
            [k for k, _ in waiting(b)].count("text") == 3 and opened(b) == [], (waiting(b), opened(b)))
finally:
    b.close()

# 3. links off: a link waits, and only the user's Open opens it
b = box(())
try:
    P.connect(b)
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    offer(b, app, "text", "https://example.test/held-link")
    L.check("links off: an address waits and is not opened", ("link", "example.test") in waiting(b)
            and opened(b) == [], (waiting(b), opened(b)))
    n = (b.state() or {}).get("ask", [{}])[0].get("n", 0)
    ok, _ = b.command(["ask", "open", str(n)])
    L.until(10, lambda: opened(b))
    L.check("links off: the user's Open opens it, as its one argument", bool(ok) and opened(b)
            == [["https://example.test/held-link"]], opened(b))
finally:
    b.close()
L.finish()
