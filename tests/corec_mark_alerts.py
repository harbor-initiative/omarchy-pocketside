# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A part's mark_alert gives its alert row "mark": true only while unlocked; absent while locked and after clear;
a throwing hook marks nothing and is a part_fault."""
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
from _alerts_key import with_key  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="corec-mark-alerts-"))
OPT = ROOT / "judge"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "judge", "title": "What needs me?", "says": "Marks alerts that may need you.", "phone": False,
    "app": False, "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('judgedemo',)\n"
    "    def __init__(self, svc):\n"
    "        super().__init__(svc)\n"
    "        self.throw = False\n"
    "    def mark_alert(self, alert):\n"
    "        if self.throw:\n"
    "            raise ValueError('made to fail')\n"
    "        return alert.get('title') == 'Marked'\n"
    "    def command(self, cmd, said):\n"
    "        if cmd == ['judgedemo']:\n"
    "            self.throw = not self.throw\n"
    "            return True, ''\n"
    "        return super().command(cmd, said)\n"
    "    def state(self):\n"
    "        return {'judge': {'throw': self.throw}}\n")


def alert(n, title, text):
    return with_key({"type": "alert", "n": n, "pkg": "com.example.chat", "app": "Chat", "title": title,
                     "text": text, "when": 1_800_000_000 + n, "ver": 1, "clear": True, "reply": False,
                     "open": False})


def row(box, text):
    for x in (box.state() or {}).get("alerts") or []:
        if x.get("text") == text:
            return x
    return None


box = L.Box(settings={"on": {"judge": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py"),
                                                         "screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    box.command(["locked", "no"])
    app = L.Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})
    time.sleep(0.2)

    app.send(alert(1, "Marked", "Needs you"))
    app.send(alert(2, "Plain", "Just news"))
    L.check("both alert rows are shown", L.until(5, lambda: row(box, "Needs you") and row(box, "Just news")))
    marked, plain = row(box, "Needs you"), row(box, "Just news")
    L.check("a part's mark_alert gives its alert row mark true",
            marked is not None and marked.get("mark") is True, marked)
    L.check("an unmarked alert row has no mark key", plain is not None and "mark" not in plain, plain)

    box.cli("locked", "yes")
    L.until(5, lambda: (box.state() or {}).get("locked") is True)
    state = box.state() or {}
    L.check("no alert row carries a mark while locked",
            all("mark" not in x for x in state.get("alerts") or []),
            state.get("alerts"))
    box.cli("locked", "no")
    L.check("unlocked again the mark is present", L.until(5, lambda: (row(box, "Needs you") or {}).get("mark") is True))

    box.command(["alerts", "clear"])
    L.until(5, lambda: not ((box.state() or {}).get("alerts") or []))
    app.send(alert(3, "Plain", "After clear"))
    L.until(5, lambda: row(box, "After clear"))
    after = row(box, "After clear")
    L.check("after clear no row carries a mark key", after is not None and "mark" not in after, after)

    box.command(["judgedemo"])
    app.send(alert(4, "Marked", "Throwing"))
    L.until(5, lambda: row(box, "Throwing"))
    thrown = row(box, "Throwing")
    L.check("a throwing mark_alert marks nothing", thrown is not None and "mark" not in thrown, thrown)
    L.until(5, lambda: "judge failed in mark_alert (ValueError)" in box.log())
    L.check("a throwing mark_alert is a part_fault", "judge failed in mark_alert (ValueError)" in box.log(),
            box.log()[-300:])
    app.close()
finally:
    box.close()
L.finish()
