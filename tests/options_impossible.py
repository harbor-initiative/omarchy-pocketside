# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`impossible` covers every option of this copy, on or off, from the start: an option the phone's level leaves out
cannot be switched on (refused before anything is written), and switching it off always works, even when an option
that is impossible needs it (an option this phone cannot run holds nothing up)."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

root = L.make_options(tempfile.mkdtemp(prefix="options-impossible-"))
spec = root / "lock" / "option.json"
d = json.loads(spec.read_text())
d["android"] = [36, 37]                # the phone says 35: lock is out of range, and apps needs it
spec.write_text(json.dumps(d))

ON = {"lock": True, "apps": True, "add": True}
box = L.Box(settings={"on": ON}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(root)})
(box.config / "phone.json").write_text(json.dumps({"serial": "EXAMPLE0001", "model": "Example 1", "sdk": 35}))
box.start()
try:
    s = box.wait_state(lambda s: sorted(s.get("impossible", [])) == ["apps", "lock"], 8)
    L.check("at the start, the level is known from phone.json: lock and apps are impossible", bool(s),
            s and s.get("impossible"))
    L.check("they are named as impossible while they are on, and not as broken",
            bool(s) and not set(s["broken"]) & {"lock", "apps"})
    settings_file = box.config / "settings.json"
    before = settings_file.read_text()

    ok, text = box.command(["option", "apps", "on"])
    L.check("an option that is impossible cannot be switched on: refused, with one sentence",
            not ok and text == "apps isn't possible on this phone.", text)
    L.check("the refusal writes nothing: settings.json is as it was", settings_file.read_text() == before)

    off = box.cli("option", "lock", "off")
    L.check("lock is impossible and on: switching it off works, although apps (impossible) needs it",
            off.returncode == 0 and "lock is off" in off.stdout, off.stdout)
    L.check("the off was written", json.loads(settings_file.read_text())["on"]["lock"] is False)
    off = box.cli("option", "apps", "off")
    L.check("apps is impossible and on: switching it off works", off.returncode == 0, off.stdout)
    L.check("both are off in settings", json.loads(settings_file.read_text())["on"]["apps"] is False)

    box.stop()                             # the restart that the service asks for: a new run reads the settings
    box.proc = None
    box.start()
    s = box.wait_state(lambda s: s.get("on", {}).get("apps") is False, 8)
    L.check("an option that is off and impossible is still named as impossible: the bar can grey it",
            bool(s) and sorted(s.get("impossible", [])) == ["apps", "lock"] and s["on"]["lock"] is False,
            s and s.get("impossible"))

    ok, text = box.command(["option", "lock", "on"])
    L.check("lock, off and impossible, is refused on the same grounds", not ok
            and text == "lock isn't possible on this phone.", text)
finally:
    box.close()

# the same level with both options off: they are impossible all the same, and cannot be switched on
off_box = L.Box(settings={"on": {"add": True, "search": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                patch={"parts.OPTIONS_DIR": str(root)})
(off_box.config / "phone.json").write_text(json.dumps({"serial": "EXAMPLE0001", "model": "Example 1", "sdk": 35}))
off_box.start()
try:
    s = off_box.wait_state(lambda s: sorted(s.get("impossible", [])) == ["apps", "lock"], 8)
    L.check("options that are off are impossible too, from the start", bool(s), s and s.get("impossible"))
    before = (off_box.config / "settings.json").read_text()
    ok, text = off_box.command(["option", "lock", "on"])
    L.check("an option that is off and impossible cannot be switched on: refused, with one sentence",
            not ok and text == "lock isn't possible on this phone.", text)
    L.check("the refusal writes nothing", (off_box.config / "settings.json").read_text() == before)

    ok, text = off_box.command(["option", "search", "on"])
    L.check("an option whose option.json cannot be read is refused, not switched",
            not ok and text == "search can't be read, so it can't be turned on.", text)
    (off_box.fake_dir / "hold").write_text("")
    before = (off_box.config / "settings.json").read_text()
    ok, text = off_box.command(["option", "add", "off"])
    L.check("while a file is being sent an option is not changed: refused, with the sentence",
            not ok and text == "A file is being sent: wait for it to finish.", text)
    L.check("that refusal writes nothing", (off_box.config / "settings.json").read_text() == before)
    (off_box.fake_dir / "hold").unlink()
    ok, text = off_box.command(["option", "add", "off"])
    L.check("when nothing holds it, add is switched off, though a broken option is on and needs nothing of it",
            ok and json.loads((off_box.config / "settings.json").read_text())["on"]["add"] is False, text)
finally:
    off_box.close()
L.finish()
