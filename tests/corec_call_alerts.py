# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""When a part takes calls, a call alert's pop-up is not shown as an alert card, it is marked told and noted, and
the alert row stays; without one it pops as before; a throwing takes_call is a part_fault and counts as False."""
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
from _alerts_key import key_of, with_key  # noqa: E402
import common  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="corec-call-alerts-"))
OPT = ROOT / "calls"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "calls", "title": "Calls", "says": "Calls on this computer.", "phone": False, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('callsdemo',)\n"
    "    def __init__(self, svc):\n"
    "        super().__init__(svc)\n"
    "        self.mode = 'false'\n"
    "    def takes_call(self):\n"
    "        if self.mode == 'throw':\n"
    "            raise ValueError('made to fail')\n"
    "        return self.mode == 'true'\n"
    "    def command(self, cmd, said):\n"
    "        if len(cmd) == 2 and cmd[0] == 'callsdemo':\n"
    "            self.mode = cmd[1]\n"
    "            return True, ''\n"
    "        return super().command(cmd, said)\n"
    "    def state(self):\n"
    "        return {'calls': {'mode': self.mode}}\n")


def alert(n, text, pkg="com.example.dialer"):
    return with_key({"type": "alert", "n": n, "pkg": pkg, "app": "Phone", "title": "Example caller",
                     "text": text, "when": 1_800_000_000 + n, "ver": 1, "category": "call", "clear": True,
                     "reply": False, "open": False})


def rows(box, name):
    p = box.fake_dir / name
    if not p.exists():
        return []
    text = p.read_text()
    out = []
    for x in text[: text.rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def shown(box, body):
    return [r for r in rows(box, "notify.log") if r["body"] == body]


box = L.Box(settings={"on": {"calls": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py"),
                                                         "screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
try:
    box.command(["locked", "no"])
    app = L.Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})
    time.sleep(0.2)

    second = alert(2, "Call two")
    app.send(alert(1, "Call one"))
    L.until(5, lambda: shown(box, "Call one"))
    L.check("with no part that takes calls, a call alert pops as before",
            [r["app"] for r in shown(box, "Call one")] == [common.PHONE["name"]], shown(box, "Call one"))

    ok, _ = box.command(["callsdemo", "true"])
    L.check("the test part takes calls", ok)
    app.send(second)
    L.until(5, lambda: any(x.get("text") == "Call two" for x in (box.state() or {}).get("alerts") or []))
    time.sleep(0.5)
    L.check("with a part that takes calls, no alert pop-up is shown for the call alert",
            not shown(box, "Call two"), shown(box, "Call two"))
    state = box.state() or {}
    L.check("the alert row stays in the list", any(x.get("text") == "Call two" for x in state.get("alerts") or []),
            state.get("alerts"))
    told_file = box.run_dir / "pocketside" / "told.json"
    told = json.loads(told_file.read_text()) if told_file.exists() else {}
    L.check("the suppressed call alert was marked told and noted", key_of(second) in (told.get("told") or []),
            (key_of(second), told))

    ok, _ = box.command(["callsdemo", "throw"])
    L.check("the test part is made to throw", ok)
    app.send(alert(3, "Call three"))
    L.until(5, lambda: shown(box, "Call three"))
    L.check("a throwing takes_call leaves the alert pop-up", bool(shown(box, "Call three")),
            shown(box, "Call three"))
    L.until(5, lambda: "calls failed in takes_call (ValueError)" in box.log())
    L.check("a throwing takes_call is a part_fault", "calls failed in takes_call (ValueError)" in box.log(),
            box.log()[-300:])
    app.close()
finally:
    box.close()
L.finish()
