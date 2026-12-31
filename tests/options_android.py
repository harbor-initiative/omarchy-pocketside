# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option's `android` range: an option the phone's API level leaves out is not loaded and is named as impossible on
this phone, not as broken; so is an option that needs it. The next greeting does not offer them, a new run that knows
the level does not load them, and a level that fits again loads them."""
import json
import socket
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def accepts(port):
    try:
        socket.create_connection(("127.0.0.1", port), 1).close()
        return True
    except OSError:
        return False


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


root = L.make_options(tempfile.mkdtemp(prefix="options-android-"))
for folder in root.iterdir():
    d = json.loads((folder / "option.json").read_text())
    d["phone"] = True
    (folder / "option.json").write_text(json.dumps(d))
spec = root / "lock" / "option.json"
d = json.loads(spec.read_text())
d["android"] = [36, 37]                # the stand-in phones say 35, then 36
spec.write_text(json.dumps(d))

ON = {"lock": True, "apps": True, "add": True}
box = L.Box(settings={"on": ON}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(root)})
(box.config / "phone.json").write_text(json.dumps({"serial": "EXAMPLE0001", "model": "Example 1"}))   # setup's pairing
box.start()
try:
    s = box.wait_state(lambda s: "lock" in s["ready"] and "apps" in s["ready"], 8)
    L.check("before any greeting, every option loads: every level fits until the phone has said its own", bool(s))
    p = greeting(box, 35)
    s = box.wait_state(lambda s: sorted(s.get("impossible", [])) == ["apps", "lock"], 8)
    L.check("a greeting of level 35: lock and apps (which needs lock) are impossible on this phone", bool(s),
            s and s.get("impossible"))
    L.check("they are not ready, and not broken", bool(s) and not {"lock", "apps"} & set(s["ready"])
            and not {"lock", "apps"} & set(s["broken"]))
    L.check("add (no range) stays ready", bool(s) and "add" in s["ready"])
    ok, text = box.command(["lockdemo"])
    L.check("lock's command is not taken", not ok, text)
    L.check("the log says lock is not possible", "option lock is not possible on this phone" in box.log())
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    q = L.Peer(box).dial()
    box.wait_state(lambda s: s["phone"]["bridge"], 8)
    hello = [m for m in q.seen if m.get("do") == "hello"]
    L.check("the next greeting offers only the options this phone can run",
            bool(hello) and hello[0].get("options") == ["add"], hello and hello[0].get("options"))
    q.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    r = box.cli("option", "lock", "on")
    L.check("switching an impossible option on is refused, with one sentence", r.returncode == 1
            and r.stdout.strip() == "lock isn't possible on this phone.", r.stdout)

    kept = json.loads((box.config / "phone.json").read_text())
    L.check("the level is kept in phone.json, the other keys with it", kept.get("sdk") == 35
            and kept.get("serial") == "EXAMPLE0001" and kept.get("model") == "Example 1", kept)
    box.stop()
    box.proc = None
    box.start()
    s = box.wait_state(lambda s: s is not None and sorted(s.get("impossible", [])) == ["apps", "lock"], 8)
    L.check("a new run that knows the level: lock and apps are impossible before any greeting", bool(s))
    ok, mods = box.command(["modules"])
    L.check("a new run that knows the level: neither is loaded", ok and "option_lock" not in mods
            and "option_apps" not in mods, mods)
    L.check("add is loaded", bool(s) and "add" in s["ready"])

    L.until(8, lambda: accepts(box.port))      # the state can be written before the listener is bound
    p = greeting(box, 36)
    s = box.wait_state(lambda s: "lock" in s.get("ready", []) and "apps" in s.get("ready", [])
                       and not s.get("impossible"), 8)
    L.check("a greeting of level 36: lock and apps fit again and load", bool(s), s and s.get("ready"))
    kept = json.loads((box.config / "phone.json").read_text())
    L.check("a greeting of level 36 is written to phone.json too", kept.get("sdk") == 36
            and kept.get("serial") == "EXAMPLE0001", kept)
    p.close()
finally:
    box.close()
L.finish()
