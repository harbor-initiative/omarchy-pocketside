#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""On service stop a part's stop() can still ask the alerts app over its live link (the quiet lease) before the
app connection is dropped: the app receives the ask and its answer reaches stop()."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-stop-ask-"))
OPT = ROOT / "lock"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "lock", "title": "Lock", "says": "Lock option.", "phone": False, "app": False, "needs": [],
    "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "import json, os\n"
    "from pathlib import Path\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    def names(self):\n"
    "        return ['lock']\n\n"
    "    async def stop(self):\n"
    "        app = self.svc.part('alerting')\n"
    "        answer = None\n"
    "        if app is not None:\n"
    "            answer = await app.ask('quiet', 1, on=True, **{'for': 120})\n"
    "        (Path(os.environ['FAKE_DIR']) / 'stop.json').write_text(json.dumps({'answer': answer}))\n")


class AppPeer(L.Peer):
    def answer(self, m):
        if m.get("do") == "quiet":
            return {"re": m["id"], "ok": True, "on": True, "for": m.get("for")}
        return super().answer(m)


box = L.Box(settings={"on": {"lock": True}}, patch={"parts.OPTIONS_DIR": str(ROOT)}).start()
app = None
try:
    L.check("the lock option stand-in is loaded and ready", bool(box.wait_state(lambda s: "lock" in (s.get("ready") or []), 8)))
    app = AppPeer(box, who="app").dial()
    app.send({"type": "hello", "can": ["quiet"], "battery": 80, "charging": False})
    L.check("the alerts app is connected", bool(box.wait_state(lambda s: s["phone"]["app"], 8)))
    box.stop()
    result = json.loads((box.fake_dir / "stop.json").read_text()) if (box.fake_dir / "stop.json").exists() else {}
    answer = result.get("answer")
    L.check("during service stop the part's stop() ask reaches the app and its answer comes back",
            isinstance(answer, dict) and answer.get("ok") is True and answer.get("for") == 120, result)
    asks = [m for m in app.seen if m.get("do") == "quiet"]
    L.check("the app received the 120 s quiet lease before the connection was dropped",
            len(asks) == 1 and asks[0].get("on") is True and asks[0].get("for") == 120, asks)
    L.check("the service log has no internal error during stop", "internal error" not in box.log(), box.log()[-300:])
finally:
    if app:
        app.close()
    box.close()
L.finish()
