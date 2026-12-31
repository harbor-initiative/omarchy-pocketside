# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option that is on: its package is loaded and its names are ready; the phone is told of it at the greeting;
switching it off or on asks systemd to restart the service after the answer."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

import tempfile
root = L.make_options(tempfile.mkdtemp(prefix="options-"))
spec = root / "lock" / "option.json"
d = json.loads(spec.read_text())
d["phone"] = True
spec.write_text(json.dumps(d))
box = L.Box(settings={"on": {"lock": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(root)}).start()
try:
    s = box.wait_state(lambda s: "lock" in s["ready"], 8)
    L.check("an option that is on: its name is ready", bool(s))
    ok, mods = box.command(["modules"])
    L.check("an option that is on: its package is loaded", ok and "option_lock" in mods, mods)
    ok, text = box.command(["lockdemo"])
    L.check("an option's own command is answered", ok and text == "lock answer", text)
    p = L.Peer(box).dial()
    box.wait_state(lambda s: s["phone"]["bridge"], 8)
    hello = [m for m in p.seen if m.get("do") == "hello"]
    L.check("the greeting tells the phone which options are loaded", bool(hello) and hello[0].get("options") == ["lock"],
            hello and hello[0].get("options"))
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    r = box.cli("option", "lock", "off")
    L.check("switching an option off: exit 0 and says it is restarting", r.returncode == 0
            and "restarting" in r.stdout, r.stdout)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching off asks systemd to restart the unit, without blocking",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
    L.check("the setting is written", json.loads((box.config / "settings.json").read_text())["on"]["lock"] is False)
    L.check("the log says why it restarts", "restarting itself after a change of lock" in box.log())
finally:
    box.close()
L.finish()
