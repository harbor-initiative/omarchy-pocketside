# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option's programs and range: switching on an option whose program is not on this computer is refused with the
program and its package named; a range given as null is not a range, so the option is broken; an option broken
on each reading is listed once."""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def switch_refused_with_program():
    root = L.make_options(tempfile.mkdtemp(prefix="option-programs-"))
    spec = root / "add" / "option.json"
    d = json.loads(spec.read_text())
    d["programs"], d["packages"] = ["nosuchprog_example"], ["example-package"]
    spec.write_text(json.dumps(d))
    box = L.Box(patch={"parts.OPTIONS_DIR": str(root)}).start()
    try:
        r = box.cli("option", "add", "on")
        L.check("a program that is missing: switching the option on is refused, with the program and its package",
                r.returncode == 1 and "nosuchprog_example" in r.stdout and "example-package" in r.stdout, r.stdout)
        L.check("a program that is missing: the option is not on",
                not ((box.state() or {}).get("on") or {}).get("add"), (box.state() or {}).get("on"))
    finally:
        box.close()


def null_range_is_broken():
    root = L.make_options(tempfile.mkdtemp(prefix="option-null-"))
    spec = root / "add" / "option.json"
    d = json.loads(spec.read_text())
    d["android"] = None
    spec.write_text(json.dumps(d))
    box = L.Box(settings={"on": {"add": True}}, patch={"parts.OPTIONS_DIR": str(root)}).start()
    try:
        s = box.wait_state(lambda s: "add" in s.get("broken", []), 8)
        L.check("a range given as null: the option is broken, not loaded", bool(s), (box.state() or {}).get("broken"))
    finally:
        box.close()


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


def broken_listed_once():
    root = L.make_options(tempfile.mkdtemp(prefix="option-once-"))
    spec = root / "add" / "option.json"
    d = json.loads(spec.read_text())
    d["android"] = [36, 37]
    spec.write_text(json.dumps(d))
    box = L.Box(settings={"on": {"add": True}}, patch={"parts.OPTIONS_DIR": str(root)}).start()
    try:
        def visit(level):
            p = greeting(box, level)
            box.wait_state(lambda s: s["phone"]["bridge"], 8)
            time.sleep(1)
            p.close()
            box.wait_state(lambda s: not s["phone"]["bridge"], 8)
        visit(35)                                       # add is not possible on this level
        spec.write_text(json.dumps({"name": "nope", "needs": [], "programs": [], "android": [36, 37]}))
        visit(36)                                       # back on the phone, and it cannot be read: broken
        visit(35)
        visit(36)                                       # and again: listed once
        broken = (box.state() or {}).get("broken", [])
        L.check("an option broken each time it comes back is listed once", broken.count("add") == 1, broken)
    finally:
        box.close()


switch_refused_with_program()
null_range_is_broken()
broken_listed_once()
L.finish()
