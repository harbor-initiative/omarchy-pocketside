# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The limits of a share that waits, with small caps set through the test's own constants: the held bytes are what
arrive, not the size announced; the held count is exact; a full list refuses the new share and pushes nothing out;
what a crash leaves in the held folder is gone at the next start; the same item of the same share is not kept twice;
the hour's texts are capped."""
import json
import secrets
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402
import _files_app as A  # noqa: E402

LIMITS = str(L.HERE / "_files_limits.py")


def box(files=None, share=None, **kw):
    env = {"PK_LIMITS": json.dumps(files or {})}
    stand = {"files": LIMITS}
    if share:
        stand["share"] = LIMITS
        env["PK_LIMITS"] = json.dumps(share)
    return P.box(stand_ins=stand, env=env, **kw)


def answers(app):
    """The computer's answers to the items, in order (the stand-in also records a line it got no answer on: None)."""
    return [a for a in app.answers if a is not None]


def share(app, kind, items, sid=None):
    """Offers items as one share and waits until the computer has answered each of them (or the share was refused)."""
    sid = sid or secrets.token_hex(16)
    before = len(answers(app))
    app.items = items
    app.offer(sid, kind, len(items))
    L.until(15, lambda: len(answers(app)) >= before + len(items))
    time.sleep(0.3)
    return sid


def item(name, body, announced=None, mime="application/octet-stream"):
    """A file whose announced size may differ from what it really is."""
    return ({"name": name, "mime": mime, "size": len(body) if announced is None else announced}, body)


def held(b):
    folder = b.dir / "cache" / "pocketside" / "held"
    return sorted(p for p in folder.glob("*.held")) if folder.exists() else []


# the cap counts what arrives; an announced size that has no room is refused early
b = box(files={"HELD_BYTES": 10000})
try:
    app = A.App(b).dial()
    L.check("the alerts app is up for the service", bool(b.wait_state(lambda s: s["phone"]["app"], 8)))
    share(app, "files", [item("a.bin", b"a" * 4000, announced=0), item("b.bin", b"b" * 4000, announced=0),
                         item("c.bin", b"c" * 4000, announced=0)])
    sizes = [e["size"] for e in (b.state() or {}).get("ask", [])]
    L.check("held bytes: what arrives is counted, so the third item is refused with limit",
            answers(app)[-1] == {"ok": False, "error": "limit"} and sizes == [4000, 4000] and len(held(b)) == 2,
            (answers(app), sizes))
    share(app, "files", [item("d.bin", b"d" * 1000, announced=9000)])
    L.check("a size announced with no room is refused early, as before",
            answers(app)[-1] == {"ok": False, "error": "limit"}, answers(app)[-1:])
finally:
    b.close()

# the held count is exact: two held files, a third is refused
b = box(files={"HELD_FILES": 2})
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    share(app, "files", [item("one.bin", b"1"), item("two.bin", b"2"), item("three.bin", b"3")])
    L.check("the held count is exact: two held files are taken, the third is refused with limit",
            [a.get("ok") for a in answers(app)] == [True, True, False] and answers(app)[-1].get("error") == "limit",
            answers(app))
finally:
    b.close()

# a full list refuses the new share; a held file is never pushed out
b = box(files={"WAITING_MAX": 2})
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    share(app, "files", [item("keep.bin", b"k" * 10)])
    share(app, "text", [({"name": "t.txt", "mime": "text/plain", "size": 12}, b"made-up one")])
    share(app, "text", [({"name": "t.txt", "mime": "text/plain", "size": 12}, b"made-up two")])
    kinds = [x["kind"] for x in (b.state() or {}).get("ask", [])]
    L.check("a full list refuses the new share with limit, and nothing that waits is pushed out",
            answers(app)[-1] == {"ok": False, "error": "limit"} and kinds == ["file", "text"]
            and len(held(b)) == 1, (answers(app), kinds))
finally:
    b.close()

# after a crash, a held file that no entry names is gone at the next start, and so are all when the index is bad
b = box()
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    share(app, "files", [item("left.bin", b"left" * 100)])
    L.until(5, lambda: len(held(b)) == 1)
    b.stop()
    folder = b.dir / "cache" / "pocketside" / "held"
    (folder / f"{secrets.token_hex(16)}.held").write_bytes(b"stray, named by no entry")
    (folder / "index.json").write_text("this is not json")
    b.start()
    # the log keeps the first start's lines: the second "service started" says this start has got as far as its parts
    L.until(15, lambda: b.log().count("service started") >= 2)
    L.until(5, lambda: held(b) == [])
    L.check("held files that no entry names are gone at the next start, and so is the held file of a bad index",
            held(b) == [] and (b.state() or {}).get("ask") == [], (held(b), (b.state() or {}).get("ask")))
finally:
    b.close()

# the same item of the same share is not kept twice
b = box()
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    sid = secrets.token_hex(16)
    share(app, "text", [({"name": "t.txt", "mime": "text/plain", "size": 10}, b"made-up one")], sid=sid)
    share(app, "text", [({"name": "t.txt", "mime": "text/plain", "size": 10}, b"made-up one")], sid=sid)
    time.sleep(0.5)
    kinds = [x["kind"] for x in (b.state() or {}).get("ask", [])]
    L.check("the same item of the same share is kept once", kinds == ["text"], kinds)
finally:
    b.close()

# for files: the same file of the same share is kept once
b = box()
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    sid = secrets.token_hex(16)
    one = [({"name": "f.bin", "mime": "application/octet-stream", "size": 10}, b"made-up on")]
    share(app, "files", one, sid=sid)
    share(app, "files", one, sid=sid)
    time.sleep(0.5)
    kinds = [x["kind"] for x in (b.state() or {}).get("ask", [])]
    L.check("the same file of the same share is kept once", kinds == ["file"], kinds)
finally:
    b.close()

# no more than the hour's texts (here two, set through the share's constants)
b = box(share={"HOUR_TEXTS": 2})
try:
    app = A.App(b).dial()
    b.wait_state(lambda s: s["phone"]["app"], 8)
    for i in range(3):
        share(app, "text", [({"name": "t.txt", "mime": "text/plain", "size": 8}, f"made-{i}".encode())])
        time.sleep(0.3)
    kinds = [x["kind"] for x in (b.state() or {}).get("ask", [])]
    L.check("the hour's texts are capped: the third is refused with limit",
            kinds == ["text", "text"] and "share: refused, limit" in b.log(), (kinds, b.log()[-160:]))
finally:
    b.close()
L.finish()
