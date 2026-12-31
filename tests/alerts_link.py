# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alerts through the real service: a stand-in alerts app speaks the real protocol over TLS, the pop-ups go to a
notification stand-in that refuses what the shell refuses. Cases: new, the same again, changed, gone, the lock, pause,
silence, a code copied, lost and back, a restart (nothing told twice), 300 at once, a line without its k, a service and
an app restarted together, a hostile phone, and what the logs and the state file may hold. No real session bus, no
desktop, no phone."""
import contextlib
import json
import ssl
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402
from _lib import Box, Peer  # noqa: E402
from _alerts_key import with_key  # noqa: E402

STAND = str(HERE / "_alerts_bus.py")
BOOT = "test-boot"


def alert(n, title="Ana", text="Lunch at noon?", pkg="com.example.chat", **more):
    return with_key({"type": "alert", "n": n, "pkg": pkg, "app": "Chat", "title": title, "text": text,
                     "when": 1_800_000_000 + n, "ver": 1, "chat": "c1", "reply": False, "clear": True, "open": False,
                     **more})


def app_line(boot):
    """The app's first line with its own start id: an app that was restarted."""
    return json.dumps({"v": 1, "proto": 1, "version": "0.1.1", "who": "app", "stream": "control",
                       "boot": boot}).encode() + b"\n"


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


def popups(box):
    return len(rows(box, "notify.log"))


def dial(box):
    app = Peer(box, who="app")
    try:
        app.dial()
    except (OSError, ssl.SSLError) as e:
        raise RuntimeError(f"app dial failed: {e!r}; service log: {box.log()[-2500:]!r}") from e
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})   # the app's real hello
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    return app


def events(box):
    return box.log()


box = Box(settings={"on": {"codes": True, "replies": True}}, stand_ins={"bus": STAND}).start()
try:
    box.command(["locked", "no"])           # unknown counts as locked: the computer is open here
    first = dial(box)
    L.check("the computer says first who it is, with its protocol and no verb",
            first.seen and first.seen[0].get("who") == "computer" and "proto" in first.seen[0]
            and "do" not in first.seen[0], first.seen[:1])
    hello = next(m for m in first.seen if m.get("do") == "hello")
    L.check("the hello to the app carries the codes switch", hello.get("codes") is True, hello)

    # the first connection: what came while the app was syncing is one summary
    first.send(alert(1))
    first.send({"type": "synced", "ids": [1]})
    L.until(5, lambda: popups(box) == 1)
    L.check("the first sync shows one summary of what waited",
            "while you were away" in rows(box, "notify.log")[0]["summary"], rows(box, "notify.log"))

    # new, the same again, changed, gone
    first.send(alert(2))
    L.until(5, lambda: popups(box) == 2)
    L.check("a new alert shows one pop-up", "Chat \u00b7 Ana" in rows(box, "notify.log")[1]["summary"])
    first.send(alert(2))
    time.sleep(0.5)
    L.check("the same again shows nothing new", popups(box) == 2, popups(box))
    first.send(alert(2, text="Lunch at one?"))
    L.until(5, lambda: popups(box) == 3)
    L.check("a changed alert replaces its pop-up", rows(box, "notify.log")[2]["replaces"] != 0,
            rows(box, "notify.log")[2])
    first.send({"type": "gone", "n": 2})
    dismissed = L.until(5, lambda: any("dismiss" in c for c in box.calls("omarchy-shell")))
    L.check("gone takes its pop-up down through the shell", bool(dismissed), box.calls("omarchy-shell")[-1:])

    # the lock: nothing shows and the state keeps no alert; unlocking tells what waited
    box.command(["locked", "yes"])
    first.send(alert(3, text="Secret plans"))
    time.sleep(0.5)
    L.check("a locked computer shows no pop-up", popups(box) == 3, popups(box))
    L.until(5, lambda: box.state().get("alerts") == [])
    L.check("the state file keeps no alert while locked", box.state().get("alerts") == [])
    box.command(["locked", "no"])
    L.until(5, lambda: popups(box) == 4)
    L.check("unlocking shows what waited once", "waiting" in rows(box, "notify.log")[3]["summary"]
            or "away" in rows(box, "notify.log")[3]["summary"], rows(box, "notify.log")[3:])

    # pause and silence
    box.command(["alerts", "pause", "1h"])
    first.send(alert(4, title="Paused chat"))
    time.sleep(0.5)
    L.check("a pause shows nothing", popups(box) == 4)
    box.command(["alerts", "resume"])
    box.command(["silence", "com.example.chat", "on"])
    first.send(alert(5, title="Silenced chat"))
    time.sleep(0.5)
    L.check("a silenced app shows nothing", popups(box) == 4)
    box.command(["silence", "com.example.chat", "off"])

    # a code, copied: the secret goes on stdin, never on the command line
    first.send(alert(6, title="Acme", text="Your login code is 482913"))
    L.until(5, lambda: popups(box) == 5)
    card = rows(box, "notify.log")[4]
    L.check("a code's pop-up has a copy button and no card click", any(a[0] == "Copy code" for a in card["actions"])
            and card["click"] is False, card)
    ok, text = box.command(["alert", "code", f"{BOOT}:6"])
    L.until(5, lambda: box.calls("wl-copy"))
    argv = box.calls("wl-copy")
    L.check("a code is copied with --sensitive, and not on the command line",
            ok and argv and "--sensitive" in json.dumps(argv) and "482913" not in json.dumps(argv), (ok, text, argv))
    L.check("the log and the told record hold no code and no words of the alerts",
            not any(w in events(box) for w in ("482913", "Lunch", "Acme", "Secret")))
    told = (box.pocketside_run / "told.json").read_text() if (box.pocketside_run / "told.json").exists() else ""
    record = json.loads(told) if told else {}
    L.check("what was told is the k of each alert, nothing that can be read",
            list(record) == ["told"] and record["told"] and all(len(k) == 16 for k in record["told"])
            and not any(w in told for w in ("482913", "Lunch", "Acme", "Chat")), told[:80])

    # lost and back: the same alerts are not told again
    first.close()
    L.until(5, lambda: "the alerts app is gone" in events(box))
    before = popups(box)
    second = dial(box)
    second.send({"type": "synced", "ids": [1, 2, 3, 6]})
    time.sleep(0.6)
    L.check("a lost connection that comes back tells nothing twice", popups(box) == before, (before, popups(box)))
    second.close()

    # a restart of the service: what was told is remembered
    before = popups(box)
    box.stop()
    box.start()
    L.until(10, lambda: box.log().count("listening on the Tailscale address") >= 2)   # the new one, not the old log
    box.command(["locked", "no"])
    third = dial(box)
    third.send(alert(2, text="Lunch at one?"))
    third.send({"type": "synced", "ids": [1, 2, 3, 6]})
    time.sleep(0.8)
    L.check("after a restart, nothing that was told comes again", popups(box) == before, (before, popups(box)))

    # 300 at once: one summary
    before = popups(box)
    for n in range(100, 400):
        third.send(alert(n, text=f"message {n}"))
    third.send({"type": "synced", "ids": list(range(100, 400))})
    L.until(20, lambda: popups(box) == before + 6)
    time.sleep(0.5)
    shown = rows(box, "notify.log")[before:]
    L.check("300 at once: five pop-ups and then one summary of the other 295, and no more",
            popups(box) == before + 6 and shown[-1]["summary"].startswith("295 alerts"), [r["summary"] for r in shown])
    third.close()

    # a line without its k, or with a value that is not one, is refused like any broken line
    before = popups(box)
    bad = dial(box)
    bad.send({key: value for key, value in alert(950, title="Nokey").items() if key != "k"})
    bad.send({**alert(951, title="Badkey"), "k": "not-a-key"})
    time.sleep(0.5)
    L.check("a line without its k, or with one that is not a k, shows nothing", popups(box) == before,
            rows(box, "notify.log")[before:])
    bad.close()

    # the service and the app restart together: the same alerts are not told again, the same words with another k are
    before = popups(box)
    box.stop()
    box.start()
    L.until(10, lambda: box.log().count("listening on the Tailscale address") >= 3)
    box.command(["locked", "no"])           # the lock is not kept over a restart: unknown counts as locked
    restarted = Peer(box, who="app", first=app_line("app-restarted")).dial()
    restarted.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in restarted.seen))
    seen_before = [alert(1), alert(2, text="Lunch at one?"), alert(3, text="Secret plans"),
                   alert(4, title="Paused chat"), alert(5, title="Silenced chat"),
                   alert(6, title="Acme", text="Your login code is 482913")]
    for m in seen_before:
        restarted.send(m)
    restarted.send({"type": "synced", "ids": [1, 2, 3, 4, 5, 6]})
    time.sleep(0.8)
    L.check("a restart of both, with the same alerts: nothing is told again", popups(box) == before,
            (before, rows(box, "notify.log")[before:]))
    restarted.send(alert(7, title="Ana", text="Lunch at one?"))
    L.until(5, lambda: popups(box) == before + 1)
    L.check("the same words with another k are told", popups(box) == before + 1
            and "Chat \u00b7 Ana" in rows(box, "notify.log")[before]["summary"], rows(box, "notify.log")[before:])
    restarted.close()

    # a reply and an open, through the protocol: the phone answers the reply ok and refuses the open as gone
    fourth = Peer(box, who="app")
    fourth.answer = lambda m, p=fourth: ({"re": m["id"], "ok": True} if m.get("do") == "reply" else
                                         {"re": m["id"], "ok": False, "error": "gone"} if m.get("do") == "open"
                                         else Peer.answer(p, m))
    fourth.dial()
    fourth.send({"type": "hello", "can": ["share", "reply"], "battery": 80, "charging": False})  # an app that has reply
    L.until(5, lambda: any(m.get("do") == "hello" for m in fourth.seen))
    fourth.send(alert(900, title="Mum", text="Reply to me", reply=True, open=True))
    fourth.send({"type": "synced", "ids": [900]})
    L.until(5, lambda: any(r["id"] == f"{BOOT}:900" for r in (box.state() or {}).get("alerts", [])))
    row = next(r for r in box.state()["alerts"] if r["id"] == f"{BOOT}:900")
    ok, text = box.command(["alert", "reply", f"{BOOT}:900", row["seen"]], said="On my way")
    L.until(5, lambda: any(m.get("do") == "reply" for m in fourth.seen))
    sent = next(m for m in fourth.seen if m.get("do") == "reply")
    L.check("a reply goes to the app with its words and the chat's version", ok and sent["text"] == "On my way"
            and sent["alert"] == 900 and sent["chat"] == "c1", (ok, text, sent))
    counted = L.until(5, lambda: next(r for r in box.state()["alerts"] if r["id"] == f"{BOOT}:900")["sent"] == 1)
    L.check("the phone's ok counts the reply as sent", bool(counted))
    ok, text = box.command(["alert", "open", f"{BOOT}:900", row["seen"]])
    L.until(5, lambda: any(m.get("do") == "open" for m in fourth.seen))
    said = L.until(5, lambda: any("no longer on your phone" in r["body"] for r in rows(box, "notify.log")))
    L.check("an open the phone refuses as gone says so, on a pop-up", bool(said))
    fourth.close()

    # the app as it is: its hello lists only `share`. Clear and open still go; a reply is refused as an old app.
    sixth = Peer(box, who="app")
    sixth.dial()
    sixth.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in sixth.seen))
    sixth.send(alert(905, title="Lift", text="Ride ready", reply=True, open=False))
    sixth.send({"type": "synced", "ids": [905]})
    L.until(5, lambda: any(r["id"] == f"{BOOT}:905" for r in (box.state() or {}).get("alerts", [])))
    row6 = next(r for r in box.state()["alerts"] if r["id"] == f"{BOOT}:905")
    ok_r, text_r = box.command(["alert", "reply", f"{BOOT}:905", row6["seen"]], said="Later")
    L.check("with the app's real hello, a reply is refused as an old app",
            not ok_r and text_r == "The app on your phone is out of date. Choose Set up again.", (ok_r, text_r))
    ok_c, text_c = box.command(["alert", "clear", f"{BOOT}:905", row6["seen"]])
    L.until(5, lambda: any(m.get("do") == "clear" for m in sixth.seen))
    L.check("clearing an alert goes to the app with the real hello (clear is protocol 1)",
            ok_c and any(m.get("do") == "clear" for m in sixth.seen), (ok_c, text_c))
    sixth.close()

    # the probe is answered; a trouble the user must fix shows as `needs`; a codes trouble counts only with the switch
    fifth = dial(box)
    fifth.send({"type": "probe", "seq": 7})
    L.check("the phone's probe is answered with its seq", bool(L.until(5, lambda: any(
        m.get("do") == "ack" and m.get("seq") == 7 for m in fifth.seen))))
    fifth.send({"type": "trouble", "code": "right_missing"})
    needs = L.until(5, lambda: "right_missing" in json.dumps((box.state() or {}).get("needs")))
    L.check("a listener that is not granted leads to `needs`", bool(needs), (box.state() or {}).get("needs"))
    box.command(["option", "codes", "off"])
    L.until(5, lambda: any(m.get("do") == "hello" and m.get("codes") is False for m in fifth.seen))
    L.check("the hello is sent again when the codes switch changes", any(
        m.get("do") == "hello" and m.get("codes") is False for m in fifth.seen))
    fifth.send({"type": "trouble", "code": "codes_off"})
    time.sleep(0.5)
    L.check("codes_off with the switch off is not a need", "codes_off" not in json.dumps((box.state() or {}).get("needs")))
    fifth.close()

    # a hostile phone: a line too long to read drops the link; small wrong things are taken in stride
    hostile = dial(box)
    with contextlib.suppress(OSError):      # the service may hang up before the whole line has gone out
        hostile.send({"type": "alert", "n": 1, "pkg": "a.b", "title": "x" * 200_000})
    L.until(5, lambda: "line_too_long" in events(box) or "alerts app is gone" in events(box))
    L.check("a line too long is refused and the link is dropped", "alerts app is gone" in events(box))
    hostile = dial(box)
    for m in [{"type": "alert", "n": True, "title": 5}, {"type": "alert", "n": 2 ** 80, "pkg": 7},
              {"type": "alert", "n": 90, "pkg": "a.b", "title": "bell\x07\u202e<b>x</b> & more://", "text": "y" * 60_000},
              {"type": "gone", "n": "x"}, {"type": "synced", "ids": "all"}, {"type": "power", "battery": 9e9},
              {"type": "alert", "n": 91, "pkg": "a.b", "title": "a", "icon": ["x"]}]:
        hostile.send(with_key(m) if m["type"] == "alert" else m)
    time.sleep(0.8)
    L.check("hostile messages make no internal error", "internal error" not in events(box))
    L.check("the service still answers after them", box.command(["status"])[0] is True)
    hostile.close()

    refused = rows(box, "notify.refused")
    L.check("no pop-up breaks what the shell refuses", refused == [], refused[:2])
    L.check("every pop-up is at most three buttons, and its title and body are plain",
            all(len(r["actions"]) <= 3 and "<" not in r["summary"] and "<" not in r["body"]
                for r in rows(box, "notify.log")))
    L.check("no pop-up's text has a direction mark", not any("\u202e" in json.dumps(r) for r in rows(box, "notify.log")))
    L.check("the log holds no alert text from the phone",
            not any(w in events(box) for w in ("Lunch", "Secret", "message 1", "bell")))
finally:
    box.close()
L.finish()
