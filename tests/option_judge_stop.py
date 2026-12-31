#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping judge: switched off while a look runs, and the service stopped while a look runs and after done with
marks; the phone is told judge-stop, the service ends within 5 s, the option is not loaded after a restart with it off,
and the marks (memory only) are gone after a restart."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
from _alerts_key import with_key  # noqa: E402


class Bridge(L.Peer):
    def __init__(self, box, mode="ok", **kw):
        super().__init__(box, who="bridge", **kw)
        self.mode = mode
        self.stops = []
        self.judges = []

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            return {"re": m["id"], "ok": True, "name": "Example phone", "model": "Example 1", "sdk": 37,
                    "width": 1080, "height": 2340, "corner": None, "dialer": None, "can": ["judge"],
                    "failed": [], "battery": 80, "charging": False, "net": "wifi", "sound": False,
                    "zone": "Europe/Example"}
        if do == "judge-stop":
            self.stops.append(m["id"])
            return {"re": m["id"], "ok": True}
        if do == "judge":
            self.judges.append(m.get("body"))
            if self.mode == "hold":
                return None
            text = json.loads(m["body"])["prompt"]
            part = text.rsplit("\nNow: ", 1)[1].split("<turn|>", 1)[0]
            n = sum(1 for line in part.splitlines() if line.startswith("["))
            lines = [f"{i} {'asks' if i == 1 else 'ad'}" for i in range(1, n + 1)]
            probs = []
            for i in range(1, n + 1):
                if i > 1:
                    probs.append(["\n", []])
                probs += [[str(i), []], [" ", []],
                          ["asks" if i == 1 else "ad",
                           [["asks", 0.0 if i == 1 else -3.0], ["ad", -3.0 if i == 1 else 0.0]]]]
            return {"re": m["id"], "ok": True, "content": "\n".join(lines), "probs": probs}
        return super().answer(m)


def connect(box, mode="ok"):
    for _ in range(60):
        try:
            app = L.Peer(box, who="app").dial()
            break
        except OSError:
            time.sleep(0.1)
    else:
        raise AssertionError("the service did not listen again")
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})
    bridge = Bridge(box, mode=mode).dial()
    return app, bridge


def alerts(app):
    app.send(with_key({"type": "alert", "n": 1, "pkg": "com.example.chat", "app": "Chat", "title": "Example One",
                       "text": "Are you free on Friday?", "when": 1_800_000_001, "ver": 1, "clear": True,
                       "reply": False, "open": False}))
    app.send(with_key({"type": "alert", "n": 2, "pkg": "com.example.chat", "app": "Chat", "title": "Example Two",
                       "text": "Another alert", "when": 1_800_000_002, "ver": 1, "clear": True,
                       "reply": False, "open": False}))
    app.send(with_key({"type": "alert", "n": 3, "pkg": "com.example.chat", "app": "Chat", "title": "Example Three",
                       "text": "A third alert", "when": 1_800_000_003, "ver": 1, "clear": True,
                       "reply": False, "open": False}))


def marked(box):
    return any(a.get("mark") is True for a in (box.state() or {}).get("alerts", []))


# 1. service stopped while a look runs: the phone is told to stop, within 5 s
box = L.Box(settings={"on": {"judge": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    app, bridge = connect(box, mode="hold")
    alerts(app)
    L.until(8, lambda: ((box.state() or {}).get("judge") or {}).get("can") == 3)
    L.check("judge is ready", "judge" in (box.state() or {}).get("ready", []))
    r = box.cli("judge")
    L.until(5, lambda: ((box.state() or {}).get("judge") or {}).get("state") == "looking")
    L.check("a look is running before the service stops",
            r.returncode == 0 and (box.state() or {})["judge"]["state"] == "looking")
    started = time.monotonic()
    box.stop()
    took = time.monotonic() - started
    L.check("service stopped while looking ends within 5 s", took < 5.0, round(took, 2))
    L.check("the phone is told judge-stop before the link goes",
            bool(L.until(3, lambda: bridge.stops)), bridge.stops)
finally:
    box.close()

# 2. switched off while a look runs, then the service restarts with it off; no judge loaded or offered
box = L.Box(settings={"on": {"judge": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    app, bridge = connect(box, mode="hold")
    alerts(app)
    L.until(8, lambda: ((box.state() or {}).get("judge") or {}).get("can") == 3)
    box.cli("judge")
    L.until(5, lambda: ((box.state() or {}).get("judge") or {}).get("state") == "looking")
    r = box.cli("option", "judge", "off")
    L.check("switched off while looking: accepted, setting off and a restart asked",
            r.returncode == 0 and "judge is off" in r.stdout and "restarting" in r.stdout
            and json.loads((box.config / "settings.json").read_text())["on"]["judge"] is False,
            (r.returncode, r.stdout))
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switched off while looking: systemd is asked to restart",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
    started = time.monotonic()
    box.stop()
    took = time.monotonic() - started
    L.check("switched off while looking: the service ends within 5 s and the phone is told judge-stop",
            took < 5.0 and bool(L.until(3, lambda: bridge.stops)), (round(took, 2), bridge.stops))
    box.start()
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    ok, mods = box.command(["modules"])
    L.check("after restarting with judge off, its code is not loaded and it has no state key",
            bool(s) and not (ok and "option_judge" in mods) and "judge" not in s.get("ready", [])
            and "judge" not in s, (s and s.get("ready"), mods))
    box.command(["locked", "no"])
    app2, bridge2 = connect(box)
    hello = L.until(5, lambda: next((m for m in bridge2.seen if m.get("do") == "hello"), None))
    L.check("after restart the hello does not name judge",
            bool(hello) and "judge" not in hello.get("options", []), hello)
finally:
    box.close()

# 3. service stopped after done with marks: marks are memory only and gone after a restart
box = L.Box(settings={"on": {"judge": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.command(["locked", "no"])
    app, bridge = connect(box)
    alerts(app)
    L.until(8, lambda: ((box.state() or {}).get("judge") or {}).get("can") == 3)
    box.cli("judge")
    L.until(8, lambda: ((box.state() or {}).get("judge") or {}).get("state") == "done")
    L.check("a look ended and marked a row before the stop", marked(box))
    box.stop()
    box.start()
    box.command(["locked", "no"])
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    app2, bridge2 = connect(box)
    alerts(app2)
    s = box.wait_state(lambda s: len(s.get("alerts") or []) >= 3 and "judge" in (s.get("ready") or []), 8)
    L.check("after a restart the marks are gone and the judge state is idle",
            bool(s) and not any("mark" in a for a in s.get("alerts", []))
            and (s.get("judge") or {}).get("state") is None and (s.get("judge") or {}).get("marked") == 0,
            (s and s.get("alerts"), s and s.get("judge")))
finally:
    box.close()
L.finish()
