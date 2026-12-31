#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""adb, as setup runs it: Pocketside's own server (port 5041, its own HOME, no mDNS auto connect), arguments as a
list, a time limit for every call, and the odd answers of the real tools: an error with exit 0, a device that is
offline or unauthorized, a hang, a very long answer, CRLF and control characters."""
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
S.check("adb: the stand-in is the one found first on the PATH", shutil.which("adb") == str(box.bin / "adb"))
p = phone.Phone(S.SERIAL, home)

ok = p.connect(S.ADDRESS) == S.ADDRESS
S.check("adb: connects to the address it is given", ok)
calls = box.calls()
S.check("adb: every call used the own server port 5041", calls and all(c["port"] == "5041" for c in calls))
S.check("adb: every call had its own HOME, the config folder's adb folder",
        all(c["home"] == str(home) for c in calls), calls[0]["home"] if calls else None)
S.check("adb: no automatic mDNS connection", all(c["mdns"] == "0" for c in calls))
S.check("adb: the arguments went as a list of words", any(c["argv"] == ["connect", S.ADDRESS] for c in calls))
S.check("adb: the key is made in the own HOME, not in the person's home",
        (home / ".android/adbkey.pub").exists() and not (box.home / ".android").exists())
S.check("adb: the own folder is private", (os.stat(home).st_mode & 0o777) == 0o700)

# the phone's own answer: CRLF, then control characters, both cleaned
box.stand_phone(mode="crlf")
S.check("crlf: the facts are read from an answer with CRLF line ends",
        p.facts()["model"] == "Example-One" and p.facts()["sdk"] == 37, p.facts())
box.stand_phone(mode="ctrl")
code, text = p.sh(["getprop ro.product.model"])
S.check("ctrl: the phone's answer is data: control characters are removed before it is shown",
        code == 0 and "\x1b" not in phone.clean(text) and "Example-One" in phone.clean(text))

# an error with exit 0 is still an error
box.stand_phone(mode="exit0err")
p.close()
try:
    phone.Phone(S.SERIAL, home).connect(S.ADDRESS)
    S.check("exit 0 with an error in the text: not taken as connected", False)
except phone.Refused as e:
    S.check("exit 0 with an error in the text: not taken as connected", e.code == "not_reached")

# a device that is offline, unauthorized
box.stand_phone(mode="offline")
q = phone.Phone(S.SERIAL, home)
try:
    q.connect(S.ADDRESS)
    S.check("offline: refused", False)
except phone.Refused as e:
    S.check("offline: refused in a sentence", e.code == "offline" and "offline" in e.text, e.code)
S.check("offline: the connection is dropped again", q.address is None)
box.stand_phone(mode="unauthorized")
try:
    phone.Phone(S.SERIAL, home).connect(S.ADDRESS)
    S.check("unauthorized: refused", False)
except phone.Refused as e:
    S.check("unauthorized: refused, with its own sentence", e.code == "unauthorized")
box.stand_phone(mode="")

# a hang ends at the time limit, and the process group with it
box.stand_phone(mode="hang")
h = phone.Phone(S.SERIAL, home)
t0 = time.monotonic()
res = h._adb(["devices"], timeout=2)
took = time.monotonic() - t0
S.check("hang: the call ends at its time limit", res.status == "timeout" and took < 8, f"{took:.1f} s")
box.stand_phone(mode="")

# a very long answer is stopped, not held in memory
box.stand_phone(mode="")
p.connect(S.ADDRESS)
box.stand_phone(mode="long")
t0 = time.monotonic()
code, text = p.sh(["echo never"], timeout=20)
took = time.monotonic() - t0
S.check("long: a five-megabyte answer is stopped early, with no exit code", code is None and took < 15 and len(text) <= phone.OUTPUT_LIMIT,
        f"{took:.1f} s, {len(text)} bytes kept")
box.stand_phone(mode="")
S.check("long: the next call still works", p.sh(["echo ok"])[0] == 0)

# the phone's shell reports its own end with a random marker: an answer that ends before it has no exit code
box.stand_phone(mode="offline")
code, _ = p.sh(["echo cut"])
S.check("a cut answer: no exit code is made up", code is None)
box.stand_phone(mode="")
p.close()
S.check("close: the own server is ended, and the phone disconnected", box.calls()[-1]["argv"] == ["kill-server"]
        and any(c["argv"][:1] == ["disconnect"] for c in box.calls()))
S.check("close: no call went to another server port", all(c["port"] == "5041" for c in box.calls()))

# the adb folder is the config's adb folder and no other
try:
    phone.Phone(S.SERIAL, box.home / "elsewhere")
    S.check("home: another folder is refused", False)
except ValueError as e:
    S.check("home: another folder is refused, and the person's folder is not touched",
            "adb folder" in str(e) and not (box.home / "elsewhere").exists())

# an answer that ends without its own line break still reads as finished, with its exit code
x = phone.Phone(S.SERIAL, home)
x.connect(S.ADDRESS)
code, text = x.sh(["printf abc"])
S.check("answer: no line break at the end is still read as finished, with the text", code == 0 and text == "abc",
        (code, text))
code, text = x.sh(["sh -c 'exit 10'"])
S.check("answer: the exit code is read in full (two digits)", code == 10, code)
x.close()

# the phone's own shell gets only text that encodes as UTF-8
try:
    phone.sh_quote("bad \udcff text")
    S.check("words: text that is not UTF-8 is refused before the phone sees it", False)
except ValueError:
    S.check("words: text that is not UTF-8 is refused before the phone sees it", True)

# our own adb server is ended when a run starts
box.reset()
box.stand_phone()
with phone.Phone(S.SERIAL, home):
    pass
S.check("server: our own adb server is ended at the start and at the end",
        sum(1 for c in box.calls() if c["argv"] == ["kill-server"]) >= 2,
        [c["argv"] for c in box.calls()][:6])

# a reply with an error in it counts as a failure even when the tool exits 0
S.check("reply: an error with exit 0 counts as a failure, and a clean reply does not",
        phone.Phone(S.SERIAL, home)._failed(phone.Res("ok", 0, "adb: error: device offline\n")) is True
        and phone.Phone(S.SERIAL, home)._failed(phone.Res("ok", 0, "Success\n")) is False)

# the phone's serial is the text record whose key is exactly serial: a key that only begins with it does not count
S.check("announcement: a key that only starts with serial is not the serial",
        phone._serial_of("adb-PKTEST0001-abcdef", '"serialx=OTHER"') != "OTHER")

# a copy is checked again after it is moved into place: a phone whose copy hashes differently is refused
local = box.root / "copy-check.txt"
local.write_text("payload\n")
p = phone.Phone(S.SERIAL, home)
p.connect(S.ADDRESS)
real_must = p._must


def wrong_in_place(lines, timeout=15):
    if lines[0].startswith("sha256sum ") and ".new" not in lines[0] and "copy-check.txt" in lines[0]:
        return 0, "0" * 64 + "  copy-check.txt\n"
    return real_must(lines, timeout)


p._must = wrong_in_place
try:
    p.send(local, "copy-check.txt")
    refused = None
except phone.Refused as e:
    refused = e.code
finally:
    p._must = real_must
S.check("send: a copy whose hash is wrong after the move is refused", refused == "copy_check", refused)

S.finish()
