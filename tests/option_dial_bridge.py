#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's dial option: its dex loads and offers `dial`; the verb checks number and wake exactly, starts
android.intent.action.DIAL (never CALL) with # as %23, wakes when asked, answers locked before and failed on a
refused start, and keeps the number out of its log. Numbers follow the same pattern as the computer's."""
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

DIAL = ["activity", "start-activity", "--user", "0", "-a", "android.intent.action.DIAL",
        "-f", "0x10000000", "-d"]


def actions(h):
    return [c[1:] for c in h.calls_of("cmd") if c[1:4] == ["activity", "start-activity", "--user"]]


def wakes(h):
    return [c for c in h.calls_of("cmd") if c[1:3] == ["input", "keyevent"]]


h = hub.Hub().start()
try:
    h.install("dial", sorted((HERE.parent / "options" / "dial" / "phone").glob("*.java")))
    r = h.ask("hello", options=["dial"])
    L.check("the dial option loads from its own dex", r and r.get("ok") is True and r.get("failed") == [], r)
    r = h.ask("ping")
    L.check("ping lists dial in can", r and "dial" in r.get("can", []), r and r.get("can"))

    h.phone_file("lock.json", {"locked": False, "secure": True})
    r = h.ask("dial", number="5550100", wake=True)
    L.check("dial answers ok with the lock state", r and r.get("ok") is True and r.get("locked") is False, r)
    L.check("dial starts the dialler with tel:5550100, never a call",
            actions(h) == [DIAL + ["tel:5550100"]]
            and not any("android.intent.action.CALL" in " ".join(c) for c in h.calls_of()), actions(h))
    L.check("dial wakes the screen first when asked", len(wakes(h)) == 1 and wakes(h)[0][1:] ==
            ["input", "keyevent", "224"], wakes(h))

    nw = len(wakes(h))
    r = h.ask("dial", number="5550100", wake=False)
    L.check("dial without wake does not wake the screen",
            r and r.get("ok") is True and len(wakes(h)) == nw, (r, wakes(h)))

    h.phone_file("lock.json", {"locked": True, "secure": True})
    r = h.ask("dial", number="5550101", wake=False)
    L.check("dial on a locked phone says locked in its answer",
            r and r.get("ok") is True and r.get("locked") is True, r)
    h.phone_file("lock.json", {"locked": False, "secure": True})

    before = len(actions(h))
    r = h.ask("dial", number="555#123", wake=False)
    L.check("# in the number goes as %23", r and r.get("ok") is True
            and actions(h)[-1] == DIAL + ["tel:555%23123"], actions(h)[-1:])
    r = h.ask("dial", number="1*#06#", wake=False)
    L.check("an inside * and # is kept, each # as %23", r and r.get("ok") is True
            and actions(h)[-1] == DIAL + ["tel:1*%2306%23"], actions(h)[-1:])
    r = h.ask("dial", number="+15550100", wake=False)
    L.check("a leading + is kept", r and r.get("ok") is True
            and actions(h)[-1] == DIAL + ["tel:+15550100"], actions(h)[-1:])
    L.check("only DIAL was started, one call for each valid dial", len(actions(h)) == before + 3, actions(h)[before:])

    before = len(actions(h))
    bad = [
        ("no number", {"wake": False}),
        ("no wake", {"number": "5550100"}),
        ("wake not a bool", {"number": "5550100", "wake": "yes"}),
        ("number not a string", {"number": 5550100, "wake": False}),
        ("extra field", {"number": "5550100", "wake": False, "extra": 1}),
        ("a tel: prefix", {"number": "tel:5550100", "wake": False}),
        ("starts with *", {"number": "*12#", "wake": False}),
        ("starts with #", {"number": "#123", "wake": False}),
        ("one digit", {"number": "5", "wake": False}),
        ("21 digits", {"number": "1" * 21, "wake": False}),
        ("a space", {"number": "555 0100", "wake": False}),
    ]
    for what, kw in bad:
        r = h.ask("dial", **kw)
        L.check(f"dial refuses {what}: bad_argument", r and r.get("error") == "bad_argument", r)
    L.check("no refused dial reached the dialler", len(actions(h)) == before, actions(h)[before:])

    rid = "3333333333333333"
    h.messages.clear()
    h.send({"id": rid, "do": "dial", "number": "5550102", "wake": False})
    h.send({"id": rid, "do": "dial", "number": "5550102", "wake": False})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
    got = [m for m in h.messages if m.get("re") == rid]
    L.check("a repeated dial is answered ok once and repeat the second time",
            len(got) == 2 and sorted(m.get("error", "ok") for m in got) == ["ok", "repeat"], got)

    h.phone_file("start-refused.txt", "")
    r = h.ask("dial", number="5550103", wake=False)
    L.check("a dialler start the phone refuses is failed", r and r.get("error") == "failed", r)
    (h.phone / "start-refused.txt").unlink()

    log = h.log()
    leaks = [n for n in ("5550100", "5550101", "555#123", "5550102", "5550103", "15550100", "1*#06#")
             if n in log]
    L.check("no number is in the bridge's log", not leaks, (leaks, log[-200:]))

    r = h.ask("hello", options=[])
    p = h.ask("ping")
    L.check("taking the option away removes dial from can", r and r.get("ok") is True and p
            and "dial" not in p.get("can", []), (r, p))
finally:
    h.close()
L.finish()
