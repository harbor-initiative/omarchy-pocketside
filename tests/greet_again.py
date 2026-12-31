# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A greeting that names a level which changes what loads: the phone is told the new list once more, and that is
all. A greeting that changes nothing is answered once. Before a level is known, everything that is on loads."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def greeting(box, level):
    """A stand-in phone that says API level `level` in its greeting."""
    p = L.Peer(box)
    answer = p.answer

    def said(m):
        r = answer(m)
        if r and m.get("do") == "hello":
            r["sdk"] = level
        return r
    p.answer = said
    return p.dial()


def hellos(p):
    return [m.get("options") for m in p.seen if m.get("do") == "hello"]


root = L.make_options(tempfile.mkdtemp(prefix="greet-again-"))
for folder in root.iterdir():
    d = json.loads((folder / "option.json").read_text())
    d["phone"] = True
    (folder / "option.json").write_text(json.dumps(d))
spec = root / "lock" / "option.json"
d = json.loads(spec.read_text())
d["android"] = [36, 37]
spec.write_text(json.dumps(d))

ON = {"lock": True, "apps": True, "add": True}
box = L.Box(settings={"on": ON}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(root)}).start()
try:
    s = box.wait_state(lambda s: "lock" in s["ready"] and "apps" in s["ready"], 8)
    L.check("before any greeting, every option that is on loads", bool(s))

    p = greeting(box, 35)
    s = box.wait_state(lambda s: sorted(s.get("impossible", [])) == ["apps", "lock"], 8)
    L.check("a greeting of level 35 makes lock and apps impossible", bool(s))
    L.check("the phone is told the list before the level, then the new list, once: exactly two hellos",
            hellos(p) == [["add", "apps", "lock"], ["add"]], hellos(p))
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    p = greeting(box, 35)
    s = box.wait_state(lambda s: s["phone"]["bridge"], 8)
    L.until(4, lambda: len(hellos(p)) >= 1)
    L.check("the same level again changes nothing: one hello, no second", hellos(p) == [["add"]], hellos(p))
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    p = greeting(box, 36)
    box.wait_state(lambda s: s["phone"]["bridge"], 8)
    s = box.wait_state(lambda s: "lock" in s["ready"] and "apps" in s["ready"] and not s.get("impossible"), 8)
    L.check("a level that fits again loads lock and apps; the phone is told that list once more",
            bool(s) and hellos(p) == [["add"], ["add", "apps", "lock"]], hellos(p))
    p.close()
finally:
    box.close()
L.finish()
