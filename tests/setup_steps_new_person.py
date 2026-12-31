#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A new person from nothing to done: every step of `setup` runs against stand-ins, the whole text the person sees is
printed once, and what was placed is listed in placed.json. The digits are typed on standard input and must not show
anywhere they should not."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
box.phone_set(pairing=[{"address": S.ADDRESS.replace(":37001", ":37003")}])
src = box.src
code, text = B.child(src, "", 0, stdin="123456\n\n\n")
print("---- the whole text a new person sees ----")
print(text.rstrip())
print("---- end of the text ----")

S.check("a new person reaches done: the run ends with no failure", code == 0 and "code=\n" in text, code)
ENDING = ("Pocketside is ready. Click the phone in the bar to see your phone's alerts and to open its screen.\n"
          "What it may do: pocketside option        If something doesn't work: pocketside check\n"
          "Remove everything: pocketside uninstall, then omarchy plugin remove harbor-initiative.pocketside")
S.check("the run ends with the ending of the text, word for word", ENDING in text, text.strip()[-220:])
S.check("a run from a pipe shows no opening question", "Press Enter to begin" not in text)
for label in ("This computer", "Pairing", "Tailscale on your phone", "Keys", "Helper on your phone", "Connection",
              "What may it do", "App on your phone", "Window and keys", "Check"):
    S.check(f"step is run: {label}", f"{label}: " in text)

record = json.loads((box.home / ".local/state/pocketside/placed.json").read_text())
S.check("placed.json says done", record["done"] is True, record["done"])
kinds = {}
for it in record["items"]:
    kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
print("placed items by kind:", json.dumps(kinds, sort_keys=True))
S.check("phone folder, app and rights are listed", all(k in kinds for k in ("phone-folder", "phone-app",
                                                                            "phone-right", "phone-pairing")))
S.check("the command, the unit and the keys are listed",
        all(k in kinds for k in ("link", "unit", "file", "tree")))
phone_json = json.loads((box.home / ".config/pocketside/phone.json").read_text())
S.check("phone.json holds the serial, model and Android level of the phone",
        phone_json["serial"] == S.SERIAL and phone_json["model"] == "Example-One" and phone_json["sdk"] == 37,
        phone_json)
S.check("the copy under the data folder is complete and runs from there",
        (box.home / ".local/share/pocketside/current/service/pocketside").exists())
S.check("the command is a link to the copy", (box.home / ".local/bin/pocketside").is_symlink())

S.check("no digit of the code is in the text", "123456" not in text)
S.check("the announced phone's address, serial and model are shown before the code is asked",
        S.SERIAL in text and "192.0.2.10" in text and "Example-One" in text)
calls = box.calls()
S.check("the code is never an argument of a call", all("123456" not in " ".join(c["argv"]) for c in calls))
S.check("the code is given to adb on standard input", any(c["argv"][:1] == ["pair"] and c["stdin_len"] for c in calls))

box.cleanup()
S.finish()
