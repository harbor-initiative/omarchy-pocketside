# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/alerts.py: the rules of the alerts, on their own. New, the same again, changed, gone from either side,
opened, 300 at once, locked, Do Not Disturb, pause, silence, replies and login codes, hostile messages from the
phone, and a bound on memory: 2,000 alerts, then 2,000 more. Makes no network or file access."""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import alerts  # noqa: E402
from _alerts_key import with_key  # noqa: E402

CODE = "Your login code is 482913"
BOOT = "boot-a"


def fresh(locked=False, codes_on=False, replies=False, can=("share", "reply")):
    m = alerts.Alerts(None, locked=locked, codes_on=codes_on, replies=replies)
    m.can = frozenset(can)
    m.connected(BOOT)
    return m


def alert(n, title="Ana", text="Lunch at noon?", pkg="com.example.chat", **more):
    return with_key({"type": "alert", "n": n, "pkg": pkg, "app": "Chat", "title": title, "text": text, "when": 1_800_000_000 + n,
            "ver": 1, "chat": "c1", "reply": True, "clear": True, "open": True, **more})


def popups(decisions):
    return [d for d in decisions if d.get("do") == "popup"]


def closes(decisions):
    return [d for d in decisions if d.get("do") == "close"]


def sends(decisions):
    return [d["message"] for d in decisions if d.get("do") == "send"]


def rss_kb():
    with open("/proc/self/status") as f:
        return int(next(x for x in f if x.startswith("VmRSS")).split()[1])


# new, the same again, changed, gone
m = fresh()
m.feed({"type": "synced", "ids": []}, 100.0)
new = popups(m.feed(alert(2), 101.0))
L.check("a new alert gives one pop-up with its key", len(new) == 1 and new[0]["key"] == f"{BOOT}:2", new)
L.check("the pop-up is not replacing anything yet", new and new[0]["replace"] is False)
L.check("the pop-up's text is the sender's and the app's name", new and new[0]["headline"] == "Chat \u00b7 Ana"
        and new[0]["body"] == "Lunch at noon?", new and (new[0]["headline"], new[0]["body"]))
L.check("the same again gives no pop-up", popups(m.feed(alert(2), 102.0)) == [])
changed = popups(m.feed(alert(2, text="Lunch at one?"), 103.0))
L.check("a changed alert gives a pop-up that replaces the first", len(changed) == 1 and changed[0]["replace"] is True,
        changed)
L.check("gone closes the pop-up", closes(m.feed({"type": "gone", "n": 2}, 104.0)) == [{"do": "close", "key": f"{BOOT}:2"}])

# 300 at once, after the first sync: one summary, and nothing more
m = fresh()
for n in range(1, 301):
    m.feed(alert(n, text=f"message {n}"), 200.0)
summary = popups(m.feed({"type": "synced", "ids": list(range(1, 301))}, 201.0))
L.check("300 alerts at once give one summary pop-up", len(summary) == 1 and summary[0]["key"] == "summary", len(summary))
L.check("the summary counts them in words", summary and summary[0]["headline"].startswith("300 alerts"),
        summary and summary[0]["headline"])
L.check("the summary's body is short", summary and len(summary[0]["body"]) <= 200, summary and len(summary[0]["body"]))

# a burst of live alerts: five pop-ups, then the rest as one summary once it is calm
m = fresh()
m.feed({"type": "synced", "ids": []}, 250.0)
live = []
for n in range(1, 21):
    live += popups(m.feed(alert(n, text=f"live {n}"), 260.0 + n * 0.01))
L.check("a burst of 20 live alerts gives five pop-ups", len(live) == 5, len(live))
L.check("the rest of the burst waits, and no tick before it is calm gives them",
        popups(m.tick(263.0)) == [] and m.next_tick() is not None)
after = popups(m.tick(272.0))
L.check("once it is calm, the rest go as one summary of 15", len(after) == 1 and after[0]["key"] == "summary"
        and after[0]["headline"].startswith("15 alerts"), after and after[0]["headline"])

# locked: nothing shows; unlocked: one summary of what waited
m = fresh(locked=True)
m.feed({"type": "synced", "ids": []}, 300.0)
L.check("a locked computer shows no pop-up", popups(m.feed(alert(5), 301.0)) == [])
L.check("the locked computer's state keeps no alert", m.state()["alerts"] == [])
waited = popups(m.set_locked(False))
L.check("unlocking tells what waited, once", len(waited) == 1, waited)
L.check("the lock closes nothing that was not shown", closes(fresh().set_locked(True)) == [])

# Do Not Disturb: the same as a lock for pop-ups, nothing lost
m = fresh()
m.feed({"type": "synced", "ids": []}, 400.0)
m.set_quiet(True)
L.check("Do Not Disturb holds a pop-up", popups(m.feed(alert(7), 401.0)) == [])
L.check("Do Not Disturb off shows what it held", len(popups(m.set_quiet(False))) == 1)

# pause and silence
m = fresh()
m.feed({"type": "synced", "ids": []}, 500.0)
m.pause("1h", 500.0)
L.check("pause for an hour is accepted", m.paused_until is not None, m.paused_until)
L.check("paused: a new alert gives no pop-up", popups(m.feed(alert(8), 501.0)) == [])
L.check("paused: resume sets nothing back", m.resume() and m.paused_until is None)
out, sentence = m.pause(int(time.time()) + 10 ** 7, time.time())
L.check("a pause longer than a day is refused in words", sentence == alerts.PAUSE_LONG, sentence)
m.silence("com.example.chat", True)
L.check("a silenced app gives no pop-up", popups(m.feed(alert(9), 502.0)) == [])
L.check("the silenced app is kept in the settings", m.settings()["silenced"][0]["pkg"] == "com.example.chat")

# replies: only with the switch, the app's `reply`, and the panel's version of the row
m = fresh(replies=True, can=("share", "reply"))
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(10), 601.0)
row = m.state()["alerts"][0]
sent, sentence = m.reply(f"{BOOT}:10", "On my way", 602.0, seen=row["seen"])
L.check("a reply is sent with the words and the chat's version", sentence == "" and sends(sent)
        and sends(sent)[0]["do"] == "reply" and sends(sent)[0]["text"] == "On my way", sent)
L.check("the same reply at once is refused", m.reply(f"{BOOT}:10", "On my way", 603.0, seen=row["seen"])[1]
        == alerts.REPEATED)
rid = sends(sent)[0]["id"]
m.answer({"re": rid, "ok": False, "error": "changed"}, 604.0)
L.check("a reply the phone refused says so, and the row keeps its text",
        m.items[f"{BOOT}:10"]["unsent"] is True)
m = fresh(replies=True, can=())
m.feed(alert(11), 601.0)
L.check("without the app's `reply` in its hello, the old app is told", m.reply(f"{BOOT}:11", "x", 602.0,
        seen="1.c1")[1] == alerts.OLD_APP)
m = fresh(can=("share",))                        # the app as it is: clear goes without any `can` entry
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(13), 601.0)
row13 = m.state()["alerts"][0]
L.check("clear goes with the app's real hello (only `share` in can)",
        sends(m.clear(f"{BOOT}:13", 602.0, seen=row13["seen"])[0])[0]["do"] == "clear")
m = fresh(replies=False)
m.feed(alert(12), 601.0)
L.check("with the switch off, a reply is not offered", m.reply(f"{BOOT}:12", "x", 602.0, seen="1.c1")[1]
        == alerts.CANNOT)

# login codes: off keeps no words; on keeps the code for the clipboard only
m = fresh(codes_on=False)
m.feed({"type": "synced", "ids": []}, 700.0)
code = popups(m.feed(alert(20, title="Acme", text=CODE), 701.0))
L.check("codes off: the code's words are dropped on arrival",
        code and "482913" not in json.dumps(code[0]) and code[0]["body"] == "", code)
L.check("codes off: the copy button is not offered", code and all(b["label"] != "Copy code" for b in code[0]["buttons"]))
L.check("codes off: nothing can be copied", m.copy(f"{BOOT}:20")[1] == alerts.NO_CODE)
m.set_codes(True)
L.check("codes switched on: the code is still not in the row (it was dropped)", "482913" not in json.dumps(m.state()))
m = fresh(codes_on=True)
m.feed({"type": "synced", "ids": []}, 710.0)
code = popups(m.feed(alert(21, title="Acme", text=CODE), 711.0))
L.check("codes on: the copy button is offered", code and code[0]["buttons"][0]["label"] == "Copy code", code)
copied, sentence = m.copy(f"{BOOT}:21")
L.check("codes on: the copy is the code itself, and clears itself", sentence == "" and copied[0]["text"] == "482913"
        and copied[0]["clear_after"] == alerts.CODE_LIFE, copied)
L.check("codes on: the row keeps no code text", "482913" not in json.dumps(m.state()))
L.check("a code's pop-up hides the shell's code words",
        not re.search(r"(?i)\bcode\b", code[0]["headline"] + code[0]["body"]))
L.check("a code's pop-up has no card click that copies", code and code[0]["click"] is False)

# opened: the open message needs the app's flag and the version that was shown
m = fresh()
m.feed({"type": "synced", "ids": []}, 800.0)
m.feed(alert(30), 801.0)
seen = m.state()["alerts"][0]["seen"]
out, sentence = m.open(f"{BOOT}:30", 802.0, seen=seen)
L.check("an open is sent with the number and the version shown", sentence == "" and sends(out)
        and sends(out)[0]["do"] == "open" and sends(out)[0]["alert"] == 30, out)
L.check("an open pressed twice at once is one open", m.open(f"{BOOT}:30", 802.1, seen=seen) == ([], ""))

# hostile: the phone sends wrong types, giant texts, control characters, direction marks and a million icons
hostile = [
    {"type": "alert", "n": True, "pkg": ["x"], "title": 5, "text": None, "when": "now", "icon": "../../etc"},
    {"type": "alert", "n": 2 ** 80, "pkg": "a.b", "title": "\u202eevil", "text": "x" * 1_000_000, "when": -1,
     "icon": "f" * 100},
    {"type": "alert", "n": 40, "pkg": "a.b", "title": "bell\x07\x1b[31m", "text": "line\nbreak\tTab\u2066\u202c",
     "when": 1, "icon": "0" * 8, "ver": 2 ** 70, "chat": "\u0000" * 90},
    {"type": "gone", "n": "forty"}, {"type": "synced", "ids": "all"}, {"type": "power", "battery": 9e9},
    {"type": "trouble", "code": "<script>"}, {"type": "alert", "n": 41, "pkg": "a.b", "icon": ["x" * 10 ** 6]},
] + [{"type": "alert", "n": 1000 + i, "pkg": "c.d", "title": "t", "text": "x"} for i in range(50)]
m = fresh()
ok = True
for h in hostile:
    try:
        m.feed(with_key(h) if h["type"] == "alert" else h, 900.0)
    except Exception as e:  # any escape is a FAIL, not a crash of the test
        ok = False
        L.check("a hostile message does not raise", False, f"{type(e).__name__}")
L.check("hostile messages raise nothing", ok)
m = fresh()                                    # a fresh model: the hostile run above has used the burst
m.feed({"type": "synced", "ids": []}, 900.5)
markup = popups(m.feed(with_key({"type": "alert", "n": 92, "pkg": "a.b", "app": "<i>App</i>", "title": "<b>x</b> & y://",
                        "text": "<a href='z'>link</a>", "when": 5}), 901.0))
L.check("a title and a body with markup are not markup on the card",
        markup and not re.search(r"[<>]|&[a-z#0-9]+;|://", markup[0]["headline"] + markup[0]["body"]), markup)
state = json.dumps(m.state())
L.check("hostile text is cut and has no direction marks or control characters",
        not re.search("[\u202a-\u202e\u2066-\u2069\u0000-\u0008\u001b]", state) and len(state) <= alerts.STATE_MAX)
L.check("a giant text is cut in the pop-up too", all(len(d["body"]) <= alerts.POPUP_BODY + 1
        for d in popups(m.feed(alert(77, text="y" * 10 ** 6), 901.0))))

# memory: 2,000 alerts, then 2,000 more; the rules keep a bounded table
m = fresh()
m.feed({"type": "synced", "ids": []}, 1000.0)
before = rss_kb()
for n in range(1, 4001):
    m.feed(alert(n, text=f"message {n}"), 1000.0 + n)
    if n % 500 == 0:                            # what was shown is written down as the cards come up
        m.note(m._marks(list(m.items)))
    if n == 2000:
        mid = rss_kb()
after = rss_kb()
L.check("2,000 alerts: the table is bounded", len(m.items) <= alerts.TRACKED_MAX, len(m.items))
L.check("4,000 alerts: the table is still bounded", len(m.items) <= alerts.TRACKED_MAX, len(m.items))
L.check("the told table is bounded", len(m.told) <= alerts.TOLD_MAX + alerts.TRACKED_MAX + 1, len(m.told))
L.check("the state file is bounded at its size", len(json.dumps(m.state())) <= alerts.STATE_MAX)
L.check("memory: the first 2,000 alerts grew it by less than 50 MB", mid - before < 50_000,
        f"{before} -> {mid} kB")
L.check("memory: the next 2,000 grew it by less than 10 MB", after - mid < 10_000, f"{mid} -> {after} kB")

L.finish()
