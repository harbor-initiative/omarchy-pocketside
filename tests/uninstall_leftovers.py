#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Nothing of ours is left after uninstall. Two parts. First, the write sites of service/ and setup/ are the ones audited in
_w8_write_sites.txt: a new write site (or a vanished one) fails until its target is named by own.RUNTIME or placed.json
and the audit is updated. Second, the names those writes make are planted in the five top folders exactly as the writers
name them; each must be named by the table, and after a real uninstall with the phone in reach none of them is left, nor
anything else under the top folders."""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_held as H  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()

WRITE_RX = re.compile(r"write_file\(|write_text\(|write_bytes\(|open\([^)]*[\"'](w|wb|xb|a|ab|w\+)[\"']|os\.replace\(|"
                      r"os\.rename\(|mkstemp|mkdir\(|makedirs\(|os\.symlink\(|os\.link\(|os\.mkdir\(|os\.open\(|tempfile\.")

found = []
for f in sorted(list((REPO / "service").glob("*.py")) + list((REPO / "setup").glob("*.py"))):
    for line in f.read_text().splitlines():
        code = line.split("#")[0].rstrip() if "#" in line and not re.search(r"[\"'].*#", line) else line.rstrip()
        if WRITE_RX.search(code) and not code.lstrip().startswith(("#", '"""')):
            found.append(f"{f.relative_to(REPO).as_posix()}\t{code.strip()}")
audit = (HERE / "_w8_write_sites.txt").read_text().splitlines()
new = sorted(set(found) - set(audit))
gone = sorted(set(audit) - set(found))
check("every write site of service/ and setup/ is audited: a new one needs its target in own.RUNTIME or placed.json",
      not new, new[:3])
check("no audited write site has gone (the audit is kept as the code is)", not gone, gone[:3])

sys.path[:0] = [str(REPO / "service"), str(REPO / "setup")]
import own  # noqa: E402

copy = H.setup_phone_and_service(box)
roots = {name: Path(os.path.realpath(p)) for name, p in own._roots().items()}
PLANT = [
    ("STATE", "alerts.json"), ("STATE", ".alerts.json.4242"), ("STATE", ".placed.json.tmp"),
    ("RUN", "told.json"), ("RUN", ".told.json.4242"),
    ("CONFIG", "sign/.key.pem.tmp-7"), ("CONFIG", "sign/.cert.pem.tmp-7"),
    ("CACHE", "download/0123456789abcdef.zip"), ("CACHE", "build/pocketside-0.1.1.zip"),
    ("CACHE", "setup-work/key-5.pem"),
    ("DATA", "versions/.0.1.1.0123456789ab.tmp/service/pocketside.py"),
    ("DATA", "versions/.0.1.1.0123456789ab.tmp/service/sub/x.py"),
    ("DATA", "phone/.0.1.1.abcdefabcdef.tmp/bridge.dex"),
    ("STATE", "events.log"), ("STATE", ".events.log.4242"), ("STATE", "screen.json"),
    ("RUN", "thumbs/img-1.jpg"), ("RUN", "icons/.new.99"),
    ("RUN", "search/img-1.jpg"), ("RUN", "search/img-1.new"),
]
paths = [roots[name] / rel for name, rel in PLANT]
for (name, rel), p in zip(PLANT, paths):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"w8 leftover\n")
unknown = [f"{name}/{rel}" for name, rel in PLANT
           if not any(r == name and rx.fullmatch(rel) for r, rx, k in own._RUNTIME)]
check("each name the writes make is named by own.RUNTIME", not unknown, unknown[:4])
check("each planted name is there before the uninstall", all(os.path.lexists(p) for p in paths))

code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
check("the uninstall ends with 0, the phone in reach", code == 0, f"{code} {err[-200:]}")
still = [str(p.relative_to(box.root)) for p in paths if os.path.lexists(p)]
check("after the uninstall none of the planted names is left", not still, still[:4])
left = []
for name, top in roots.items():
    if os.path.lexists(top):
        left.append(f"{name}: the folder is still there")
        for dp, dns, fns in os.walk(top):
            for n in dns + fns:
                left.append(os.path.relpath(os.path.join(dp, n), box.root))
check("after the uninstall nothing of ours is left under the top folders", not left, left[:6])
wants = W.home() / ".config/systemd/user/graphical-session.target.wants/pocketside.service"
check("the enable link (graphical-session.target.wants) is taken back too", not os.path.lexists(wants), str(wants))
check("nothing printed names the phone's serial or this computer's key", W.S.SERIAL not in out + err and
      W.TEST_PUB not in out + err)
W.finish(box)
end()
