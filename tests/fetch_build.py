#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""--build: phone/build.sh run here into the cache folder, its archive checked the same way as a download. The
build is a stand-in script in a made-up repository, so the real build is never run by these tests."""
import contextlib
import hashlib
import io
import json
import os
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
import fetch  # noqa: E402

VERSION = "0.2.0"
NAME = f"pocketside-phone-{VERSION}.zip"
GOOD = {"bridge.dex": b"dex\n" * 40, "LICENSE": b"licence text\n", "app-unsigned.apk": b"apk\n" * 30,
        "option-lock.dex": b"option\n"}
built = S.make_archive(box.root / "built.zip", GOOD)
zip_sha = hashlib.sha256(built.read_bytes()).hexdigest()
marks = box.root / "marks"
marks.mkdir()

STAND = """#!/bin/sh
# Stand-in for phone/build.sh: the test chooses what it does, through the environment.
OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --root) shift 2 ;;
    *) echo "usage: build.sh [--root DIR] [--out DIR]" >&2; exit 2 ;;
  esac
done
echo ran >> "$PK_BUILD_MARK"
case "$PK_BUILD_MODE" in
  fail3) echo "a tool is missing" >&2; exit 3 ;;
  nofile) exit 0 ;;
  slow) sleep 300 & sleep 300; exit 0 ;;
  *) cp "$PK_BUILD_ZIP" "$OUT/ZIPNAME" ;;
esac
"""


def make_repo(name, sha):
    root = box.root / name
    stand = STAND.replace("ZIPNAME", NAME)
    (root / "phone").mkdir(parents=True)
    rel = {"version": VERSION, "file": NAME, "url": "https://192.0.2.20/x.zip", "sha256": sha,
           "bytes": len(built.read_bytes())}
    (root / "phone" / "release.json").write_text(json.dumps(rel))
    script = root / "phone" / "build.sh"
    script.write_text(stand)
    os.chmod(script, 0o755)
    return root


def set_mode(mode):
    os.environ["PK_BUILD_MODE"] = mode
    os.environ["PK_BUILD_ZIP"] = str(built)
    os.environ["PK_BUILD_MARK"] = str(marks / "runs")


def runs():
    p = marks / "runs"
    return len(p.read_text().split()) if p.exists() else 0


set_mode("ok")

# the build's archive is checked against the released sha256 and unpacked the same way as a download
root = make_repo("repo-ok", zip_sha)
data, cache = box.root / "d-ok", box.root / "c-ok"
folder = fetch.build("setup", root, data, cache)
S.check("build: the archive is made, checked and unpacked into the version's folder",
        folder == data / "phone" / VERSION and (folder / "bridge.dex").read_bytes() == GOOD["bridge.dex"])
S.check("build: the folder's SHA256SUMS is the one the archive holds",
        (folder / "SHA256SUMS").read_bytes() == zipfile.ZipFile(built).read("SHA256SUMS"))
S.check("build: the archive is removed from the cache afterwards", not (cache / "build" / NAME).exists())
S.check("build: the cache folder is private", (os.stat(cache / "build").st_mode & 0o777) == 0o700)
S.check("build: the build ran once", runs() == 1, runs())
again = fetch.build("update", root, data, cache)
S.check("build: the same version again uses the copy", again == folder and runs() == 2, runs())

# no sha256 in the release yet: the build is not compared, and the archive is checked by unpacking
root = make_repo("repo-nosha", "")
folder = fetch.build("setup", root, box.root / "d-nosha", box.root / "c-nosha")
S.check("build without a released sha256: built and unpacked, nothing to compare with",
        (folder / "bridge.dex").read_bytes() == GOOD["bridge.dex"])

# the built archive differs from the released one
root = make_repo("repo-differs", "f" * 64)
try:
    fetch.build("setup", root, box.root / "d-diff", box.root / "c-diff")
    S.check("build differs from the release: refused", False)
except fetch.Refused as e:
    S.check("build differs from the release: refused in its sentence", e.text == fetch.BUILD_DIFFERS)
S.check("build differs from the release: nothing unpacked", not (box.root / "d-diff" / "phone" / VERSION).exists())

# the build exits with an error
set_mode("fail3")
root = make_repo("repo-fail", zip_sha)
try:
    fetch.build("setup", root, box.root / "d-fail", box.root / "c-fail")
    S.check("build exit 3: refused", False)
except fetch.Refused as e:
    S.check("build exit 3: refused, with the exit code in the sentence",
            e.text == fetch.BUILD_FAILED.format("exit 3"), e.text[:60])

# the build exits without the archive
set_mode("nofile")
root = make_repo("repo-nofile", zip_sha)
try:
    fetch.build("setup", root, box.root / "d-nofile", box.root / "c-nofile")
    S.check("build without an archive: refused", False)
except fetch.Refused as e:
    S.check("build without an archive: refused in its sentence", e.text == fetch.BUILD_NO_FILE)

# the build takes too long: stopped at the limit, lowered here for the test
set_mode("slow")
old = fetch.BUILD_LIMIT
fetch.BUILD_LIMIT = 2
root = make_repo("repo-slow", zip_sha)
try:
    fetch.build("setup", root, box.root / "d-slow", box.root / "c-slow")
    S.check("build too slow: stopped", False)
except fetch.Refused as e:
    S.check("build too slow: stopped in the sentence for it", e.text == fetch.BUILD_FAILED.format(
        "it took too long"), e.text[:60])
fetch.BUILD_LIMIT = old

# not asked for: the build is not run at all
set_mode("ok")
before = runs()
root = make_repo("repo-auto", zip_sha)
try:
    fetch.build("auto", root, box.root / "d-auto", box.root / "c-auto")
    S.check("build for 'auto': refused", False)
except fetch.Refused as e:
    S.check("build for 'auto': refused, and no build was run", e.text == fetch.NOT_ASKED and runs() == before)

# the command line: the reason is needed, and --build selects the build
S.check("command: no reason is a usage error", fetch.main([]) == 2)
S.check("command: an unknown reason is a usage error", fetch.main(["auto"]) == 2)

# the build script and its folder are ours: a script or folder other people can write is not run
root = make_repo("repo-ours", zip_sha)
script = root / "phone" / "build.sh"
before = runs()
for label, mode_path, mode in (("script group-writable", script, 0o775), ("phone folder group-writable",
                                root / "phone", 0o775), ("plugin folder writable by others", root, 0o757)):
    os.chmod(mode_path, mode)
    try:
        fetch.build("setup", root, box.root / "d-own", box.root / "c-own")
        S.check(f"script ours: {label} is not run", False)
    except fetch.Refused as e:
        S.check(f"script ours: {label} is not run, and the sentence says why",
                e.text == fetch.BUILD_NOT_OURS and runs() == before, e.text[:40])
    os.chmod(mode_path, 0o755)
os.chmod(script, 0o755)
script.unlink()
os.symlink(box.root / "built.zip", script)
try:
    fetch.build("setup", root, box.root / "d-own", box.root / "c-own")
    S.check("script ours: a link in place of the script is not run", False)
except fetch.Refused as e:
    S.check("script ours: a link in place of the script is not run", e.text == fetch.BUILD_NOT_OURS and runs() == before)
script.unlink()
(root / "phone" / "build.sh").write_text("#!/bin/sh\nexit 0\n")
os.chmod(script, 0o755)

# the command: a build with no released sha256 says it is not compared; a released one says nothing of the kind
unreleased = make_repo("repo-main-nosha", "")
err = io.StringIO()
with contextlib.redirect_stderr(err):
    code = fetch.main(["setup", "--build"], unreleased, box.root / "d-main1", box.root / "c-main1")
S.check("command: an unreleased build says it is not compared with a release", code == 0
        and fetch.BUILD_NOT_COMPARED in err.getvalue(), err.getvalue()[:60])
released = make_repo("repo-main-sha", zip_sha)
err = io.StringIO()
with contextlib.redirect_stderr(err):
    code = fetch.main(["setup", "--build"], released, box.root / "d-main2", box.root / "c-main2")
S.check("command: a released build is compared and says nothing of it", code == 0
        and fetch.BUILD_NOT_COMPARED not in err.getvalue(), err.getvalue()[:60])

S.finish()
