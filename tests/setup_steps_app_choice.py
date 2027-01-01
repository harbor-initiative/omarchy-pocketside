#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The one question for the alerts app and its rights. `n` leaves the app out: the setting alerts goes off, the check
says left out, and setup goes on. `setup app` puts it in later and sets the setting on again. An app of ours that is
older than this version is replaced; a newer one stays as it is."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

LEFT_OUT = "Left out. Put it in later with: pocketside setup app"
APP_UPDATE = "Updating the alerts app on your phone to this version."
DONE = "Done."
AT = [{"address": "192.0.2.10:37003"}]

C = X.Cases()
box = C.box
src = box.src
SETTINGS = box.home / ".config/pocketside/settings.json"


def installs():
    return [c for c in box.calls() if "install" in c["argv"]]


def alerts():
    return json.loads(SETTINGS.read_text()).get("alerts") if SETTINGS.exists() else None


box.fresh()
box.phone_set(pairing=AT)
code, text = B.child(src, "", 0, stdin="123456\n\nn\n")
S.check("n: setup goes on to the end", code == 0 and "Pocketside is ready" in text, (code, text.strip()[-200:]))
S.check("n: the sentence says how to put it in later", LEFT_OUT in text)
S.check("n: the check says left out for the app and for its rights",
        "App on the phone: left out" in text and "Rights on the phone: left out" in text)
S.check("n: the setting alerts is off, and nothing was installed", alerts() is False and not installs(), alerts())

code, text = B.child(src, "app", 0, stdin="\n")
S.check("setup app asks again, installs the app, and sets alerts back on",
        code == 0 and DONE in text and len(installs()) == 1 and alerts() is True, (code, text.strip()[-200:]))

box.fresh()
box.phone_set(pairing=AT)
code, text = B.child(src, "", 0, stdin="123456\n\n")
S.check("no answer at the app question (end of input): left out, nothing installed, setup goes on",
        code == 0 and LEFT_OUT in text and alerts() is False and not installs(), (code, text.strip()[-200:]))

C.start()
C.ready("app")
code, text = B.child(src, "app", 0, stdin="\n")
S.check("the app of this version is put on the phone", code == 0 and len(installs()) == 1, (code, text.strip()[-200:]))
box.phone_set(app_code=90)
code, text = B.child(src, "app", 0, stdin="")
S.check("an older app of ours is replaced: the sentence, then the new one goes on",
        code == 0 and APP_UPDATE in text and DONE in text and len(installs()) == 2
        and box.phone_state().get("app_code") == 200, (code, text.strip()[-200:]))
code, text = B.child(src, "app", 0, stdin="")
S.check("an app of this version stays: no install, no sentence about it",
        code == 0 and DONE in text and APP_UPDATE not in text and len(installs()) == 2,
        (code, text.strip()[-200:], len(installs())))

C.start()
C.ready("app")
B.child(src, "app", 0, stdin="\n")
box.phone_set(app_code=210)
code, text = B.child(src, "app", 0, stdin="")
S.check("a newer app of ours stays: no install, no sentence about it, the run goes on",
        code == 0 and DONE in text and APP_UPDATE not in text and len(installs()) == 1,
        (code, text.strip()[-200:]))

box.cleanup()
S.finish()
