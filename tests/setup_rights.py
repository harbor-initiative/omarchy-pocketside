# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The auto-only rights step for the codes switch: it gives or takes the sensitive-notifications right on Android 15
and later, changes nothing without a paired phone, without the app or on an older Android, reports a refused right or
an ungiven listener back, and always ends Pocketside's own adb server."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

PKG = "io.github.harbor_initiative.pocketside"
LISTENER = f"{PKG}/{PKG}.Listener"
SENSITIVE = "RECEIVE_SENSITIVE_NOTIFICATIONS"
TAPS = "On the phone: Settings > Apps > Pocketside > Sensitive notifications, and allow them."
LISTENER_BACK = ("Your phone would not turn Pocketside's notification listener back on after the change. "
                 "Turn it on under Settings > Notifications, then run this again.")
PHONE_JSON = ".config/pocketside/phone.json"
SETTINGS = ".config/pocketside/settings.json"

box = B.SetupBox()
src = box.src


def paired(codes, **phone):
    box.fresh()
    path = box.home / PHONE_JSON
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'{{"v": 1, "serial": "{S.SERIAL}", "model": "Example-One", "sdk": 35, "android": "15"}}\n')
    settings = box.home / SETTINGS
    settings.write_text(json.dumps({"v": 1, "on": {"codes": codes}}))
    fields = {"accepts_all": True, "installed": PKG, "sdk": 35, "listeners": [], "appops": {}}
    fields.update(phone)
    box.phone_set(**fields)


def run_rights():
    return B.child(src, "rights", 0, auto=True)


def server_closed():
    return bool(box.calls()) and box.calls()[-1]["argv"] == ["kill-server"]


try:
    box.fresh()
    code, text = run_rights()
    S.check("no paired phone: success no-op, no adb call", code == 0 and not box.calls(), (code, text[-200:]))

    paired(True, installed=None)
    code, text = run_rights()
    S.check("no app on the phone: success no-op and the adb server is closed",
            code == 0 and server_closed() and box.phone_state()["appops"] == {}, (code, box.calls()[-2:]))

    paired(True, sdk=34)
    code, text = run_rights()
    S.check("Android 14 has no such right: success no-op and nothing is set",
            code == 0 and box.phone_state()["appops"] == {} and server_closed(),
            (code, box.phone_state()["appops"], box.calls()[-2:]))

    paired(True, listeners=[LISTENER])
    code, text = run_rights()
    S.check("codes on, Android 15: the sensitive right is given and the listener is back on",
            code == 0 and box.phone_state()["appops"].get(SENSITIVE) == "allow"
            and LISTENER in box.phone_state()["listeners"] and server_closed(),
            (code, box.phone_state()["appops"], box.phone_state()["listeners"]))
    code, text = run_rights()
    S.check("codes on with the right already there: success, no new change",
            code == 0 and box.phone_state()["appops"].get(SENSITIVE) == "allow" and server_closed(),
            (code, text[-200:]))

    paired(False, listeners=[LISTENER], appops={SENSITIVE: "allow"})
    code, text = run_rights()
    S.check("codes off: the sensitive right is taken back and the listener stays on",
            code == 0 and box.phone_state()["appops"].get(SENSITIVE) == "default"
            and LISTENER in box.phone_state()["listeners"] and server_closed(),
            (code, box.phone_state()["appops"], box.phone_state()["listeners"]))
    code, text = run_rights()
    S.check("codes off with the right already gone: success, no new change",
            code == 0 and box.phone_state()["appops"].get(SENSITIVE) == "default" and server_closed(),
            (code, text[-200:]))

    paired(True, listeners=[LISTENER], refuse=["sensitive"])
    code, text = run_rights()
    S.check("a refused right: says the taps, ends with right_refused, and closes adb",
            code != 0 and "code=right_refused" in text and TAPS in text and server_closed(),
            (code, text[-300:], box.calls()[-2:]))

    paired(False, listeners=[LISTENER], appops={SENSITIVE: "allow"}, refuse=["sensitive"])
    code, text = run_rights()
    S.check("a refused take says to turn Sensitive notifications off, not to allow them",
            code != 0 and "code=right_refused" in text and "turn them off" in text and "allow them" not in text
            and server_closed(), (code, text[-300:], box.calls()[-2:]))

    paired(True, listeners=[LISTENER], refuse=["listener_back"])
    code, text = run_rights()
    S.check("a listener that does not come back: says so, ends with listener_back, and closes adb",
            code != 0 and "code=listener_back" in text and LISTENER_BACK in text and server_closed()
            and LISTENER not in box.phone_state()["listeners"],
            (code, text[-300:], box.phone_state()["listeners"]))

    paired(False, listeners=[LISTENER], appops={SENSITIVE: "allow"}, refuse=["listener_back"])
    code, text = run_rights()
    S.check("taking the right back but the listener does not come back: says so and closes adb",
            code != 0 and "code=listener_back" in text and LISTENER_BACK in text and server_closed()
            and LISTENER not in box.phone_state()["listeners"],
            (code, text[-300:], box.phone_state()["listeners"]))
finally:
    box.cleanup()
S.finish()
