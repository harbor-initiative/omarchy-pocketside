# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The card's click and Open run open_command (never for a login code); window() makes the checks of open for an
app window and returns alert, seen and package."""
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-alert-window-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import alerts  # noqa: E402

BOOT = "boot-a"
CODE = "Your login code is 482913"


def fresh(locked=False, codes_on=False, replies=False, open_command=None):
    m = alerts.Alerts(None, locked=locked, codes_on=codes_on, replies=replies, open_command=open_command)
    m.can = frozenset({"share", "reply"})
    m.connected(BOOT)
    m.feed({"type": "synced", "ids": []}, 100.0)
    return m


def alert(n, open=True, **more):
    return {"type": "alert", "n": n, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
            "text": "Lunch at noon?", "when": 1_800_000_000 + n, "ver": 1, "chat": "c1",
            "reply": False, "clear": True, "open": open, "k": f"{n:016x}", **more}


def popups(decisions):
    return [d for d in decisions if d.get("do") == "popup"]


calls = []


def command(alert_id, seen):
    calls.append((alert_id, seen))
    return ["app", "open", alert_id, seen]


m = fresh(open_command=command)
p = popups(m.feed(alert(1), 101.0))[0]
L.check("the Open button runs open_command(id, seen)",
        next(b for b in p["buttons"] if b["label"] == "Open")["cmd"] == ["app", "open", f"{BOOT}:1", "1.c1"], p)
L.check("the card's own click runs the same command", p["click"] == ["app", "open", f"{BOOT}:1", "1.c1"], p["click"])
L.check("open_command was asked once with the alert id and its version", calls == [(f"{BOOT}:1", "1.c1")], calls)

calls.clear()
m = fresh(replies=True, open_command=command)
p = popups(m.feed(alert(2, reply=True), 102.0))[0]
L.check("a reply card's click runs open_command when it gives one",
        p["click"] == ["app", "open", f"{BOOT}:2", "1.c1"] and calls == [(f"{BOOT}:2", "1.c1")], (p["click"], calls))
L.check("a reply card keeps its Reply button only",
        [b["label"] for b in p["buttons"]] == ["Reply"], p["buttons"])

calls.clear()
m2 = fresh(codes_on=True, open_command=command)
p = popups(m2.feed(alert(3, open=True, title="Acme", text=CODE), 101.0))[0]
L.check("a login code never asks open_command", calls == [], calls)
L.check("a login code's card click is off", p["click"] is False, p["click"])
L.check("a login code still has its Copy code button",
        any(b["label"] == "Copy code" for b in p["buttons"]), p["buttons"])

# window: the checks of open for an app window
m = fresh(open_command=command)
m.feed(alert(10), 101.0)
got, sentence = m.window(f"{BOOT}:10", "1.c1")
L.check("window returns alert, seen and package when the alert may open",
        got == {"alert": f"{BOOT}:10", "seen": "1.c1", "package": "com.example.chat"} and sentence == "", (got, sentence))
got, sentence = m.window(f"{BOOT}:10", "1.other")
L.check("window refuses a seen whose chat is not the alert's", got is None and sentence == alerts.LOOK_AGAIN, (got, sentence))
got, sentence = m.window(f"{BOOT}:99")
L.check("window refuses a missing alert with GONE", got is None and sentence == alerts.GONE, (got, sentence))
m.feed(alert(11, open=False), 101.0)
got, sentence = m.window(f"{BOOT}:11")
L.check("window refuses an alert without open with GONE", got is None and sentence == alerts.GONE, (got, sentence))
m.feed(alert(12, pkg="not a package"), 101.0)
got, sentence = m.window(f"{BOOT}:12")
L.check("window refuses an alert package that is not one with NO_OPEN", got is None and sentence == alerts.NO_OPEN, (got, sentence))
m.boot = None
got, sentence = m.window(f"{BOOT}:10")
L.check("window with no app connection says NO_PHONE", got is None and sentence == alerts.NO_PHONE, (got, sentence))

m = fresh(locked=True, open_command=command)
m.feed(alert(20), 101.0)
got, sentence = m.window(f"{BOOT}:20", "1.c1")
L.check("window on a locked computer says UNLOCK", got is None and sentence == alerts.UNLOCK, (got, sentence))
L.finish()
