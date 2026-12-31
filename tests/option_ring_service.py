# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The ring option on the computer: ready only while the alerts app can ring; ring on/off asks the app with one
bool field; the ringing message drives the state; no app, refusal, no answer, older app and left-out app each get
their sentence; the computer lock does not stop it; a lost app ends the state."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

NO_PHONE = "Can't reach your phone."
FAILED = "Your phone didn't ring. Try again."
OLD = "Your phone's copy of Pocketside needs an update. Run pocketside update."
LEFT_OUT = "Find my phone needs Pocketside's app on your phone. Put it in with: pocketside setup app"


class App(L.Peer):
    def __init__(self, box, can=None, **kw):
        super().__init__(box, who="app", **kw)
        self.can = list(["ring"] if can is None else can)
        self.rings = []
        self.mode = "ok"

    def hello(self):
        self.dial()
        self.send({"type": "hello", "can": self.can, "battery": 80, "charging": False})
        L.until(5, lambda: any(m.get("do") == "hello" for m in self.seen))
        return self

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "ring":
            self.rings.append(m)
            if self.mode == "silent":
                return None
            if self.mode == "refuse":
                return {"re": m["id"], "ok": False, "error": "off"}
            return {"re": m["id"], "ok": True}
        return super().answer(m)


def popups(box):
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def connect(box, wait_ready=True, **kw):
    app = App(box, **kw).hello()
    if wait_ready and not box.wait_state(lambda s: "ring" in (s.get("ready") or []), 8):
        raise AssertionError(("ring not ready", box.state() and box.state().get("ready")))
    return app


box = L.Box(settings={"on": {"ring": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("on", {}).get("ring") is True and "ring" not in s.get("broken", []), 8)
    L.check("on: ring loads", bool(s), s and s.get("broken"))
    L.check("on: without the app, ring is not ready", bool(s) and "ring" not in s["ready"], s and s.get("ready"))
    r = box.cli("ring", "on")
    L.check("on: without the app, ring on says Can't reach your phone.",
            r.returncode == 1 and r.stdout.strip() == NO_PHONE, (r.returncode, r.stdout))

    app = connect(box)
    s = box.wait_state(lambda s: "ring" in s["ready"], 5)
    L.check("ready names ring once the app can ring; state holds ringing false",
            bool(s) and s.get("ring") == {"ringing": False}, s and s.get("ring"))
    hello = next((m for m in app.seen if m.get("do") == "hello" and "options" in m), None)
    L.check("the hello to the app names ring", bool(hello) and "ring" in hello.get("options", []), hello)

    r = box.cli("ring", "on")
    m = L.until(5, lambda: next((x for x in app.rings if x.get("on") is True), None))
    L.check("ring on asks the app with on true and no other field",
            r.returncode == 0 and bool(m) and set(m) == {"id", "do", "on"} and m["on"] is True, (r.returncode, m))
    app.send({"type": "ringing", "on": True})
    L.check("the app's ringing true stands in the state",
            bool(box.wait_state(lambda s: s.get("ring") == {"ringing": True}, 5)))
    r = box.cli("ring", "off")
    m2 = L.until(5, lambda: next((x for x in reversed(app.rings) if x.get("on") is False), None))
    L.check("ring off asks the app with on false", r.returncode == 0 and bool(m2) and m2["on"] is False,
            (r.returncode, m2))
    app.send({"type": "ringing", "on": False})
    L.check("the app's ringing false clears the state",
            bool(box.wait_state(lambda s: s.get("ring") == {"ringing": False}, 5)))

    # refused by the app: the person sees the failure sentence, and nothing is ringing
    app.mode = "refuse"
    before = len(popups(box))
    r = box.cli("ring", "on")
    said = L.until(5, lambda: next((x for x in popups(box)[before:] if x["body"] == FAILED), None))
    L.check("a refused ring says Your phone didn't ring. Try again.",
            r.returncode == 0 and bool(said) and box.state().get("ring") == {"ringing": False},
            (r.returncode, said, box.state() and box.state().get("ring")))
    app.mode = "ok"

    # no answer: the app goes away while the request waits
    app.mode = "silent"
    before = len(popups(box))
    r = box.cli("ring", "on")
    L.until(5, lambda: any(x.get("on") is True for x in app.rings[-1:]))
    app.close()
    said = L.until(5, lambda: next((x for x in popups(box)[before:] if x["body"] == FAILED), None))
    L.check("no answer while ringing says Your phone didn't ring. Try again. and clears the state",
            r.returncode == 0 and bool(said)
            and bool(box.wait_state(lambda s: s.get("ring") == {"ringing": False}, 5))
            and "ring" not in (box.state() or {}).get("ready", []),
            (r.returncode, said, box.state() and (box.state().get("ring"), box.state().get("ready"))))
    L.check("a lost app says Can't reach your phone.",
            box.cli("ring", "off").stdout.strip() == NO_PHONE)

    # locked computer: ring still sends and the state may stand
    box.cli("locked", "no")
    app = connect(box)
    box.cli("locked", "yes")
    r = box.cli("ring", "on")
    m = L.until(5, lambda: next((x for x in app.rings if x.get("on") is True), None))
    app.send({"type": "ringing", "on": True})
    L.check("while the computer is locked, ring on is sent and ringing stands in the state",
            r.returncode == 0 and bool(m) and bool(box.wait_state(lambda s: s.get("ring") == {"ringing": True}, 5)),
            (r.returncode, m, box.state() and box.state().get("ring")))
    box.cli("locked", "no")
    app.send({"type": "ringing", "on": False})

    # older app part: not ready and the phone_old sentence
    app.close()
    L.until(5, lambda: "ring" not in (box.state() or {}).get("ready", []))
    old = connect(box, can=["share"], wait_ready=False)
    r = box.cli("ring", "on")
    L.check("an older app without ring: not ready and the core phone_old sentence",
            r.returncode == 1 and r.stdout.strip() == OLD and "ring" not in (box.state() or {}).get("ready", [])
            and old.rings == [], (r.returncode, r.stdout, old.rings))
    old.close()
finally:
    box.close()

# app left out at setup: stays on, not ready, commands answer the documented sentence
box = L.Box(settings={"alerts": False, "on": {"ring": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("on", {}).get("ring") is True and "ring" not in s.get("broken", []), 8)
    r = box.cli("ring", "on")
    L.check("with the app left out, ring stays on but is not ready and answers the documented sentence",
            bool(s) and "ring" not in s["ready"] and r.returncode == 1 and r.stdout.strip() == LEFT_OUT,
            (r.returncode, r.stdout, s and s.get("ready")))
finally:
    box.close()
L.finish()
