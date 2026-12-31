# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Do Not Disturb through the real service, with the shell's rule in the notification stand-in: while the shell's file
says Do Not Disturb, a call's card is shown under the name "omarchy-action", an ordinary card is held and not sent,
and it is shown when Do Not Disturb ends. Without Do Not Disturb every card carries the phone's name. No real session
bus, desktop or phone: the box has its own home and stand-ins."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
from _lib import Box, Peer  # noqa: E402
from _alerts_key import with_key  # noqa: E402
import common  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")


def alert(n, title="Ana", text="Lunch at noon?", pkg="com.example.chat", **more):
    return with_key({"type": "alert", "n": n, "pkg": pkg, "app": "Chat", "title": title, "text": text,
            "when": 1_800_000_000 + n, "ver": 1, "chat": "c1", "reply": False, "clear": True, "open": False, **more})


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


def shown(box, body):
    return [r for r in rows(box, "notify.log") if r["body"] == body]


def set_dnd(box, on):
    f = box.home / ".local/state/omarchy/notifications/quiet.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dnd": on}))
    time.sleep(0.5)                         # the service watches the file: it is read at once, this only waits for it


box = Box(settings={"on": {"codes": True, "replies": True}}, stand_ins={"bus": STAND})
(box.home / ".local/state/omarchy/notifications").mkdir(parents=True)     # the shell makes this folder: it is watched
box.start()
try:
    box.command(["locked", "no"])
    app = Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})

    app.send(alert(1, title="Ana", text="Lunch at noon?"))
    L.until(5, lambda: shown(box, "Lunch at noon?"))
    L.check("without Do Not Disturb an ordinary card is shown with the phone's name",
            [r["app"] for r in shown(box, "Lunch at noon?")] == [common.PHONE["name"]],
            shown(box, "Lunch at noon?"))

    set_dnd(box, True)
    app.send(alert(2, title="Bo", text="Quiet lunch?"))
    time.sleep(1.0)
    L.check("while Do Not Disturb is on an ordinary card is held: not shown, and not sent to the shell",
            not shown(box, "Quiet lunch?") and not rows(box, "notify.held"),
            (rows(box, "notify.log")[-1:], rows(box, "notify.held")))

    app.send(alert(3, title="Phone", text="Incoming call", category="call", pkg="com.example.dialer"))
    L.until(5, lambda: shown(box, "Incoming call"))
    call = shown(box, "Incoming call")
    L.check("while Do Not Disturb is on a call's card is shown under the name omarchy-action",
            [r["app"] for r in call] == ["omarchy-action"], call)

    before = len(rows(box, "notify.log"))
    set_dnd(box, False)
    L.until(5, lambda: len(rows(box, "notify.log")) > before)
    released = rows(box, "notify.log")[before:]
    L.check("when Do Not Disturb ends, what waited is shown as one card with the phone's name",
            len(released) == 1 and released[0]["app"] == common.PHONE["name"] and released[0]["body"] == "Chat"
            and released[0]["summary"].startswith("1 alert"), released)
    L.check("no ordinary card was ever sent to the shell under a name the shell would hold",
            not rows(box, "notify.held"), rows(box, "notify.held"))
    # a pop-up's Open of an alert that is gone: the sentence is said on screen, since nothing else would show it
    before = len(rows(box, "notify.log"))
    box.command(["alert", "open", "nobody:404"])
    L.until(5, lambda: any("no longer on your phone" in r["body"] for r in rows(box, "notify.log")[before:]))
    L.check("an Open on a pop-up whose alert is gone says so on the screen",
            any("no longer on your phone" in r["body"] for r in rows(box, "notify.log")[before:]),
            rows(box, "notify.log")[before:])

    # an answer to the person's own press under Do Not Disturb: its sentence is named as the shell's own action and shown
    set_dnd(box, True)
    before, held_before = len(rows(box, "notify.log")), len(rows(box, "notify.held"))
    box.command(["alert", "open", "nobody:404"])
    L.until(5, lambda: any("no longer on your phone" in r["body"] for r in rows(box, "notify.log")[before:]))
    said = [r for r in rows(box, "notify.log")[before:] if "no longer on your phone" in r["body"]]
    L.check("under Do Not Disturb, the sentence of an own press is named omarchy-action, shown and not held",
            [r["app"] for r in said] == ["omarchy-action"] and len(rows(box, "notify.held")) == held_before,
            (said, rows(box, "notify.held")[held_before:]))
    set_dnd(box, False)
    # the app's own build says it is a test build: the panel says so, and says nothing once it is not
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False, "test": True})
    L.until(5, lambda: ((box.state() or {}).get("needs") or {}).get("code") == "test_build")
    L.check("an app that says it is a test build: the panel says so",
            ((box.state() or {}).get("needs") or {}).get("code") == "test_build", (box.state() or {}).get("needs"))
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False, "test": False})
    L.until(5, lambda: ((box.state() or {}).get("needs") or {}).get("code") != "test_build")
    L.check("and it stops saying so once the app is not one",
            ((box.state() or {}).get("needs") or {}).get("code") != "test_build", (box.state() or {}).get("needs"))
finally:
    box.close()
L.finish()
