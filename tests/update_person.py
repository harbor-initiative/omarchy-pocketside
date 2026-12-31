#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The chain, install through placed.py (setup.py is not finished), update, then uninstall, with the person's 30 entries
compared before and after each step and the phone compared before and after the update. The service's log is checked in
service_log.py, which runs the real service.

setup.py is not used: its phone part needs phone/release.json, which the repository does not have. The install is the
record's own (placed.py) with the items that setup records."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_person as P  # noqa: E402
import _stand as S  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
home = W.home()
P.plant_person(home)
before_person = P.snapshot(home)
copy = W.make_copy(box.root / "copy-0.1.0")
W.install_copy(copy, "0.1.0")
(W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
(W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
W.systemctl(box, "start", W.UNIT)
W.fake_phone(box, bridge_bytes=W.OLD_HELPER, pub_line=W.TEST_PUB)
W.start_helper(box, "0.1.0")
check("the chain starts: 0.1.0 runs with its helper connected", W.wait_for(lambda: W.running("0.1.0")))
person_keys = list(P.PERSON_ALL)
check("the person's 30 entries are all there before the update", all(k in before_person for k in person_keys),
      len(person_keys))
phone_before = box.phone_state()
files_before = W.phone_files_now(box)
mid_person = P.snapshot(home)
check("the 30 person entries are as planted before the update",
      all(mid_person.get(k) == before_person[k] for k in person_keys), len(person_keys))

new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("the update ends with 0", code == 0, f"{code} {err[-200:]}")
check("the new version runs on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
after_person = P.snapshot(home)
diff = [k for k in person_keys if after_person.get(k) != before_person[k]]
check("after the update: the 30 person entries are the same (type, mode, size, hash, times, links, xattrs)", not diff, diff[:3])
check("after the update: no entry of the person's appeared or went", set(k for k in after_person if k in set(person_keys)) == set(person_keys))
phone_after = box.phone_state()
files_after = W.phone_files_now(box)
changed = sorted(n for n in set(files_before) | set(files_after) if files_before.get(n) != files_after.get(n))
check("the phone's folder: only the helper and its pid changed, nothing else",
      set(changed) <= {"bridge.dex", "pid", "started"} and "bridge.dex" in changed, changed)
check("the phone's helper is the new one", files_after.get("bridge.dex") == W.NEW_HELPER)
keep = ("installed", "listeners", "whitelist", "granted", "appops", "paired", "model", "android", "sdk")
check("the phone's rights, app and pairing are as they were",
      all(phone_before.get(k) == phone_after.get(k) for k in keep),
      [k for k in keep if phone_before.get(k) != phone_after.get(k)])

code2, out2, err2 = W.run_cmd("uninstall", new, "-", {"yes": True})
check("the uninstall ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
final_person = P.snapshot(home)
check("after the uninstall: the 30 person entries are the same as before the install",
      all(final_person.get(k) == before_person[k] for k in person_keys),
      [k for k in person_keys if final_person.get(k) != before_person[k]][:3])
check("after the uninstall: the phone has no app, no helper, no folder of ours",
      box.phone_state().get("installed") is None and not (box.stand / "files" / "bridge.dex").exists())

check("nothing printed names the phone's serial or this computer's key",
      S.SERIAL not in out + err + out2 + err2 and W.TEST_PUB not in out + err + out2 + err2)
W.finish(box)
end()
