#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's folder and the bridge: facts, the lock, files sent and checked by hash, their modes, a copy that
arrives changed, no space, names that are refused, the bridge started and stopped, a process of another name that
is never ended, and the bridge's certificate."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
src = box.root / "src"
src.mkdir()
dex = src / "bridge.dex"
dex.write_bytes(b"dex bytes for the stand\n" * 50)
files = box.stand / "files"
p = phone.Phone(S.SERIAL, home)
p.connect()

f = p.facts()
S.check("facts: the Android version, SDK level, model, maker and patch come from the phone",
        f == {"serial": S.SERIAL, "android": "17", "sdk": 37, "model": "Example-One", "maker": "Example",
              "patch": "2026-12-01"}, f)

S.check("lock: the phone's own lock is not read from its window dump, which names no such field", not hasattr(p, "is_unlocked"))

p.make_folder()
S.check("folder: made on the phone, private to its shell", files.is_dir() and (os.stat(files).st_mode & 0o777) == 0o700,
        oct(os.stat(files).st_mode & 0o777))

want = hashlib.sha256(dex.read_bytes()).hexdigest()
got = p.send(dex, "bridge.dex")
S.check("send: the file is on the phone with the hash this computer sent", got == want and
        hashlib.sha256((files / "bridge.dex").read_bytes()).hexdigest() == want)
S.check("send: the file is private (mode 600) unless asked otherwise", p.mode_of("bridge.dex") == "600",
        p.mode_of("bridge.dex"))
opt = src / "option-lock.dex"
opt.write_bytes(b"option bytes\n")
p.send(opt, "option-lock.dex", mode="400")
S.check("send: an option's file is set to 400", p.mode_of("option-lock.dex") == "400", p.mode_of("option-lock.dex"))
p.send(opt, "option-lock.dex", mode="400")
S.check("send: the same file sent again is still there, with the same hash",
        hashlib.sha256((files / "option-lock.dex").read_bytes()).hexdigest() == hashlib.sha256(opt.read_bytes()).hexdigest())
S.check("send: text for the bridge's settings", p.send_text("config", "host=192.0.2.10\nport=47561\n") ==
        hashlib.sha256(b"host=192.0.2.10\nport=47561\n").hexdigest() and
        (files / "config").read_text() == "host=192.0.2.10\nport=47561\n")

good_on_phone = hashlib.sha256((files / "bridge.dex").read_bytes()).hexdigest()
box.stand_phone(mode="corrupt")
try:
    p.send(dex, "bridge.dex")
    S.check("corrupt copy: refused", False)
except phone.Refused as e:
    S.check("corrupt copy: refused in a sentence", e.code == "copy_check" and "not the one" in e.text, e.code)
S.check("corrupt copy: the copy never replaced the file on the phone",
        hashlib.sha256((files / "bridge.dex").read_bytes()).hexdigest() == good_on_phone)
box.stand_phone(mode="")

box.stand_phone(free_bytes=10)
try:
    p.send(dex, "bridge.dex")
    S.check("no space: refused", False)
except phone.Refused as e:
    S.check("no space: refused with the sentence for it", e.code == "copy" and "no room" in e.text, e.text[:50])
box.stand_phone(free_bytes=10**9)

calls_before_names = len(box.calls())
for bad_name, bad_mode in (("../escape", "600"), ("bridge.dex", "777"), ("", "600")):
    try:
        p.send(dex, bad_name, mode=bad_mode)
        S.check(f"names: {bad_name!r} with mode {bad_mode} is refused", False)
    except ValueError:
        pass
S.check("names: names and modes that are refused never reach the phone",
        len(box.calls()) == calls_before_names, len(box.calls()) - calls_before_names)

# ---------- the bridge
S.check("bridge: not running before it is started", p.bridge_running() is False)
p.start_bridge()
S.check("bridge: started, and running", p.bridge_running() is True)
S.check("bridge: stopped, and not running afterwards", p.stop_bridge() is True and p.bridge_running() is False)

# a process of another name, named in the pid file, is never ended
other = subprocess.Popen(["sleep", "60"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
(files / "pid").write_text(str(other.pid))
S.check("stop: a process of another name is not ended", p.stop_bridge() is True and other.poll() is None)
other.kill()
other.wait()

# the name only as a later argument: not the bridge, and never ended
imp = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)", "pocketside-bridge"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
(files / "pid").write_text(str(imp.pid))
S.check("stop: a process with the name only as a later argument is not the bridge, and is not ended",
        p.bridge_running() is False and p.stop_bridge() is True and imp.poll() is None)
imp.kill()
imp.wait()

# the right first argument, but a start time other than the one recorded when the bridge was started
twin = subprocess.Popen(["pocketside-bridge", "-I", "-c", "import time; time.sleep(60)"], executable=sys.executable,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
(files / "pid").write_text(str(twin.pid))
(files / "started").write_text("0\n")
S.check("stop: a process whose start time is not the recorded one is not the bridge, and is not ended",
        p.bridge_running() is False and p.stop_bridge() is True and twin.poll() is None)
twin.kill()
twin.wait()
other.kill()
other.wait()
(files / "pid").unlink()

# no program to start it: refused in a sentence
link = box.phonebin / "app_process"
link.unlink()
try:
    p.start_bridge()
    S.check("bridge down: refused", False)
except phone.Refused as e:
    S.check("bridge down: refused in a sentence", e.code == "bridge_down" and "setup" in e.text, e.code)
os.symlink(S.STAND, link)

# the bridge's certificate: made on the phone, and only the certificate comes back
cert, key = S.make_cert(box.root, "bridge")
(box.stand / "bridge-cert.pem").write_text(cert.read_text())
S.check("keys: the certificate made on the phone comes back as PEM text",
        p.bridge_keys().startswith("-----BEGIN CERTIFICATE-----") and "PRIVATE" not in p.bridge_keys())
(box.stand / "bridge-cert.pem").unlink()
try:
    p.bridge_keys()
    S.check("keys: no certificate from the phone is refused", False)
except phone.Refused as e:
    S.check("keys: no certificate from the phone is refused in a sentence", e.code == "keys")

p.close()
# a text sent under a name that is not plain is refused before anything reaches the phone
before_calls = len(box.calls())
for bad_name in ("../x.txt", "sub/x.txt", ""):
    try:
        p.send_text(bad_name, "text\n")
        S.check(f"send_text: {bad_name!r} is refused", False)
    except ValueError:
        pass
S.check("send_text: names that are not plain are refused before anything is sent",
        len(box.calls()) == before_calls)

# the phone's folder: a connection lost while it is made is its own refusal
lost = phone.Phone(S.SERIAL, home)
lost.address = S.ADDRESS
lost.sh = lambda *a, **k: (None, "")
try:
    lost.make_folder()
    S.check("folder: a connection lost while it is made is refused in its own sentence", False)
except phone.Refused as e:
    S.check("folder: a connection lost while it is made is refused in its own sentence",
            e.code == "phone_gone" and e.text == phone.PHONE_GONE, e.text[:50])

S.finish()
