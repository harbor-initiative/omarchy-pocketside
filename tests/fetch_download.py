#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The download of the phone part, against a local https server on loopback with a made-up certificate that the test
trusts through SSL_CERT_FILE: https only, a redirect only to https, size and sha256 checked while reading, a broken
download leaves nothing, nothing fetched unless setup or update was started, and a release that is not released yet
says how to build it."""
import hashlib
import json
import os
import errno
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import fetch  # noqa: E402
import own  # noqa: E402
import placed  # noqa: E402

cert, _key = S.make_cert(box.root, "fetch")
os.environ["SSL_CERT_FILE"] = str(cert)           # the made-up certificate is the only one this test trusts

GOOD = {"bridge.dex": b"dex\n" * 40, "LICENSE": b"licence text\n", "app-unsigned.apk": b"apk\n" * 30,
        "option-lock.dex": b"option\n"}
archive = S.make_archive(box.root / "pkg.zip", GOOD).read_bytes()
want_sha = hashlib.sha256(archive).hexdigest()
hits = {"ok": 0}


def answer(body, status=200, headers=None):
    def handler(h):
        hdr = {"Content-Length": str(len(body))}
        hdr.update(headers or {})
        h.send_answer(status, hdr, body)
    return handler


def ok_route(h):
    hits["ok"] += 1
    h.send_answer(200, {"Content-Length": str(len(archive))}, archive)


def short_route(h):
    h.send_response(200)
    h.send_header("Content-Length", str(len(archive)))
    h.end_headers()
    h.wfile.write(archive[: len(archive) // 2])
    h.wfile.flush()
    h.close_connection = True


def grow_route(h):
    h.send_answer(200, {}, archive + b"more than the release says")


def wrong_route(h):
    h.send_answer(200, {"Content-Length": str(len(archive))}, b"x" * len(archive))


plain = None


def redirect_http(h):
    h.send_answer(302, {"Location": plain.base + "/pkg.zip", "Content-Length": "0"}, b"")


def redirect_https(h):
    h.send_answer(302, {"Location": server.base + "/pkg.zip", "Content-Length": "0"}, b"")


server = S.Server({"/pkg.zip": ok_route, "/short.zip": short_route, "/grow.zip": grow_route,
                   "/wrong.zip": wrong_route, "/redir-http": redirect_http, "/redir-https": redirect_https,
                   "/declared-big.zip": answer(archive + b"0123456789", headers={})}, cert, _key)
plain = S.Server({"/pkg.zip": ok_route})

VERSION = "0.1.1"


def release_for(url, sha=want_sha, size=len(archive)):
    return {"version": VERSION, "file": f"pocketside-phone-{VERSION}.zip", "url": url, "sha256": sha,
            "bytes": size}


def make_root(name, rel):
    root = box.root / name
    (root / "phone").mkdir(parents=True, exist_ok=True)
    (root / "phone" / "release.json").write_text(json.dumps(rel))
    return root


def fresh(name):
    d = box.root / name
    return d / "data", d / "cache"


def leftovers(cache):
    dl = cache / "download"
    return sorted(p.name for p in dl.iterdir()) if dl.exists() else []


# the good path: https, checked, unpacked, the archive removed afterwards
rel = release_for(server.base + "/pkg.zip")
root = make_root("root-good", rel)
data, cache = fresh("good")
folder = fetch.fetch("setup", root, data, cache)
S.check("https: the phone part is fetched, checked and unpacked",
        folder == data / "phone" / VERSION and (folder / "bridge.dex").read_bytes() == GOOD["bridge.dex"])
S.check("https: the one download was made", hits["ok"] == 1, hits["ok"])
S.check("https: the archive is removed from the cache afterwards", leftovers(cache) == [], leftovers(cache))
S.check("https: the cache folder is private", (os.stat(cache / "download").st_mode & 0o777) == 0o700)
again = fetch.fetch("update", root, data, cache)
S.check("https: a second fetch of the same version uses the copy and downloads nothing",
        again == folder and hits["ok"] == 1, hits["ok"])

# reasons: only setup or update, started by the person
rel = release_for(server.base + "/pkg.zip")
root = make_root("root-reason", rel)
data, cache = fresh("reason")
try:
    fetch.fetch("auto", root, data, cache)
    S.check("reason: 'auto' is refused", False)
except fetch.Refused as e:
    S.check("reason: 'auto' is refused, nothing fetched", e.text == fetch.NOT_ASKED and hits["ok"] == 1, e.text)

# not https: refused before any connection
try:
    fetch.download("http://127.0.0.1:9/pkg.zip", len(archive), want_sha, cache)
    S.check("not https: refused", False)
except fetch.Refused as e:
    S.check("not https: refused in a sentence before any connection", e.text == fetch.NOT_HTTPS)
S.check("not https: nothing in the cache", leftovers(cache) == [])

# a redirect to a plain address is stopped before it is followed
data, cache = fresh("redir-http")
before_plain = hits["ok"]
try:
    fetch.download(server.base + "/redir-http", len(archive), want_sha, cache)
    S.check("redirect to http: stopped", False)
except fetch.Refused as e:
    S.check("redirect to http: stopped with the sentence for it", e.text == fetch.REDIRECTED, e.text[:50])
S.check("redirect to http: the plain address was never contacted", hits["ok"] == before_plain, hits["ok"])
S.check("redirect to http: nothing left in the cache", leftovers(cache) == [], leftovers(cache))

# a redirect to https is followed
data, cache = fresh("redir-https")
path = fetch.download(server.base + "/redir-https", len(archive), want_sha, cache)
S.check("redirect to https: followed, and the archive is checked",
        path.read_bytes() == archive and (os.stat(path).st_mode & 0o777) == 0o600)
path.unlink()

# size: declared bigger than the release, bigger while read, short, and a changed file of the same size
for route, label, want_text in (("/declared-big.zip", "declared bigger", fetch.TOO_BIG),
                                ("/grow.zip", "bigger while read", fetch.TOO_BIG),
                                ("/wrong.zip", "same size, other content", fetch.WRONG_FILE),
                                ("/short.zip", "cut short", fetch.DOWNLOAD)):
    data, cache = fresh(f"size-{route.strip('/').replace('.', '-')}")
    try:
        fetch.download(server.base + route, len(archive), want_sha, cache)
        S.check(f"{label}: refused", False)
    except fetch.Refused as e:
        S.check(f"{label}: refused in its own sentence", e.text == want_text, e.text[:50])
    S.check(f"{label}: nothing left in the cache", leftovers(cache) == [], leftovers(cache))

# the release's own sha256 is the one checked: a different one is refused
data, cache = fresh("sha-release")
try:
    fetch.download(server.base + "/pkg.zip", len(archive), "f" * 64, cache)
    S.check("sha256 from the release: a different one refused", False)
except fetch.Refused as e:
    S.check("sha256 from the release: a different one refused", e.text == fetch.WRONG_FILE)
S.check("sha256 from the release: nothing left", leftovers(cache) == [])

# nothing listening there
s = socket.socket()
s.bind(("127.0.0.1", 0))
closed = s.getsockname()[1]
s.close()
data, cache = fresh("closed")
try:
    fetch.download(f"https://127.0.0.1:{closed}/pkg.zip", len(archive), want_sha, cache)
    S.check("no server: refused", False)
except fetch.Refused as e:
    S.check("no server: refused in the download sentence", e.text == fetch.DOWNLOAD)
S.check("no server: nothing left", leftovers(cache) == [])

# a certificate that is not trusted is refused: verification is on
empty = box.root / "no-cas.pem"
empty.write_text("")
os.environ["SSL_CERT_FILE"] = str(empty)
data, cache = fresh("untrusted")
try:
    fetch.download(server.base + "/pkg.zip", len(archive), want_sha, cache)
    S.check("untrusted certificate: refused", False)
except fetch.Refused as e:
    S.check("untrusted certificate: refused in the download sentence", e.text == fetch.DOWNLOAD)
os.environ["SSL_CERT_FILE"] = str(cert)

# a release that has no sha256 yet
rel = release_for(server.base + "/pkg.zip", sha="")
root = make_root("root-unreleased", rel)
data, cache = fresh("unreleased")
before = hits["ok"]
try:
    fetch.fetch("setup", root, data, cache)
    S.check("not released: refused", False)
except fetch.Refused as e:
    S.check("not released: says how to build it", e.text == fetch.NOT_RELEASED and "pocketside setup --build" in e.text)
S.check("not released: nothing fetched", hits["ok"] == before and not data.exists())

# damaged release files
for label, body in (("not json", "{"), ("bad version", json.dumps({**release_for("https://x/y"), "version": "one"})),
                    ("other file name", json.dumps({**release_for("https://x/y"), "file": "other.zip"})),
                    ("no bytes", json.dumps({**release_for("https://x/y"), "bytes": 0})),
                    ("bad sha", json.dumps({**release_for("https://x/y"), "sha256": "ZZ"}))):
    root = box.root / f"bad-{label.replace(' ', '-')}"
    (root / "phone").mkdir(parents=True)
    (root / "phone" / "release.json").write_text(body)
    try:
        fetch.release(root)
        S.check(f"release file {label}: refused", False)
    except fetch.Refused as e:
        S.check(f"release file {label}: refused in its sentence", e.text == fetch.RELEASE_BAD)

S.check("release: the good file is read", fetch.release(make_root("good-rel", release_for("https://x/y")))["version"] == VERSION)

# the one class of refusal: fetch's is placed's
S.check("refusal: fetch and placed share one class of refusal", fetch.Refused is placed.Refused)

# a release's size above 64 MB is refused; 64 MB is the most
big = {"small": 64 << 20, "over": (64 << 20) + 1}
try:
    fetch.release(make_root("big-rel", release_for("https://x/y", size=big["over"])))
    S.check("release: an archive bigger than 64 MB is refused", False)
except fetch.Refused as e:
    S.check("release: an archive bigger than 64 MB is refused in its sentence", e.text == fetch.RELEASE_BAD)
S.check("release: 64 MB is the most an archive may be",
        fetch.release(make_root("max-rel", release_for("https://x/y", size=big["small"])))["bytes"] == big["small"])

# slow servers: a complete body that arrives after the deadline is used; an incomplete one is given up at the
# first chunk after the deadline (a trickle is not allowed to run on); a stall stops after READ_TIMEOUT


def late_route(h):
    time.sleep(1.0)
    h.send_answer(200, {"Content-Length": str(len(archive))}, archive)


def drip_route(h):
    try:
        h.send_response(200)
        h.send_header("Content-Length", str(len(archive)))
        h.end_headers()
        h.wfile.write(archive[:10])
        h.wfile.flush()
        time.sleep(1.0)
        h.wfile.write(archive[10:20])
        h.wfile.flush()
        time.sleep(1.0)
        h.wfile.write(archive[20:])
        h.wfile.flush()
    except OSError:
        pass
    h.close_connection = True


def stall_route(h):
    try:
        h.send_response(200)
        h.send_header("Content-Length", str(len(archive)))
        h.end_headers()
        h.wfile.write(archive[:10])
        h.wfile.flush()
        time.sleep(3.0)
    except OSError:
        pass
    h.close_connection = True


slow = S.Server({"/late.zip": late_route, "/drip.zip": drip_route, "/stall.zip": stall_route}, cert, _key)
old_deadline, old_timeout = fetch.DEADLINE, fetch.READ_TIMEOUT
try:
    fetch.DEADLINE = 0.5
    fetch.READ_TIMEOUT = 5
    data, cache = fresh("late")
    path = fetch.download(slow.base + "/late.zip", len(archive), want_sha, cache)
    S.check("late: a complete body that comes after the deadline is used", path.read_bytes() == archive)
    data, cache = fresh("drip")
    t0 = time.monotonic()
    try:
        fetch.download(slow.base + "/drip.zip", len(archive), want_sha, cache)
        S.check("drip: an incomplete body past the deadline is given up", False)
    except fetch.Refused as e:
        S.check("drip: an incomplete body past the deadline is given up in its sentence",
                e.text == fetch.DOWNLOAD and time.monotonic() - t0 < 2.5, f"{e.text[:40]} {time.monotonic() - t0:.1f}s")
    S.check("drip: nothing left behind", leftovers(cache) == [], leftovers(cache))
    fetch.READ_TIMEOUT = 0.5
    data, cache = fresh("stall")
    t0 = time.monotonic()
    try:
        fetch.download(slow.base + "/stall.zip", len(archive), want_sha, cache)
        S.check("stall: a body that stops is given up", False)
    except fetch.Refused as e:
        S.check("stall: a body that stops is given up after READ_TIMEOUT, in its sentence",
                e.text == fetch.DOWNLOAD and time.monotonic() - t0 < 2.5, f"{time.monotonic() - t0:.1f}s")
finally:
    fetch.DEADLINE, fetch.READ_TIMEOUT = old_deadline, old_timeout
slow.close()

# a full disk while the archive is written is the disk sentence; any other OS error is the download sentence
real_fsync = os.fsync
for code, want_text, label in ((errno.ENOSPC, own.NO_ROOM, "no room"), (errno.EIO, fetch.DOWNLOAD, "I/O error")):
    def failing(fd, code=code):
        raise OSError(code, os.strerror(code))
    os.fsync = failing
    data, cache = fresh(f"full-{code}")
    try:
        fetch.download(server.base + "/pkg.zip", len(archive), want_sha, cache)
        S.check(f"disk {label}: refused", False)
    except fetch.Refused as e:
        S.check(f"disk {label}: refused in its own sentence", e.text == want_text, e.text[:50])
    finally:
        os.fsync = real_fsync
    S.check(f"disk {label}: nothing left behind", leftovers(cache) == [], leftovers(cache))

server.close()
plain.close()
S.finish()
