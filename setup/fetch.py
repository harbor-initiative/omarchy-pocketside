# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Gets the phone's archive that phone/release.json names, or builds it here, and checks it.

Nothing is fetched unless the person started setup or update: the caller says which one, and a try that the
service starts by itself is refused. A download is https only, and a redirect may only go to https. Its size and
sha256 are checked while it is read, so a broken one leaves nothing behind. The archive is unpacked only with the
names it may hold: nothing from it is written under a path it names, and links, odd names and big files are
refused. SHA256SUMS is checked last. --build makes the same archive with phone/build.sh and checks it the same way.

Usage: fetch.py setup|update [--build]
"""
import contextlib
import errno
import hashlib
import http.client
import json
import os
import re
import secrets
import signal
import ssl
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from pathlib import Path

# this folder holds placed.py, which has the sentence for a full disk and the one class of refusal
sys.path.insert(0, str(Path(__file__).resolve().parent))
from own import NO_ROOM  # noqa: E402
from placed import Refused  # noqa: E402

REASONS = ("setup", "update")
ROOT = Path(__file__).resolve().parent.parent
MAX_ARCHIVE = 64 << 20           # bytes of the archive itself
MAX_FILE = 128 << 20             # bytes of one file in it
MAX_TOTAL = 512 << 20            # bytes of all files in it together
DEADLINE = 600                   # s for one download, in all
READ_TIMEOUT = 30                # s without a byte before the download is given up
BUILD_LIMIT = 900                # s the build may run; the person started it
CHUNK = 1 << 16
VERSION = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}")
SHA = re.compile(r"[0-9a-f]{64}")
NAMES = re.compile(r"bridge\.dex|LICENSE|SHA256SUMS|app-unsigned\.apk|option-[a-z]{2,12}\.dex")
REQUIRED = ("bridge.dex", "LICENSE", "SHA256SUMS")

NOT_ASKED = "Pocketside gets its phone part only when you start setup or update."
NOT_RELEASED = ("This version's phone part is not released yet. To build it on this computer, run: "
                "pocketside setup --build")
RELEASE_BAD = "The release file phone/release.json is damaged. Get the release again, then run this again."
NOT_HTTPS = "The download address is not secure (https), so nothing was downloaded."
REDIRECTED = "The download was sent to an address that is not secure (https), so it was stopped."
DOWNLOAD = "Couldn't download Pocketside's phone part. Check your connection, then run this again."
TOO_BIG = "The download is bigger than the release says, so it was thrown away. Run this again."
WRONG_FILE = "The download is not the file the release names, so it was thrown away. Run this again."
NOT_ZIP = "The phone part is not a zip archive, so it was not used. Get the release again."
ODD_ENTRY = "The archive has a file Pocketside does not expect, so it was not used."
MISSING = "The archive is missing a file it must hold, so it was not used. Get the release again."
SUMS_BAD = "The archive's checksums do not match its files, so it was not used."
DAMAGED_COPY = ("The copy of this version's phone part on this computer is damaged. Move the folder phone/{} in "
                "Pocketside's data folder away, then run this again.")
BUILD_FAILED = "Building the phone part failed ({}). Fix what the build names, then run setup --build again."
BUILD_DIFFERS = ("The archive built here is not the released file, so it was not used. Build the released version "
                 "or take the release.")
BUILD_NO_FILE = "The build did not make the archive. Run setup --build again after fixing what it names."
BUILD_NOT_OURS = ("The phone part's build script, or the folder it is in, can be changed by other people, so it was "
                  "not run. Make them yours only, then run this again.")
BUILD_NOT_COMPARED = ("This archive was built on this computer and is not compared with a release, because this "
                      "version has no released checksum yet. It was used as built.")
UNPACK_FAILED = "Couldn't unpack Pocketside's phone part. Check this computer's disk and folder permissions, then run this again."
STOPPED = "Pocketside's phone part could not be set up because of a disk error. Run this again."


def _common():
    """The service's common module, found beside this folder."""
    service = str(Path(__file__).resolve().parent.parent / "service")
    if service not in sys.path:
        sys.path.insert(0, service)
    import common
    return common


def _defaults():
    c = _common()
    return c.DATA, c.CACHE


def release(root, build=False):
    """phone/release.json, checked: version, archive name, https address, sha256 (empty = not released), bytes. A file
    that is not there means not released; --build makes the archive without it, from the version of this copy."""
    try:
        text = (Path(root) / "phone" / "release.json").read_text()
    except FileNotFoundError:
        if build:
            return _copy_release(root)
        raise Refused(NOT_RELEASED) from None
    except OSError:
        raise Refused(RELEASE_BAD) from None
    try:
        data = json.loads(text)
    except ValueError:
        raise Refused(RELEASE_BAD) from None
    ok = (isinstance(data, dict) and isinstance(data.get("version"), str) and VERSION.fullmatch(data["version"])
          and data.get("file") == f"pocketside-phone-{data['version']}.zip"
          and isinstance(data.get("url"), str) and isinstance(data.get("sha256"), str)
          and (data["sha256"] == "" or SHA.fullmatch(data["sha256"]))
          and type(data.get("bytes")) is int and 0 < data["bytes"] <= MAX_ARCHIVE)
    if not ok:
        raise Refused(RELEASE_BAD)
    return data


def _disk_text(error, fallback):
    """The sentence for an OS error: no room when the disk is full, else the fallback."""
    return NO_ROOM if getattr(error, "errno", None) in (errno.ENOSPC, errno.EDQUOT) else fallback


def _https(url):
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and bool(parts.netloc)


class _KeepToHttps(urllib.request.HTTPRedirectHandler):
    """A redirect may go on only to an https address; anything else stops the download."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _https(urllib.parse.urljoin(req.full_url, newurl)):
            raise Refused(REDIRECTED)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, want_bytes, want_sha, cache):
    """The archive at `url`, written under `cache` as it is read: size and sha256 checked at the end. Returns the
    path. A broken download is removed, and nothing is left behind."""
    if not _https(url):
        raise Refused(NOT_HTTPS)
    folder = Path(cache) / "download"
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    path = folder / f"{secrets.token_hex(8)}.zip"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    ok = False
    try:
        opener = urllib.request.build_opener(_KeepToHttps, urllib.request.HTTPSHandler(
            context=ssl.create_default_context()))
        req = urllib.request.Request(url, headers={"User-Agent": "pocketside-setup"})
        started, got = time.monotonic(), 0
        digest = hashlib.sha256()
        with opener.open(req, timeout=READ_TIMEOUT) as resp, os.fdopen(fd, "wb") as out:
            fd = None
            if not _https(resp.geturl()):
                raise Refused(REDIRECTED)
            declared = resp.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > want_bytes:
                raise Refused(TOO_BIG)
            # read until the body holds the size the release names; each read waits at most READ_TIMEOUT. Only a
            # body that is still incomplete after DEADLINE is given up: a complete one is used however late it came
            while got < want_bytes:
                chunk = resp.read1(min(CHUNK, want_bytes - got + 1))   # what has arrived, however little
                if not chunk:
                    break
                got += len(chunk)
                if got > want_bytes:
                    raise Refused(TOO_BIG)
                if got < want_bytes and time.monotonic() - started > DEADLINE:
                    raise Refused(DOWNLOAD)
                digest.update(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        if got < want_bytes:
            raise Refused(DOWNLOAD)                 # cut short on the way: the connection, not the file
        if got != want_bytes or digest.hexdigest() != want_sha:
            raise Refused(WRONG_FILE)
        ok = True
        return path
    except (urllib.error.URLError, http.client.HTTPException, ValueError):
        raise Refused(DOWNLOAD) from None
    except OSError as e:
        raise Refused(_disk_text(e, DOWNLOAD)) from None
    finally:
        if fd is not None:
            os.close(fd)
        if not ok:
            with contextlib.suppress(OSError):
                path.unlink()


def _read_limited(zf, info, dest):
    """Copy one entry to dest, never more than MAX_FILE of data. The size the header declares is not the limit:
    the data is counted, and SHA256SUMS decides whether it is right."""
    got = 0
    try:
        with zf.open(info) as src, open(dest, "xb") as out:
            while True:
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                got += len(chunk)
                if got > MAX_FILE:
                    raise Refused(ODD_ENTRY)
                out.write(chunk)
    except (zipfile.BadZipFile, zlib.error):
        raise Refused(ODD_ENTRY) from None
    return got


def unpack(archive, rel, data_dir):
    """Unpack the archive into data_dir/phone/<version>, after every check. Returns that folder."""
    try:
        return _unpack(archive, rel, data_dir)
    except OSError as e:
        raise Refused(_disk_text(e, UNPACK_FAILED)) from None


def _remove_tmp(tmp):
    """Remove the folder of an unpack that did not finish: only the files this run wrote are in it."""
    with contextlib.suppress(OSError):
        if stat.S_ISDIR(os.lstat(tmp).st_mode):
            for entry in tmp.iterdir():
                with contextlib.suppress(OSError):
                    entry.unlink()
            tmp.rmdir()


def _unpack(archive, rel, data_dir):
    version = rel["version"]
    target = Path(data_dir) / "phone" / version
    if target.exists():
        if verified(target, rel):
            return target
        raise Refused(DAMAGED_COPY.format(version))
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp = parent / f".{version}.{secrets.token_hex(6)}.tmp"
    tmp.mkdir(mode=0o700)
    try:
        try:
            zf = zipfile.ZipFile(archive)
        except zipfile.BadZipFile:
            raise Refused(NOT_ZIP) from None
        with zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(set(names)) != len(names) or any(not NAMES.fullmatch(n) for n in names):
                raise Refused(ODD_ENTRY)
            for i in infos:
                if i.is_dir() or stat.S_ISLNK(i.external_attr >> 16) or i.flag_bits & 0x1:
                    raise Refused(ODD_ENTRY)
            if any(n not in names for n in REQUIRED):
                raise Refused(MISSING)
            total = 0
            for i in infos:
                total += _read_limited(zf, i, tmp / i.filename)
                if total > MAX_TOTAL:
                    raise Refused(ODD_ENTRY)
        if not _sums_match(tmp):
            raise Refused(SUMS_BAD)
        if not os.path.lexists(target):
            try:
                os.rename(tmp, target)
                return target
            except OSError as e:
                if e.errno not in (errno.EEXIST, errno.ENOTEMPTY, errno.EISDIR):
                    raise
        # another run put this version in place while this one was unpacking: its copy is used when it checks out
        if verified(target, rel):
            return target
        raise Refused(DAMAGED_COPY.format(version))
    finally:
        _remove_tmp(tmp)


def _sums_match(folder):
    """SHA256SUMS lists every other file of the folder, with its hash, and nothing else."""
    try:
        lines = (folder / "SHA256SUMS").read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    listed = {}
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or not SHA.fullmatch(parts[0]) or not NAMES.fullmatch(parts[1]):
            return False
        listed[parts[1]] = parts[0]
    others = {p.name for p in folder.iterdir() if p.name not in ("SHA256SUMS", "app.apk")}   # app.apk is made here, signed
    if set(listed) != others:
        return False
    return all(_sha_file(folder / name) == digest for name, digest in listed.items())


def verified(folder, rel):
    """True when an unpacked folder holds the files its SHA256SUMS names, and the folder's own name is the version."""
    folder = Path(folder)
    return folder.name == rel["version"] and folder.is_dir() and _sums_match(folder)


def _copy_release(root):
    """What --build names its archive as when phone/release.json is not there: this copy's version, no sum to check."""
    try:
        text = (Path(root) / "service" / "version.py").read_text()
    except OSError:
        raise Refused(RELEASE_BAD) from None
    found = re.search(r'^VERSION = "([0-9.]+)"$', text, re.M)
    if not found or not VERSION.fullmatch(found.group(1)):
        raise Refused(RELEASE_BAD)
    v = found.group(1)
    return {"version": v, "file": f"pocketside-phone-{v}.zip", "url": "", "sha256": "", "bytes": 0}


def fetch(reason, root=None, data_dir=None, cache=None):
    """The unpacked phone part for the version in phone/release.json, downloaded and checked. `reason` is setup or
    update: the person started it."""
    if reason not in REASONS:
        raise Refused(NOT_ASKED)
    dd, cc = _defaults()
    root = Path(root) if root is not None else ROOT
    data_dir, cache = Path(data_dir or dd), Path(cache or cc)
    rel = release(root)
    if not rel["sha256"]:
        raise Refused(NOT_RELEASED)
    if (data_dir / "phone" / rel["version"]).exists():
        return unpack(None, rel, data_dir)
    with contextlib.suppress(OSError):          # a download that a killed run left behind (one setup runs at a time)
        for old in (cache / "download").iterdir():
            old.unlink()
    archive = download(rel["url"], rel["bytes"], rel["sha256"], cache)
    try:
        return unpack(archive, rel, data_dir)
    finally:
        with contextlib.suppress(OSError):
            archive.unlink()


def _script_ours(root):
    """The plugin folder, its phone folder and build.sh are ours (this user's) and not writable by other people."""
    try:
        for path, is_dir in ((root, True), (root / "phone", True), (root / "phone" / "build.sh", False)):
            st = os.lstat(path)
            kind_ok = stat.S_ISDIR(st.st_mode) if is_dir else stat.S_ISREG(st.st_mode)
            if not kind_ok or st.st_uid != os.getuid() or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                return False
    except OSError:
        return False
    return True


def build(reason, root=None, data_dir=None, cache=None):
    """The same result as fetch, from phone/build.sh run here into the cache folder."""
    if reason not in REASONS:
        raise Refused(NOT_ASKED)
    dd, cc = _defaults()
    root = Path(root) if root is not None else ROOT
    data_dir, cache = Path(data_dir or dd), Path(cache or cc)
    rel = release(root, build=True)
    if not _script_ours(root):
        raise Refused(BUILD_NOT_OURS)
    out = cache / "build"
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    archive = out / rel["file"]
    with contextlib.suppress(OSError):
        archive.unlink()
    try:
        # its own process group, so a time limit ends everything the build started; its messages go to the terminal
        proc = subprocess.Popen([str(root / "phone" / "build.sh"), "--root", str(root), "--out", str(out)],
                                stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise Refused(BUILD_FAILED.format("it could not start")) from None
    try:
        code = proc.wait(timeout=BUILD_LIMIT)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise Refused(BUILD_FAILED.format("it took too long")) from None
    if code != 0:
        raise Refused(BUILD_FAILED.format(f"exit {code}"))
    if not archive.is_file():
        raise Refused(BUILD_NO_FILE)
    if rel["sha256"] and _sha_file(archive) != rel["sha256"]:
        raise Refused(BUILD_DIFFERS)
    try:
        return unpack(archive, rel, data_dir)
    finally:
        with contextlib.suppress(OSError):
            archive.unlink()


def main(argv, root=None, data_dir=None, cache=None):
    args = [a for a in argv if a != "--build"]
    if len(args) != 1 or args[0] not in REASONS:
        print("Usage: fetch.py setup|update [--build]", file=sys.stderr)
        return 2
    here = Path(root) if root is not None else ROOT
    try:
        if "--build" in argv:
            folder = build(args[0], here, data_dir, cache)
            if not release(here, build=True)["sha256"]:
                print(BUILD_NOT_COMPARED, file=sys.stderr)
        else:
            folder = fetch(args[0], here, data_dir, cache)
    except Refused as e:
        print(e.text, file=sys.stderr)
        return 1
    except OSError as e:
        print(_disk_text(e, STOPPED), file=sys.stderr)
        return 1
    print(f"ready: {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
