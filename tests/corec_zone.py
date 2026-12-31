# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Link.zone keeps the phone's zone from its greeting (a string of 1 to 64 chars, no control), becomes None on a
number, long string or control, is not in state.phone, and is cleared when the link is lost."""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import link  # noqa: E402


class FakeParts:
    def each(self, *a):
        return []


svc = SimpleNamespace(parts=FakeParts(), publish=lambda: None)
ln = link.Link(svc)
for good in ("Europe/Paris", "UTC", "A" * 64):
    ln.said_name({"name": "Example phone", "zone": good})
    L.check(f"a good zone {good[:16]!r} is kept", ln.zone == good, ln.zone)
for bad in (5, True, [], "A" * 65, "", "Europe\x07/Paris", "Europe/Paris\n", "Europe\u202e/Paris"):
    ln.said_name({"name": "Example phone", "zone": bad})
    L.check(f"a bad zone {bad if not isinstance(bad, str) else repr(bad)[:24]} becomes None", ln.zone is None, ln.zone)

# integration: the greeting keeps it in Link.zone (not state.phone) and a lost link clears it
ROOT = Path(tempfile.mkdtemp(prefix="corec-zone-"))
OPT = ROOT / "battery"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "battery", "title": "Zone probe", "says": "The zone probe.", "phone": False, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    def state(self):\n"
    "        return {'zone_probe': self.svc.link.zone}\n")
box = L.Box(settings={"on": {"battery": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()


class ZPeer(L.Peer):
    def __init__(self, box, zone, **kw):
        super().__init__(box, **kw)
        self.zone = zone

    def answer(self, m):
        if m.get("do") == "hello":
            r = super().answer(m)
            r["zone"] = self.zone
            return r
        return super().answer(m)


try:
    p = ZPeer(box, "America/New_York").dial()
    s = box.wait_state(lambda s: s.get("zone_probe") == "America/New_York", 8)
    L.check("the greeting's zone is kept in Link.zone", bool(s), box.state() and box.state().get("zone_probe"))
    L.check("the zone is not in the state's phone block", bool(s) and "zone" not in s.get("phone", {}),
            s and s.get("phone"))
    p.close()
    s = box.wait_state(lambda s: s.get("zone_probe") is None, 8)
    L.check("a lost link clears Link.zone", bool(s), box.state() and box.state().get("zone_probe"))
finally:
    box.close()
L.finish()
