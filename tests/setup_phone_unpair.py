#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Taking this computer out of the phone's paired list: list first, act only when exactly one entry matches, act
with the key's MD5 form, look again. Other paired computers are never touched."""
import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
token = base64.b64encode(os.urandom(64)).decode()          # a made-up key, never this computer's
pub_line = token + " made-up@example\n"
md5 = phone.md5_colon(pub_line)
other = {"key": base64.b64encode(b"other computer key").decode() + " other@example",
         "md5": "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"}
mine = {"key": token + " made-up@example", "md5": md5}
p = phone.Phone(S.SERIAL, home)
p.connect()

def outcome(call):
    """What the call returns, or the refusal's code: a refusal is a result the check can name, not a crash."""
    try:
        return call()
    except phone.Refused as e:
        return f"refused: {e.code}"


box.stand_phone(paired=[other])
S.check("not listed: nothing to remove, says not listed", outcome(lambda: p.unpair_this_computer(pub_line)) == "not_listed")
S.check("not listed: the other computer is untouched", box.phone_state()["paired"] == [other])

box.stand_phone(paired=[other, mine])
S.check("one match: removed", outcome(lambda: p.unpair_this_computer(pub_line)) == "removed")
S.check("one match: this computer is gone from the list, the other stays",
        box.phone_state()["paired"] == [other])
S.check("one match: removed by its MD5 form (the one this Android acts on)",
        any(md5 in (c.get("stdin") or "") and " go" in (c.get("stdin") or "") for c in box.calls()))
S.check("one match: looked again and nothing matches now", outcome(lambda: p.unpair_this_computer(pub_line)) == "not_listed")

def refused_with(code, call):
    try:
        call()
    except phone.Refused as e:
        return e.code == code, e.text
    return False, "no refusal"


box.stand_phone(paired=[mine, dict(mine), other])
ok, text = refused_with("unpair_many", lambda: p.unpair_this_computer(pub_line))
S.check("two matches: refused in a sentence, not guessed at", ok, text[:60])
S.check("two matches: nothing was removed", box.phone_state()["paired"] == [mine, dict(mine), other])

box.stand_phone(paired=[mine, other], unpair_fails=True)
ok, text = refused_with("unpair", lambda: p.unpair_this_computer(pub_line))
S.check("removal that the phone refuses: reported with the by-hand sentence", ok and "paired devices" in text, text[:60])
S.check("removal that the phone refuses: the list is left as it was", len(box.phone_state()["paired"]) == 2)

box.stand_phone(paired=[mine, other], unpair_fails=False, mode="exit0err")
ok, text = refused_with("unpair", lambda: p.unpair_this_computer(pub_line))
S.check("an answer that is not the listing (error with exit 0): by hand, nothing removed",
        ok and len(box.phone_state()["paired"]) == 2, text[:60])
box.stand_phone(mode="")
p.close()
# The adb server's own files and the pairing record go with the key: no leftovers are named.
import lifecycle  # noqa: E402
adb = box.home / ".config/pocketside/adb"
android = adb / ".android"
android.mkdir(parents=True, exist_ok=True)
for n in ("adbkey", "adbkey.pub", "adb_known_hosts.pb", "adb.5041"):
    (android / n).write_text("x")
stays = lifecycle.remove_adb_home()
S.check("the adb home with its server and pairing files is removed whole", not stays and not adb.exists(), stays)
S.finish()
