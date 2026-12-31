# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The first line of a connection: no protocol number counts as 0; another number keeps the link with pings only:
a lower one says phone_old, a higher one says service_old, this computer's copy being the old one; a bad first line
is refused; the same number with another version works and offers the
update calmly; an app without its part is refused."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box().start()
try:
    nop = json.dumps({"v": 1, "who": "bridge", "stream": "control", "boot": "x", "version": "0.1.0"}).encode() + b"\n"
    p = L.Peer(box, first=nop).dial()
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "phone_old", 8)
    L.check("no protocol number: the link is kept and needs says phone_old", bool(s))
    L.until(4, lambda: any(m.get("do") == "ping" for m in p.seen))
    verbs = [m.get("do") for m in p.seen]
    L.check("no protocol number: only pings, no hello", "ping" in verbs and "hello" not in verbs, verbs)
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    p = L.Peer(box, proto=99).dial()
    L.until(4, lambda: any(m.get("do") == "ping" for m in p.seen))
    verbs = [m.get("do") for m in p.seen]
    L.check("another protocol number: only pings, no hello", "hello" not in verbs and "ping" in verbs, verbs)
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "service_old", 8)
    L.check("a higher protocol number: needs says service_old, with its own sentence, to finish the update",
            bool(s) and s["needs"]["text"] == "This computer's copy of Pocketside is older than your phone's. "
            "Finish the update." and s["needs"]["action"] == "update", s and s.get("needs"))
    L.check("another protocol number: the log names both numbers", "the phone speaks protocol 99, this copy speaks 1"
            in box.log())
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    p = L.Peer(box, first=b"this is not json\n").dial()
    L.until(5, lambda: "refused a connection: bad_first_line" in box.log())
    L.check("a bad first line: refused", "refused a connection: bad_first_line" in box.log())
    p.close()

    p = L.Peer(box, version="0.0.9").dial()
    s = box.wait_state(lambda s: s["phone"]["bridge"], 8)
    L.check("the same protocol with another version: the helper works", bool(s))
    L.check("the same protocol with another version: hello is sent", any(m.get("do") == "hello" for m in p.seen))
    L.check("the same protocol with another version: an update is offered calmly",
            (s.get("needs") or {}).get("action") == "update")
    p.close()
finally:
    box.close()

box = L.Box(broken=["alerting"]).start()
try:
    p = L.Peer(box, who="app").dial()
    L.until(5, lambda: "refused a connection: app_not_served" in box.log())
    L.check("an app with no alerts part: refused", "refused a connection: app_not_served" in box.log())
    p.close()
finally:
    box.close()
L.finish()
