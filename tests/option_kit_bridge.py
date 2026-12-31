#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The kit's phone part on a computer: hello loads Option_kit and offers kit and doors; apk-info reads the APK's
fields and checks every field; apk-install sends the pm arguments, refuses other bytes than were checked, accepts one
install at a time, gives the installer's code and never gives -t to a normal file; apk-keep, apk-drop and kit-open
answer as documented; look answers its fields."""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

DOORS = r'''import java.net.InetSocketAddress;
final class DoorsDevice implements Doors.Phone {
    DoorsDevice() { }
    public int browser() { return 1000; }
    public int owner(InetSocketAddress peer, InetSocketAddress ours) { return 1000; }
}
'''

TOOL = r'''#!%(py)s
import hashlib, json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
def one(name, default):
    try: return json.loads((phone / name).read_text())
    except Exception: return default
if sys.argv[1:] == ["/", "KitTool", "look-back"] or (sys.argv[1:] and sys.argv[-1] == "look-back"):
    print('{"ok":true}'); sys.exit(0)
try:
    m = json.loads(sys.stdin.readline())
except Exception:
    print('{"ok":false,"error":"failed"}'); sys.exit(0)
do = m.get("do")
if do == "check": ans = {"ok": True}
elif do == "state": ans = dict({"ok": True, "locked": False, "user": 0}, **one("kit-state.json", {}))
elif do == "night": ans = {"ok": True, "dark": one("kit-night.json", {"dark": False}).get("dark", False)}
elif do == "file":
    d = one("kit-file.json", {})
    ans = {"ok": False, "error": "broken"} if "error" in d else dict({"ok": True}, **d)
elif do == "app":
    d = one("kit-app.json", {})
    ans = {"ok": False, "error": "gone"} if "error" in d else dict({"ok": True}, **d)
elif do == "front": ans = dict({"ok": True, "package": None}, **one("kit-front.json", {}))
elif do == "launch":
    d = one("kit-launch.json", {})
    ans = {"ok": False, "error": "gone"} if "error" in d else dict({"ok": True}, **d)
else: ans = {"ok": False, "error": "failed"}
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "tool.log", "a") as f: f.write(json.dumps({"args": sys.argv[1:], "do": do}) + "\n")
print(json.dumps(ans))
'''

PM = r'''#!%(py)s
import hashlib, json, os, sys, time
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
args = sys.argv[1:]
data = sys.stdin.buffer.read()
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "pm.log", "a") as f:
    f.write(json.dumps({"args": args, "bytes": len(data), "sha": hashlib.sha256(data).hexdigest()}) + "\n")
bad = None
if not args or args[0] != "install" or len(args) < 5:
    bad = "install"
else:
    rest = args[1:]
    seen = set()
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "-S" and i + 1 < len(rest) and rest[i + 1].isdigit():
            i += 2; seen.add("-S")
        elif a == "--user" and i + 1 < len(rest) and rest[i + 1].isdigit():
            i += 2; seen.add("--user")
        elif a == "-t" and "-t" not in seen:
            i += 1; seen.add("-t")
        else:
            bad = a; break
    if not {"-S", "--user"} <= seen:
        bad = "missing"
if bad is not None:
    sys.stderr.write("Error: unknown flag %s\n" % bad)
    sys.exit(2)
s = phone / "pm-sleep"
if s.exists():
    time.sleep(float(s.read_text()))
ans = phone / "pm-answer"
print(ans.read_text() if ans.exists() else "Success")
'''

CMD = r'''#!%(py)s
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
network = phone / "phone-look.json"
try: state = json.loads(network.read_text())
except Exception: state = {"night": "no", "secure": {"ui_night_mode": "1", "ui_night_mode_custom_type": "0",
    "dark_theme_custom_start_time": None, "dark_theme_custom_end_time": None}, "system": {"font_scale": "1.0"}}
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "cmd.log", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\n")
if sys.argv[1:3] == ["uimode", "night"]:
    if len(sys.argv) == 3:
        night = state.get("night", "no")
        print("Night mode: " + ("yes" if night == "yes" else "no" if night == "no" else "auto"))
    else:
        state["night"] = sys.argv[3]
        network.write_text(json.dumps(state))
        print("Night mode set")
'''

SETTINGS = r'''#!%(py)s
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
network = phone / "phone-look.json"
try: state = json.loads(network.read_text())
except Exception: state = {"night": "no", "secure": {"ui_night_mode": "1", "ui_night_mode_custom_type": "0",
    "dark_theme_custom_start_time": None, "dark_theme_custom_end_time": None}, "system": {"font_scale": "1.0"}}
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "settings.log", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\n")
if len(sys.argv) >= 4 and sys.argv[1] == "get":
    v = state.get(sys.argv[2], {}).get(sys.argv[3])
    if v is not None: print(v)
    sys.exit(0)
if len(sys.argv) >= 5 and sys.argv[1] == "put":
    state.setdefault(sys.argv[2], {})[sys.argv[3]] = sys.argv[4]
    network.write_text(json.dumps(state)); sys.exit(0)
if len(sys.argv) >= 4 and sys.argv[1] == "delete":
    state.setdefault(sys.argv[2], {}).pop(sys.argv[3], None)
    network.write_text(json.dumps(state)); sys.exit(0)
sys.exit(1)
'''

AM = r'''#!%(py)s
import json, os, sys
from pathlib import Path
calls = Path(os.environ.get("PK_CALLS", "."))
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "am.log", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\n")
print("Starting: Intent { cmp=com.example.app/.Main }")
'''

work = Path(J.scratch() / "option-kit-bridge")
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
(work / "DoorsDevice.java").write_text(DOORS)
h = hub.Hub().start(options=[])

py = sys.executable
for name, text in (("app_process", TOOL), ("pm", PM), ("cmd", CMD), ("settings", SETTINGS), ("am", AM)):
    p = h.root / "bin" / name
    p.write_text(text.replace("%(py)s", py))
    p.chmod(0o755)
src = sorted((HERE.parent / "options" / "kit" / "phone").glob("*.java"))
own = [p for p in src if p.name not in ("DoorsDevice.java", "KitTool.java")] + [work / "DoorsDevice.java"]
h.install("kit", own)


def kitlog(name):
    p = h.calls / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def apk(name, data):
    (h.bridge / "kit").mkdir(exist_ok=True)
    (h.bridge / "kit" / (name + ".apk")).write_bytes(data)


APK = b"PK\x03\x04" + b"example apk bytes" * 20
SHA = hashlib.sha256(APK).hexdigest()
SIGNER = "00112233445566778899aabbccddeeff" * 2
INFO = {"package": "com.example.app", "label": "Example App", "version": "2.1", "code": 21,
        "signer": SIGNER, "test": False, "debug": True, "have": {"code": 20, "signer": SIGNER}}
try:
    r = h.ask("hello", options=["kit"], limit=10)
    L.check("hello loads Option_kit from its dex and offers kit and doors",
            r and r.get("ok") is True and r.get("failed") == []
            and {"kit", "doors"} <= set(r.get("can") or []), r)
    r = h.ask("ping")
    L.check("ping lists kit and doors in can", r and {"kit", "doors"} <= set(r.get("can") or []), r)

    h.phone_file("kit-file.json", INFO)
    r = h.ask("apk-info", file="0123456789abcdef")
    L.check("apk-info of a missing file says gone", r and r.get("error") == "gone", r)
    apk("0123456789abcdef", APK)
    r = h.ask("apk-info", file="0123456789abcdef")
    L.check("apk-info answers the documented fields with the file's sha",
            r and r.get("ok") is True and r.get("package") == "com.example.app"
            and r.get("label") == "Example App" and r.get("version") == "2.1" and r.get("code") == 21
            and r.get("signer") == SIGNER and r.get("test") is False and r.get("debug") is True
            and r.get("sha") == SHA and r.get("have") == {"code": 20, "signer": SIGNER}, r)
    for label, kw in (("no file", {}), ("a path", {"file": "../0123456789abcdef"}),
                      ("short file", {"file": "abc"}), ("an extra field", {"file": "0123456789abcdef", "x": 1})):
        r = h.ask("apk-info", **kw)
        L.check(f"apk-info refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)
    h.phone_file("kit-file.json", {"error": "broken"})
    r = h.ask("apk-info", file="0123456789abcdef")
    L.check("apk-info of a broken APK says broken", r and r.get("error") == "broken", r)
    h.phone_file("kit-file.json", INFO)

    # apk-install arguments and bytes
    before = len(kitlog("pm.log"))
    r = h.ask("apk-install", file="0123456789abcdef", sha="0" * 64, test=False)
    L.check("break: other bytes than were checked: a wrong sha is changed and pm is not run",
            r and r.get("ok") is False and r.get("error") == "changed" and len(kitlog("pm.log")) == before, r)
    apk("0123456789abcdef", APK)
    r = h.ask("apk-install", file="0123456789abcdef", sha=SHA, test=False)
    L.check("apk-install of the normal file answers ok", r and r.get("ok") is True, r)
    made = kitlog("pm.log")[before:]
    L.check("pm install gets the checked file, size, user and no -t",
            len(made) == 1 and made[0]["args"] == ["install", "-S", str(len(APK)), "--user", "0"]
            and made[0]["bytes"] == len(APK) and made[0]["sha"] == SHA, made)
    L.check("the installed file leaves the kit folder", not (h.bridge / "kit" / "0123456789abcdef.apk").exists())
    for label, kw in (("no sha", {"file": "0123456789abcdef", "test": False}),
                      ("short sha", {"file": "0123456789abcdef", "sha": "0" * 63, "test": False}),
                      ("test not bool", {"file": "0123456789abcdef", "sha": SHA, "test": "yes"}),
                      ("first field", {"file": "0123456789abcdef", "sha": SHA, "test": False, "first": True})):
        r = h.ask("apk-install", **kw)
        L.check(f"apk-install refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)

    # test build gets -t; normal gets no -t
    before = len(kitlog("pm.log"))
    apk("1111111111111111", APK)
    r = h.ask("apk-install", file="1111111111111111", sha=SHA, test=True)
    made = kitlog("pm.log")[before:]
    L.check("a test build gives pm -t, and no other flag",
            r and r.get("ok") is True and len(made) == 1
            and made[0]["args"] == ["install", "-S", str(len(APK)), "--user", "0", "-t"], made)

    # installer's own code is answered; locked is answered; bad arguments are refused by pm
    h.phone_file("pm-answer", "Failure [INSTALL_FAILED_VERSION_DOWNGRADE]")
    apk("2222222222222222", APK)
    r = h.ask("apk-install", file="2222222222222222", sha=SHA, test=False)
    L.check("the installer's code is answered as the error",
            r and r.get("ok") is False and r.get("error") == "INSTALL_FAILED_VERSION_DOWNGRADE", r)
    (h.phone / "pm-answer").unlink()
    h.phone_file("kit-state.json", {"locked": True, "user": 0})
    apk("3333333333333333", APK)
    before = len(kitlog("pm.log"))
    r = h.ask("apk-install", file="3333333333333333", sha=SHA, test=False)
    L.check("a locked phone installs nothing and answers locked",
            r and r.get("error") == "locked" and len(kitlog("pm.log")) == before, r)
    L.check("the locked phone's file stays in the kit folder", (h.bridge / "kit" / "3333333333333333.apk").exists())
    h.phone_file("kit-state.json", {"locked": False, "user": 0})

    # one install at a time
    h.phone_file("pm-sleep", "0.8")
    apk("4444444444444444", APK)
    apk("5555555555555555", APK)
    rid1, rid2 = "a" * 16, "b" * 16
    h.send({"id": rid1, "do": "apk-install", "file": "4444444444444444", "sha": SHA, "test": False})
    L.until(5, lambda: any(x["args"][0] == "install" and x["bytes"] == len(APK) for x in kitlog("pm.log"))
            and (h.phone / "pm-sleep").exists())
    time.sleep(0.15)
    r2 = h.ask("apk-install", file="5555555555555555", sha=SHA, test=False, rid=rid2)
    L.check("a second install while one runs is busy", r2 and r2.get("error") == "busy", r2)
    r1 = h.answer(rid1, 8)
    L.check("the first install finishes after its sleep", r1 and r1.get("ok") is True, r1)
    (h.phone / "pm-sleep").unlink()

    # apk-keep and apk-drop
    apk("abcdef0123456789", b"keep me")
    r = h.ask("apk-keep", file="abcdef0123456789", name="Example App.apk")
    kept = h.phone / "Download" / "Example App.apk"
    L.check("apk-keep moves the file to Downloads, lists it and answers listed true",
            r and r.get("ok") is True and r.get("listed") is True and kept.exists()
            and kept.read_bytes() == b"keep me"
            and not (h.bridge / "kit" / "abcdef0123456789.apk").exists(), (r, list((h.phone / "Download").iterdir())))
    apk("fedcba9876543210", b"drop me")
    r = h.ask("apk-drop", file="fedcba9876543210")
    L.check("apk-drop deletes the file and answers ok",
            r and r.get("ok") is True and not (h.bridge / "kit" / "fedcba9876543210.apk").exists(), r)
    r = h.ask("apk-drop", file="fedcba9876543210")
    L.check("apk-drop of a gone file is still ok", r and r.get("ok") is True, r)

    # kit-open
    h.phone_file("kit-launch.json", {"component": "com.example.app/.Main"})
    before = len(kitlog("am.log"))
    r = h.ask("kit-open", package="com.example.app")
    made = kitlog("am.log")[before:]
    L.check("kit-open starts the app's launcher activity with am",
            r and r.get("ok") is True and len(made) == 1
            and made[0][:4] == ["start", "-a", "android.intent.action.MAIN", "-c"]
            and made[0][-2:] == ["-n", "com.example.app/.Main"], (r, made))
    h.phone_file("kit-launch.json", {"error": "gone"})
    r = h.ask("kit-open", package="com.example.app")
    L.check("kit-open for a gone app answers gone", r and r.get("error") == "gone", r)
    r = h.ask("kit-open", package="nodot")
    L.check("kit-open refuses a bad package: bad_argument", r and r.get("error") == "bad_argument", r)

    # look fields
    r = h.ask("look")
    L.check("look answers dark, held, base and mine",
            r and r.get("ok") is True and r.get("dark") is False and r.get("held") is False
            and r.get("base") == "light" and r.get("mine") == {"dark": None, "text": False}, r)
    r = h.ask("look", extra=1)
    L.check("look refuses extra fields: bad_argument", r and r.get("error") == "bad_argument", r)
    r = h.ask("look-set", dark="yes", text=None)
    L.check("look-set refuses a bad dark: bad_argument", r and r.get("error") == "bad_argument", r)

    r = h.ask("hello", options=[])
    p = h.ask("ping", rid="c" * 16)
    L.check("taking kit away offers neither kit nor doors",
            r and r.get("ok") is True and p and "kit" not in (p.get("can") or [])
            and "doors" not in (p.get("can") or []), (r, p))
    r = h.ask("apk-info", file="0123456789abcdef")
    L.check("off on the phone: kit's verb is unknown", r and r.get("error") == "unknown_verb", r)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
