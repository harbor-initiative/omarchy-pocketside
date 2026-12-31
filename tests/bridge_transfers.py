# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The transfers of the phone program, on a computer: put (names, sizes, folders, a cut, a checksum, a repeated id),
get, photos, and the clipboard (read, set, watch, and what is never sent). The phone's files are made up, in the
test's own folder."""
import hashlib
import json
import os
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
PHOTO = os.urandom(5000)
DOC = os.urandom(3000)
HEIC = os.urandom(2000)


def put(h, data, name, to="downloads", size=None, digest=None, cut_at=None, **extra):
    """A put: the request, then the data and its checksum on the stream. Returns the answer."""
    rid, sock = h.stream("put", name=name, size=len(data) if size is None else size, to=to, **extra)
    if sock is None:
        return h.answer(rid)
    body = data if cut_at is None else data[:cut_at]
    try:
        sock.sendall(body + (hashlib.sha256(data).digest() if digest is None else digest))
        if cut_at is not None:
            sock.close()
    except OSError:
        pass
    return h.answer(rid)


def get(h, item, scope=None):
    """A get: returns (the answer, the stream's bytes)."""
    extra = {} if scope is None else {"scope": scope}
    rid, sock = h.stream("get", item=item, **extra)
    if sock is None:
        return h.answer(rid), b""
    got = h.drain(sock)
    sock.close()
    return h.answer(rid), got


def photos(h, max_items, scope=None):
    """A photos request: returns (the answer, the lines of the stream)."""
    extra = {} if scope is None else {"scope": scope}
    rid, sock = h.stream("photos", max=max_items, **extra)
    got = h.drain(sock) if sock else b""
    if sock:
        sock.close()
    return h.answer(rid), got


def json_lines(blob):
    out = []
    for line in blob.split(b"\n"):
        if line.startswith(b"{"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def files_under(folder):
    return sorted(p.name for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


def setup_phone(h):
    dl = h.phone / "Download"
    (dl / "holiday.jpg").write_bytes(PHOTO)
    (dl / "report.pdf").write_bytes(DOC)
    (h.phone / "DCIM").mkdir(exist_ok=True)
    (h.phone / "DCIM" / "trip.heic").write_bytes(HEIC)
    h.phone_file("media.json", [
        {"rowid": 1, "id": "img:1", "name": "holiday.jpg", "mime": "image/jpeg", "file": "Download/holiday.jpg",
         "when": 1000, "taken": 1000, "added": 1000},
        {"rowid": 2, "id": "doc:2", "name": "report.pdf", "mime": "application/pdf", "file": "Download/report.pdf",
         "when": 900, "taken": 900, "added": 900},
        {"rowid": 3, "id": "img:3", "name": "trip.heic", "mime": "image/heic", "file": "DCIM/trip.heic",
         "when": 800, "taken": 800, "added": 800},
    ])
    h.phone_file("lock.json", {"locked": False, "secure": True})
    return dl


def test_get(h):
    r, got = get(h, "img:1")
    L.check("get answers ok for a picture in the phone", r and r.get("ok") is True, r)
    head, _, rest = got.partition(b"\n")
    meta = json.loads(head) if head else {}
    L.check("get sends the name, size and mime first",
            meta.get("name") == "holiday.jpg" and meta.get("size") == len(PHOTO) and meta.get("mime") == "image/jpeg", meta)
    L.check("get sends the bytes, then their SHA-256",
            rest[:len(PHOTO)] == PHOTO and rest[len(PHOTO):] == hashlib.sha256(PHOTO).digest(), len(rest))

    r, got = get(h, "img:3")
    meta = json.loads(got.partition(b"\n")[0] or b"{}")
    L.check("get converts a HEIC picture to a JPEG under a .jpg name",
            r and r.get("ok") is True and meta.get("name") == "trip.jpg" and meta.get("mime") == "image/jpeg", meta)

    r, _ = get(h, "img:99")
    L.check("an item that is not in the phone is not_found", r and r.get("error") == "not_found", r)
    r, _ = get(h, "../etc/passwd")
    L.check("an item that is not an item id is bad_argument", r and r.get("error") == "bad_argument", r)
    r, _ = get(h, "img:1", scope=None)
    L.check("get takes no scope: without one the picture is answered ok", r and r.get("ok") is True, r)
    r, _ = get(h, "img:1", scope="all")
    L.check("get with a scope is bad_argument: the field is gone", r and r.get("error") == "bad_argument", r)
    rid, sock = h.stream("get", item="img:1", scope="all", extra=1)
    r = h.answer(rid)
    L.check("get with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)
    rid = "2222222222222222"
    h.send({"id": rid, "do": "get", "item": "img:1", "ticket": "XYZ"})
    r = h.answer(rid)
    L.check("a ticket that is not 32 lower hex characters is bad_argument", r and r.get("error") == "bad_argument", r)


def test_photos(h):
    r, blob = photos(h, 2, scope=None)
    lines = json_lines(blob)
    L.check("photos sends one line for each of the first max items, then the end",
            [x.get("id", x.get("end")) for x in lines] == ["img:1", "doc:2", True] and r and r.get("count") == 2,
            (lines, r))
    r, _ = photos(h, 0)
    L.check("photos with max 0 is bad_argument", r and r.get("error") == "bad_argument", r)
    r, _ = photos(h, 2, scope="all")
    L.check("photos with a scope is bad_argument: the field is gone", r and r.get("error") == "bad_argument", r)
    r, _ = photos(h, 41, scope=None)
    L.check("photos with max 41 is bad_argument", r and r.get("error") == "bad_argument", r)


def test_put(h, dl):
    r = put(h, PHOTO, "sent.jpg")
    L.check("put to downloads answers ok with the name it was given",
            r and r.get("ok") is True and r.get("name") == "sent.jpg", r)
    L.check("the file is in downloads with the bytes sent", (dl / "sent.jpg").read_bytes() == PHOTO)
    L.check("the phone was asked to list the file", "sent.jpg" in (h.phone / "indexed.txt").read_text().split("\n"))

    r = put(h, PHOTO, "bad-sum.jpg", digest=b"\0" * 32)
    L.check("a wrong checksum is refused, and no file or part is left",
            r and r.get("error") == "checksum" and not (dl / "bad-sum.jpg").exists() and not any(".part" in n for n in files_under(dl)),
            (r, files_under(dl)))

    r = put(h, PHOTO, "cut.jpg", cut_at=1000)
    L.check("a transfer cut short is refused, and no part is left",
            r and r.get("error") in ("cut", "failed") and not (dl / "cut.jpg").exists()
            and not any(".part" in n for n in files_under(dl)), (r, files_under(dl)))

    r = put(h, DOC, "../../evil.txt")
    outside = [p for p in h.phone.rglob("*") if p.is_file() and p.parent != dl and p.parent.name != "DCIM"
               and p.name not in ("media.json", "lock.json", "indexed.txt")]
    L.check("a name with folders is reduced to one name inside downloads",
            r and r.get("ok") is True and "/" not in r.get("name", "") and (dl / r["name"]).read_bytes() == DOC and not outside,
            (r, outside))

    r = put(h, DOC, "ctl\u0001.txt")
    L.check("a control character in a name becomes _", r and r.get("name") == "ctl_.txt", r)
    r = put(h, DOC, "bidi\u202e.txt")
    L.check("a right-to-left override in a name is dropped", r and r.get("name") == "bidi.txt", r)
    r = put(h, DOC, "back\\slash.txt")
    L.check("a backslash in a name becomes _", r and r.get("name") == "back_slash.txt", r)
    r = put(h, DOC, "where.pdf", to="sd")
    L.check("a folder other than downloads or kit is bad_argument", r and r.get("error") == "bad_argument", r)
    r = put(h, DOC, "neg.pdf", size=-1)
    L.check("a negative size is bad_argument", r and r.get("error") == "bad_argument", r)

    rid, sock = h.stream("put", name="extra.pdf", size=1, to="downloads", extra=True)
    r = h.answer(rid)
    L.check("put with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)
    if sock:
        sock.close()

    first, second = "1111111111111111", "1111111111111111"
    t1, t2 = secrets.token_hex(16), secrets.token_hex(16)
    h.send({"id": first, "do": "put", "name": "twice.jpg", "size": len(DOC), "to": "downloads", "ticket": t1})
    sock = h.wait(lambda: h.tickets.pop(t1, None), 5)
    if sock:
        sock.sendall(DOC + hashlib.sha256(DOC).digest())
    h.wait(lambda: h.replies.get(first), 5)
    h.send({"id": second, "do": "put", "name": "twice.jpg", "size": len(DOC), "to": "downloads", "ticket": t2})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == first) >= 2, 5)
    answers = [m for m in h.messages if m.get("re") == first]
    L.check("a put with an id it has seen is answered repeat, and the first one stays ok",
            len(answers) == 2 and answers[0].get("ok") is True and answers[1].get("error") == "repeat", answers)

    r = put(h, DOC, "kit.apk", to="kitx")
    made = list((h.bridge / "kitx").glob("*.apk")) if (h.bridge / "kitx").exists() else []
    L.check("put to an option's name answers the file, and the file is in that option's folder",
            r and r.get("ok") is True and len(made) == 1 and made[0].name == r.get("file") + ".apk"
            and made[0].read_bytes() == DOC, (r, made))
    L.check("the option's folder is not in the phone's downloads", not (dl / "kit.apk").exists())
    r = put(h, DOC, "x.apk", to="outx")
    L.check("a folder outside the program's folder is bad_argument", r and r.get("error") == "bad_argument", r)
    r = put(h, DOC, "y.apk", to="nosuch")
    L.check("a name that no loaded option has is bad_argument", r and r.get("error") == "bad_argument", r)


def test_folder_swap(h):
    """The option's folder is replaced by a link while the data stream is dialed: the put is refused and nothing is
    written outside the program's folder."""
    folder, outside = h.bridge / "kitx", h.root / "outside"
    outside.mkdir(exist_ok=True)
    if folder.exists() and not folder.is_symlink():
        shutil.rmtree(folder)
    folder.mkdir(exist_ok=True)
    gate, ticket = threading.Event(), secrets.token_hex(16)
    h.data_gate, h.data_waiting = gate, threading.Event()
    rid = secrets.token_hex(16)
    try:
        h.send({"id": rid, "do": "put", "name": "swapped.txt", "size": len(DOC), "to": "kitx", "ticket": ticket})
        L.check("the put opens its part and dials the data stream", h.data_waiting.wait(8), h.data_waiting.is_set())
        moved = h.bridge / "kitx-old"
        shutil.rmtree(moved, ignore_errors=True)
        folder.rename(moved)
        folder.symlink_to(outside)
        gate.set()
        sock = h.wait(lambda: h.tickets.pop(ticket, None), 8)
        if sock:
            sock.sendall(DOC + hashlib.sha256(DOC).digest())
        r = h.answer(rid, 8)
        L.check("a folder swapped to a link while the stream is dialed is refused, and nothing goes outside",
                r and r.get("ok") is False and not any(outside.iterdir()), (r, files_under(outside)))
    finally:
        gate.set()
        h.data_gate = None
        if folder.is_symlink():
            folder.unlink()


def test_clip(h):
    def clip_file():
        p = h.phone / "clip.json"
        return json.loads(p.read_text()) if p.exists() else None

    rid, sock = h.stream("clip", op="set", size=len(b"hello clip"))
    if sock:
        sock.sendall(b"hello clip")
    r = h.answer(rid)
    L.check("clip set answers ok and the phone's clipboard has the text", r and r.get("ok") is True
            and (clip_file() or {}).get("text") == "hello clip", (r, clip_file()))

    rid, sock = h.stream("clip", op="read")
    got = h.drain(sock) if sock else b""
    if sock:
        sock.close()
    r = h.answer(rid)
    head, _, rest = got.partition(b"\n")
    L.check("clip read sends the size, then the text, and answers ok",
            r and r.get("ok") is True and json.loads(head or b"{}") == {"size": 10} and rest == b"hello clip", (r, got))

    rid, sock = h.stream("clip", op="set", size=2)
    if sock:
        sock.sendall(b"\xff\xfe")
    r = h.answer(rid)
    L.check("clip set of text that is not UTF-8 is bad_argument", r and r.get("error") == "bad_argument", r)

    (h.phone / "clip.json").unlink()
    rid, sock = h.stream("clip", op="read")
    if sock:
        sock.close()
    r = h.answer(rid)
    L.check("clip read of an empty clipboard is empty", r and r.get("error") == "empty", r)

    h.phone_file("clip.json", {"text": "secret", "sensitive": True})
    rid, sock = h.stream("clip", op="read")
    if sock:
        sock.close()
    r = h.answer(rid)
    L.check("clip read of text the phone marks sensitive is refused", r and r.get("error") == "sensitive", r)

    h.phone_file("lock.json", {"locked": True, "secure": True})
    rid, sock = h.stream("clip", op="read")
    if sock:
        sock.close()
    r = h.answer(rid)
    L.check("clip read while locked is refused", r and r.get("error") == "locked", r)
    rid, sock = h.stream("clip", op="set", size=3)
    if sock:
        sock.close()
    r = h.answer(rid)
    L.check("clip set while locked is refused", r and r.get("error") == "locked", r)
    h.phone_file("lock.json", {"locked": False, "secure": True})

    h.phone_file("clip.json", {"text": "before", "sensitive": False})
    r = h.ask("clip", op="watch", on=True)
    L.check("clip watch on is answered ok", r and r.get("ok") is True, r)
    h.signals.clear()
    time.sleep(0.5)
    h.phone_file("clip.json", {"text": "copied on the phone", "sensitive": False})
    L.check("a copy on the phone is told to the computer as a clip signal",
            h.signal(lambda m: m.get("type") == "clip", 6) is not None, h.signals)

    h.signals.clear()
    rid, sock = h.stream("clip", op="set", size=4)
    if sock:
        sock.sendall(b"ours")
    h.answer(rid)
    time.sleep(2.0)
    L.check("the text the computer set is not told back as a change", not any(m.get("type") == "clip" for m in h.signals),
            h.signals)

    h.phone_file("clip.json", {"text": "a secret copy here", "sensitive": True})
    time.sleep(2.0)
    L.check("a copy marked sensitive is not told to the computer", not any(m.get("type") == "clip" for m in h.signals),
            h.signals)

    r = h.ask("clip", op="watch", on=False)
    L.check("clip watch off is answered ok", r and r.get("ok") is True, r)
    h.signals.clear()
    h.phone_file("clip.json", {"text": "after watch off, longer", "sensitive": False})
    time.sleep(2.0)
    L.check("after watch off a copy is not told", not any(m.get("type") == "clip" for m in h.signals), h.signals)


def test_restart(h, dl):
    """What a broken transfer left in downloads and an option's folder is cleared when the program starts again."""
    left = dl / ".pocketside-0123456789abcdef0123456789abcdef.part"
    left.write_bytes(b"cut")
    opt_dir = h.bridge / "swept"
    opt_dir.mkdir(exist_ok=True)
    left2 = opt_dir / ".pocketside-fedcba9876543210fedcba9876543210.part"
    left2.write_bytes(b"cut")
    h.kill_bridge()
    h.launch()
    L.check("the program starts again and answers", h.wait(lambda: h.first, 25) is not None)
    L.check("a leftover part in downloads is cleared at the start", not left.exists())
    L.check("a leftover part in an option's folder is cleared at the start", not left2.exists())


def main():
    h = hub.Hub().start(options=["kitx", "outx"])
    try:
        dl = setup_phone(h)
        r = h.ask("hello", options=["kitx", "outx"])
        L.check("the options for the folder tests load", r and r.get("failed") == [], r)
        test_get(h)
        test_photos(h)
        test_put(h, dl)
        test_folder_swap(h)
        test_clip(h)
        test_restart(h, dl)
    finally:
        h.close()


main()
L.finish()
