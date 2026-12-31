# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts app left out at setup (the setting `alerts` false): no need about the app, and `alerts_out` in the state,
until the app connects; then alerts work as always and `alerts_out` is gone. A control computer with the setting on and
the app's certificate missing is asked for the app. A stand-in phone, real TLS, a notification stand-in. No real
session bus, no desktop, no phone."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
from _lib import Box, Peer  # noqa: E402
from _alerts_key import with_key  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")


def without_app_cert(box):
    """The app's certificate taken away, as when the app was left out at setup. Returns the bytes taken."""
    path = box.config / "link" / "app.crt"
    kept = path.read_bytes()
    path.unlink()
    return kept


def publish(box):
    """A state write: the lock changes, and the service publishes at once."""
    box.command(["locked", "yes"])
    box.command(["locked", "no"])


def rows(box, name):
    """Only the lines that end: the stand-in appends to the file while the test reads it, so the last piece may
    be a record still being written."""
    p = box.fake_dir / name
    if not p.exists():
        return []
    text = p.read_text()
    out = []
    for x in text[: text.rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError as e:
            raise ValueError(f"{name}: a finished line is not JSON: {x[:80]!r}") from e
    return out


box = Box(settings={"alerts": False}, stand_ins={"bus": STAND}).start()
try:
    box.command(["locked", "no"])
    kept = without_app_cert(box)
    publish(box)
    state = L.until(5, lambda: (box.state() or {}).get("alerts_out") is True and box.state())
    L.check("left out: the state says alerts_out, and asks nothing about the app",
            bool(state) and state.get("alerts_out") is True and "app_missing" not in json.dumps(state.get("needs")),
            (state or {}).get("needs"))

    ready = state.get("ready") or []
    L.check("left out: the bar is offered no alerts, pause or replies name",
            not {"alerts", "pause", "replies"} & set(ready), ready)
    pause = box.command(["alerts", "pause", "1h"])
    silence = box.command(["silence", "com.example.chat", "on"])
    calm = "Alerts are left out. Put them in with: pocketside setup app"
    L.check("left out: pause and a silenced app's command say one calm sentence",
            pause == (False, calm) and silence == (False, calm), (pause, silence))

    (box.config / "link" / "app.crt").write_bytes(kept)      # the app comes after all
    app = Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    gone = L.until(5, lambda: box.state() is not None and "alerts_out" not in box.state())
    L.check("the app connected: alerts_out is gone and alerts work as always",
            bool(gone) and "alerts_out" not in box.state(), (box.state() or {}).get("alerts_out"))

    before = len(rows(box, "notify.log"))
    app.send({"type": "synced", "ids": []})
    app.send(with_key({"type": "alert", "n": 1, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
                       "text": "Lunch?", "when": 1_800_000_001, "ver": 1, "chat": "c1", "reply": False,
                       "clear": True, "open": False}))
    shown = L.until(5, lambda: len(rows(box, "notify.log")) > before)
    L.check("an alert from the app that came after all is shown", bool(shown)
            and "Chat \u00b7 Ana" in rows(box, "notify.log")[before]["summary"], rows(box, "notify.log")[before:])
    app.close()
finally:
    box.close()

# the control: the setting on, the app's certificate missing: the app is asked for, and there is no alerts_out
control = Box(settings={"alerts": True}, stand_ins={"bus": STAND}).start()
try:
    control.command(["locked", "no"])
    without_app_cert(control)
    publish(control)
    asked = L.until(5, lambda: "app_missing" in json.dumps((control.state() or {}).get("needs")))
    L.check("the control, with the setting on and no app: the app is asked for, with no alerts_out",
            bool(asked) and "alerts_out" not in (control.state() or {}), (control.state() or {}).get("needs"))
finally:
    control.close()
L.finish()
