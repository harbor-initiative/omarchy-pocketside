#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Setup's own functions, checked without a phone: a missing release file is "not released" and a damaged one is
"damaged"; --build works without the file; an app kept from an earlier run is used only when this computer's key signed
it; the key file is private from its first byte; a step that fails with an OS error says one sentence; the install line
names packages only; the start command does not turn Tailscale on; the Tailscale answer must be exactly on; a download a
killed run left behind is removed before the next one."""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
sys.path[0:0] = [str(REPO / "setup"), str(REPO / "service")]
import common  # noqa: E402
import fetch  # noqa: E402
import setup as SU  # noqa: E402
import sign  # noqa: E402
from placed import Refused  # noqa: E402

PART = "0.2.0"


def release_error(root, **kw):
    try:
        fetch.release(root, **kw)
    except Refused as e:
        return e.text
    return None


def apk(folder, name, key_folder):
    """An unsigned archive with two entries, signed with the key in key_folder: the path of the signed file."""
    folder.mkdir(parents=True, exist_ok=True)
    unsigned = folder / "unsigned.apk"
    with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_STORED) as z:
        z.writestr("AndroidManifest.xml", b"manifest " * 8)
        z.writestr("classes.dex", b"dex\n035\0" + name.encode() * 8)
    out = folder / "signed.apk"
    with contextlib.redirect_stdout(io.StringIO()):
        sign.cmd_sign(key_folder, unsigned, out)
    return out


try:
    # the release file: missing is "not released"; damaged is "damaged"; --build names its archive without the file
    root = box.root / "rel"
    (root / "phone").mkdir(parents=True)
    S.check("no release file: the sentence says it is not released", release_error(root) == fetch.NOT_RELEASED,
            release_error(root))
    (root / "phone" / "release.json").write_text("{ not json")
    S.check("a release file that does not parse: the sentence says it is damaged",
            release_error(root) == fetch.RELEASE_BAD, release_error(root))
    (root / "service").mkdir()
    (root / "service" / "version.py").write_text('VERSION = "0.2.0"\n')
    (root / "phone" / "release.json").unlink()
    rel = fetch.release(root, build=True)
    S.check("--build without the release file: the archive is named from this copy's version, with no sum",
            rel["version"] == PART and rel["file"] == f"pocketside-phone-{PART}.zip" and rel["sha256"] == "",
            rel)

    # the app kept from an earlier run: used only when this computer's key signed it
    with contextlib.redirect_stdout(io.StringIO()):
        sign.make_key(common.CONFIG / "sign")
        sign.make_key(box.root / "other")
    ours = apk(box.root / "ours", "one", common.CONFIG / "sign")
    theirs = apk(box.root / "theirs", "two", box.root / "other")
    target = box.root / "data" / "phone" / PART
    target.mkdir(parents=True)
    (target / "app.apk").write_bytes(theirs.read_bytes())
    S.check("a kept app signed with another key is not used", SU._kept_app(target) is None)
    (target / "app.apk").write_bytes(ours.read_bytes())
    S.check("a kept app signed with this computer's key is used", SU._kept_app(target) == ours.read_bytes())

    # a rerun of phone_part uses a kept app only when this computer's key signed it; otherwise it signs again
    source = box.root / "part-source"
    source.mkdir()
    (source / "bridge.dex").write_bytes(b"dex stand\n")
    (source / "LICENSE").write_bytes(b"licence\n")
    with zipfile.ZipFile(source / "app-unsigned.apk", "w", zipfile.ZIP_STORED) as z:
        z.writestr("AndroidManifest.xml", b"<manifest/>")
    sums = [hashlib.sha256((source / name).read_bytes()).hexdigest() + "  " + name
            for name in ("bridge.dex", "LICENSE")]
    (source / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    rel = {"version": PART, "file": f"pocketside-phone-{PART}.zip", "url": "", "sha256": "", "bytes": 0}
    target2 = common.DATA / "phone" / PART
    target2.mkdir(parents=True)
    for name in ("bridge.dex", "LICENSE", "SHA256SUMS"):
        (target2 / name).write_bytes((source / name).read_bytes())
    (target2 / "app.apk").write_bytes(theirs.read_bytes())
    S.check("the kept phone part is verified, with its old-key app", fetch.verified(target2, rel))

    class Captured:
        def __init__(self):
            self.files = None

        def place_tree(self, path, files):
            self.files = files

    c = SU.Ctx(False, lambda text: None, False)
    c.rec = Captured()
    real_release, real_fetch = fetch.release, fetch.fetch
    fetch.release = lambda root, build=False: rel
    fetch.fetch = lambda reason, root=None, data_dir=None, cache=None: source
    try:
        got = SU.phone_part(c)
    finally:
        fetch.release, fetch.fetch = real_release, real_fetch
    ok = got == target2 and c.rec.files is not None
    if ok:
        signed = box.root / "resigned.apk"
        signed.write_bytes(c.rec.files["app.apk"])
        ok = SU.phone.apk_cert_sha(signed) == SU.phone.own_cert_sha()
    S.check("a rerun whose kept app has another key signs the app again", ok, c.rec.files is not None)

    # an app of ours on the phone is replaced only when it is older than this version
    S.check("the app is replaced only when an older one is on the phone",
            SU.app_plan(200, 200) == "keep" and SU.app_plan(199, 200) == "replace" and SU.app_plan(201, 200) == "keep",
            [SU.app_plan(200, 200), SU.app_plan(199, 200), SU.app_plan(201, 200)])

    # the key file of setup is private from its first byte
    seen = []
    real = SU._openssl

    def openssl(args):
        if args[0] == "genpkey":
            return b"KEY\n"
        seen.append(stat.S_IMODE(os.stat(SU.WORK / f"key-{os.getpid()}.pem").st_mode))
        return b"CERT\n"

    SU._openssl = openssl
    try:
        SU.make_pair("/CN=test", 1)
    finally:
        SU._openssl = real
    S.check("the key file is written with mode 0600", seen == [0o600], seen)

    # an existing TLS key that others can read is made private before use, and left as it was otherwise
    tls = box.root / "tls"
    tls.mkdir()
    key_path, cert_path = tls / "computer.key", tls / "computer.crt"
    key_path.write_bytes(b"key bytes\n")
    cert_path.write_bytes(b"cert bytes\n")
    os.chmod(key_path, 0o644)
    SU.ensure_pair(None, key_path, cert_path, "/CN=test", 1)
    S.check("an existing TLS key with an open mode is made 0600",
            stat.S_IMODE(key_path.stat().st_mode) == 0o600 and key_path.read_bytes() == b"key bytes\n")

    # the own adb key is made 0600 before and after an adb call
    adb_home = common.CONFIG / "adb"
    (adb_home / ".android").mkdir(parents=True)
    adb_key = adb_home / ".android" / "adbkey"
    adb_key.write_text("private adb key\n")
    os.chmod(adb_key, 0o644)
    SU.phone.Phone("PKTEST0001", adb_home)._adb(["kill-server"])
    S.check("an existing own adb key with an open mode is made 0600",
            stat.S_IMODE(adb_key.stat().st_mode) == 0o600)

    # a step that fails with an OS error: one sentence for the step, then the run ends
    def broken(c):
        raise OSError("disk")

    steps = SU.STEPS
    SU.STEPS = (("computer", "Computer", broken),)
    lines = []
    try:
        code = SU.run(step="computer", say=lines.append)
    finally:
        SU.STEPS = steps
    S.check("a step that fails with an OS error says one sentence and ends the run",
            code == "failed" and lines == ["Computer: " + SU.STEP_BROKE], (code, lines))

    def broken_value(c):
        raise ValueError("damaged certificate")

    SU.STEPS = (("computer", "Computer", broken_value),)
    lines = []
    try:
        code = SU.run(step="computer", say=lines.append)
    finally:
        SU.STEPS = steps
    S.check("a step that fails with a bad value says one sentence and ends the run",
            code == "failed" and lines == ["Computer: " + SU.STEP_BROKE], (code, lines))

    # the install line: packages only, one list, no systemctl
    programs = [p for p, _ in common.TOOLS]
    S.check("one list of programs, with no systemctl", "systemctl" not in programs and "tailscale" in programs,
            programs)
    line = common.install_line([("adb", "android-tools"), ("tailscale", "tailscale"), ("adb", "android-tools")])
    S.check("the install line is the omarchy form with each package once",
            line == "omarchy pkg add android-tools tailscale", line)
    entry_text = (REPO / "service" / "pocketside").read_text()
    S.check("the entry script names no other install command", "pacman" not in entry_text and "PACKAGES" not in entry_text)

    # the start command: it says what to run, and runs no tailscale up
    loader = importlib.machinery.SourceFileLoader("pocketside_entry", str(REPO / "service" / "pocketside"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    entry = importlib.util.module_from_spec(spec)
    loader.exec_module(entry)
    ran = []
    real_out, real_ip = common.out, common.tailscale_ip
    common.out = lambda *a, **k: (ran.append(a), (True, ""))[1]
    common.tailscale_ip = lambda: None
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            status = entry.start()
    finally:
        common.out, common.tailscale_ip = real_out, real_ip
    S.check("start with Tailscale off: no tailscale up is run, and the sentence says what to run",
            not any(a[:2] == ("tailscale", "up") for a in ran) and status == 1
            and "Turn it on with: tailscale up" in out.getvalue(), (ran, out.getvalue()))

    # the Tailscale answer is compared exactly
    class Answer:
        def __init__(self, text):
            self.text = text

        def sh(self, lines, timeout=15):
            return 0, self.text

    S.check("an adb message is not an answer of on",
            SU.tailscale_on_phone(Answer("Operation not permitted\n")) is False
            and SU.tailscale_on_phone(Answer("connected to 192.0.2.10:5555\n")) is False)
    S.check("the answer on is on, and off is not", SU.tailscale_on_phone(Answer("on\n")) is True
            and SU.tailscale_on_phone(Answer("off\n")) is False)

    # a download that a killed run left behind goes before the next one
    cache = box.root / "cache"
    (cache / "download").mkdir(parents=True)
    (cache / "download" / "old.zip").write_bytes(b"part of a download")
    root2 = box.root / "rel2"
    (root2 / "phone").mkdir(parents=True)
    (root2 / "phone" / "release.json").write_text(json.dumps({
        "version": PART, "file": f"pocketside-phone-{PART}.zip", "url": "https://192.0.2.1/x.zip",
        "sha256": "a" * 64, "bytes": 10}))
    real_download = fetch.download

    def stopped(*a, **k):
        raise Refused("stopped here")

    fetch.download = stopped
    try:
        fetch.fetch("setup", root2, box.root / "data2", cache)
    except Refused:
        pass
    finally:
        fetch.download = real_download
    S.check("a download left by a killed run is removed before the next one starts",
            not (cache / "download" / "old.zip").exists())
finally:
    box.cleanup()
S.finish()
