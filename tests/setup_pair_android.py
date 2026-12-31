#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Pairing with Android 14, 15 and 17, a locked phone, and the announced names that avahi gives: the serial in the name
with digits after it, and a name another phone already has, which carries ' (2)' behind it."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
src = box.src
DIGITS = "123456"
AT = {"pairing": [{"address": "192.0.2.10:37003"}]}


def fresh(**fields):
    box.fresh()
    box.phone_set(**dict(AT, **fields))


for name, fields in (("Android 14", {"sdk": 34, "android": "14"}), ("Android 15", {"sdk": 35, "android": "15"}),
                     ("Android 17", {"sdk": 37, "android": "17"})):
    fresh(**fields)
    code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
    S.check(f"{name}: paired and goes on", code == 0 and "Paired with" in text, text.strip()[-200:])
    S.check(f"{name}: the phone is recorded with its Android level",
            json.loads((box.home / ".config/pocketside/phone.json").read_text())["sdk"] == fields["sdk"])
fresh(locked=True)
code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
S.check("a locked phone: pairing is not blocked by the lock", code == 0 and "Paired with" in text,
        text.strip()[-200:])

for name, announced in (
        ("the name carries digits after the serial, and no text record", [
            {"address": S.ADDRESS, "serial": S.SERIAL, "name_suffix": "482915", "no_txt": True}]),
        ("the name is taken by another phone: ' (2)' behind it", [
            {"address": S.ADDRESS, "serial": S.SERIAL, "name_taken": True}])):
    fresh(announced=announced)
    code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
    S.check(f"announced name: {name}", code == 0 and "Paired with" in text, text.strip()[-200:])

fresh(sdk=33, android="13")
code, text = B.child(src, "pair", 0, stdin=DIGITS + "\n")
S.check("Android 13: the sentence gives its level and what is needed, and the run fails",
        code != 0 and "Your phone has Android 13. Pocketside needs Android 14 or newer." in text, text.strip()[-300:])
placed = box.home / ".local/state/pocketside/placed.json"


def record_kinds():
    return [it["kind"] for it in json.loads(placed.read_text())["items"]] if placed.exists() else []


S.check("Android 13: the pairing stays in the record", "phone-pairing" in record_kinds(), record_kinds())
code2, text2 = B.child(src, "pair", 0, stdin="")
S.check("Android 13, a later run: the same sentence again, not 'paired already', and the run fails",
        code2 != 0 and "Your phone has Android 13." in text2 and "already" not in text2, text2.strip()[-300:])
UNINSTALL = ("import sys; sys.path[0:0] = [sys.argv[1] + '/service', sys.argv[1] + '/setup']; "
             "import uninstall; uninstall.run(yes=True)")
for tool, target in (("python3", sys.executable), ("timeout", shutil.which("timeout"))):
    (box.bin / tool).symlink_to(target)     # the stand's scripts and avahi's wrapper; no device tool is linked
env = dict(os.environ, PATH=str(box.bin))
done = subprocess.run([sys.executable, "-I", "-c", UNINSTALL, str(src)], env=env, capture_output=True, text=True,
                      timeout=240)
S.check("uninstall runs to the end", done.returncode == 0, (done.returncode, (done.stdout + done.stderr)[-300:]))
S.check("uninstall takes the pairing back: the phone no longer lists this computer",
        box.phone_state().get("paired") == [], (done.stdout + done.stderr)[-300:])
S.check("uninstall takes the pairing back from the record", "phone-pairing" not in record_kinds(), record_kinds())

box.cleanup()
S.finish()
