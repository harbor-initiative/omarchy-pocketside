#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's look: look reports dark, held, base and mine; look-set changes dark mode and big text and keeps what
the phone had in look.json; look-back puts both back (also a dark schedule with its times) and deletes the file.
Break: a restore that fails says partly and leaves the record; the next try puts the rest back."""
import json
import shutil
import sys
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
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
def one(name, default):
    try: return json.loads((phone / name).read_text())
    except Exception: return default
if sys.argv[1:] and sys.argv[-1] == "look-back":
    print('{"ok":true}'); sys.exit(0)
try: m = json.loads(sys.stdin.readline())
except Exception: print('{"ok":false,"error":"failed"}'); sys.exit(0)
do = m.get("do")
if do == "check": ans = {"ok": True}
elif do == "night":
    st = one("phone-look.json", {"dark": False})
    ans = {"ok": True, "dark": bool(st.get("dark", False))}
else: ans = {"ok": True}
print(json.dumps(ans))
'''

CMD = r'''#!%(py)s
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
f = phone / "phone-look.json"
try: state = json.loads(f.read_text())
except Exception: state = {"night": "no", "dark": False, "secure": {"ui_night_mode": "1",
    "ui_night_mode_custom_type": "0", "dark_theme_custom_start_time": None,
    "dark_theme_custom_end_time": None}, "system": {"font_scale": "1.0"}}
if (phone / "cmd-refuse").exists() and sys.argv[1:3] == ["uimode", "night"] and len(sys.argv) > 3:
    sys.stderr.write("refused\n"); sys.exit(1)
if sys.argv[1:3] == ["uimode", "night"]:
    if len(sys.argv) == 3:
        night = state.get("night", "no")
        print("Night mode: " + ("yes" if night == "yes" else "no" if night == "no" else "auto"))
    else:
        state["night"] = sys.argv[3]
        state["dark"] = sys.argv[3] == "yes"
        sec = state.setdefault("secure", {})
        sec["ui_night_mode"] = "2" if sys.argv[3] == "yes" else "1" if sys.argv[3] == "no" else "3"
        f.write_text(json.dumps(state))
        print("Night mode set")
    sys.exit(0)
sys.exit(1)
'''

SETTINGS = r'''#!%(py)s
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
f = phone / "phone-look.json"
try: state = json.loads(f.read_text())
except Exception: state = {"night": "no", "dark": False, "secure": {"ui_night_mode": "1",
    "ui_night_mode_custom_type": "0", "dark_theme_custom_start_time": None,
    "dark_theme_custom_end_time": None}, "system": {"font_scale": "1.0"}}
if sys.argv[1] in ("put", "delete") and (phone / "settings-refuse").exists():
    sys.stderr.write("refused\n"); sys.exit(1)
if len(sys.argv) >= 4 and sys.argv[1] == "get":
    v = state.get(sys.argv[2], {}).get(sys.argv[3])
    if v is not None: print(v)
    sys.exit(0)
if len(sys.argv) >= 5 and sys.argv[1] == "put":
    state.setdefault(sys.argv[2], {})[sys.argv[3]] = sys.argv[4]
    f.write_text(json.dumps(state)); sys.exit(0)
if len(sys.argv) >= 4 and sys.argv[1] == "delete":
    state.setdefault(sys.argv[2], {}).pop(sys.argv[3], None)
    f.write_text(json.dumps(state)); sys.exit(0)
sys.exit(1)
'''

work = Path(J.scratch() / "option-kit-look")
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
(work / "DoorsDevice.java").write_text(DOORS)
h = hub.Hub().start(options=[])
py = sys.executable
for name, text in (("app_process", TOOL), ("cmd", CMD), ("settings", SETTINGS)):
    p = h.root / "bin" / name
    p.write_text(text.replace("%(py)s", py))
    p.chmod(0o755)
src = sorted((HERE.parent / "options" / "kit" / "phone").glob("*.java"))
own = [p for p in src if p.name not in ("DoorsDevice.java", "KitTool.java")] + [work / "DoorsDevice.java"]
h.install("kit", own)


def state():
    p = h.phone / "phone-look.json"
    return json.loads(p.read_text()) if p.exists() else None


def look_file():
    return h.bridge / "kit" / "look.json"


try:
    r = h.ask("hello", options=["kit"], limit=10)
    L.check("hello loads the kit", r and r.get("ok") is True and r.get("failed") == [], r)
    h.phone_file("phone-look.json", {"night": "no", "dark": False, "secure": {
        "ui_night_mode": "1", "ui_night_mode_custom_type": "0",
        "dark_theme_custom_start_time": None, "dark_theme_custom_end_time": None},
        "system": {"font_scale": "1.0"}})
    r = h.ask("look")
    L.check("look: light, not held, no mine",
            r and r.get("ok") is True and r.get("dark") is False and r.get("held") is False
            and r.get("base") == "light" and r.get("mine") == {"dark": None, "text": False}, r)
    L.check("at rest no look.json is written", not look_file().exists())

    r = h.ask("look-set", dark=True, text=None)
    L.check("look-set dark on: dark true, held, base light, mine dark true",
            r and r.get("ok") is True and r.get("dark") is True and r.get("held") is True
            and r.get("base") == "light" and r.get("mine") == {"dark": True, "text": False}, r)
    L.check("dark mode is on and look.json keeps the phone's own value",
            state()["night"] == "yes" and look_file().exists()
            and json.loads(look_file().read_text())["kept"]["secure"]["ui_night_mode"] == "1", state())
    r = h.ask("look-set", dark=None, text=True)
    L.check("look-set big text on: text true and the size is 1.30",
            r and r.get("ok") is True and r.get("dark") is True and r.get("mine") == {"dark": True, "text": True}
            and abs(float(state()["system"]["font_scale"]) - 1.30) < 0.001, (r, state()))
    r = h.ask("look-set", dark=False, text=None)
    L.check("look-set light again puts the dark mode back and keeps the text",
            r and r.get("ok") is True and r.get("dark") is False and r.get("held") is True
            and r.get("base") == "light" and r.get("mine") == {"dark": None, "text": True}, r)

    r = h.ask("look-back")
    L.check("look-back puts the phone's own look back, deletes look.json and answers not held",
            r and r.get("ok") is True and r.get("dark") is False and r.get("held") is False
            and r.get("mine") == {"dark": None, "text": False}
            and not look_file().exists() and abs(float(state()["system"]["font_scale"]) - 1.0) < 0.001, (r, state()))

    # break: a restore that fails says partly, leaves the record, and the next try puts the rest back
    h.ask("look-set", dark=True, text=True)
    h.phone_file("settings-refuse", "no")
    r = h.ask("look-back")
    L.check("break: look left changed: a failed restore answers partly, keeps look.json and the size",
            r and r.get("ok") is False and r.get("error") == "partly" and look_file().exists()
            and abs(float(state()["system"]["font_scale"]) - 1.30) < 0.001
            and r.get("held") is True and r.get("mine") == {"dark": None, "text": True}, (r, state()))
    (h.phone / "settings-refuse").unlink()
    r = h.ask("look-back")
    L.check("after a partly restore the next look-back puts the size back and deletes look.json",
            r and r.get("ok") is True and r.get("held") is False
            and abs(float(state()["system"]["font_scale"]) - 1.0) < 0.001 and not look_file().exists(), (r, state()))

    # a kept dark schedule with its times comes back as it was
    h.phone_file("phone-look.json", {"night": "auto", "dark": True, "secure": {
        "ui_night_mode": "3", "ui_night_mode_custom_type": "0",
        "dark_theme_custom_start_time": "1140", "dark_theme_custom_end_time": "420"},
        "system": {"font_scale": "0.85"}})
    r = h.ask("look-set", dark=False, text=True)
    L.check("a scheduled dark mode can be turned off and big text set from the kept 0.85",
            r and r.get("ok") is True and r.get("base") == "dark" and abs(float(state()["system"]["font_scale"]) - 1.11) < 0.02,
            (r, state()))
    r = h.ask("look-back")
    st = state()
    L.check("look-back restores the schedule, its type and its two times, and the kept font",
            r and r.get("ok") is True and r.get("held") is False and not look_file().exists()
            and st["night"] == "custom_schedule" and st["secure"]["ui_night_mode"] == "3"
            and st["secure"]["ui_night_mode_custom_type"] == "0"
            and st["secure"]["dark_theme_custom_start_time"] == "1140"
            and st["secure"]["dark_theme_custom_end_time"] == "420"
            and abs(float(st["system"]["font_scale"]) - 0.85) < 0.001, (r, st))

    # a refused change is failed and leaves no record
    h.phone_file("phone-look.json", {"night": "no", "dark": False, "secure": {
        "ui_night_mode": "1", "ui_night_mode_custom_type": "0",
        "dark_theme_custom_start_time": None, "dark_theme_custom_end_time": None},
        "system": {"font_scale": "1.0"}})
    h.phone_file("cmd-refuse", "no")
    r = h.ask("look-set", dark=True, text=None)
    L.check("a refused look-set answers failed and leaves the phone and leave no record",
            r and r.get("ok") is False and r.get("error") == "failed" and state()["night"] == "no"
            and not look_file().exists(), (r, state()))
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
