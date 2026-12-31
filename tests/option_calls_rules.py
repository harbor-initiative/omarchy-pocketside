#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The calls rules and the option's readiness: pairing of an app call alert and the link within 10 s, hold 2 s and
revive 3 s, a second call, chat calls, the commands and their sentences, answer-here and mute refused, locked state
missing, no hang-up on link loss or lock or stop, state fields, cleaned caller text with nothing in the log, and
rule_missing meaning empty ready and an uninstalled option."""
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import option_calls_bus as FB  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
NAME = "Example Caller"
NUMBER = "555-0101"

# 1. option.json and the words
EXPECTED = {
    "name": "calls", "title": "Calls on the phone",
    "says": "Shows who is calling on your phone and lets you decline or hang up from here. Answering and call sound stay on the phone.",
    "phone": False, "app": False, "needs": [], "programs": ["bluetoothctl", "busctl"],
    "packages": ["bluez-utils", "systemd"], "root": True, "bar": ["Card", "Glyph"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "calls" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)
KEYS = {"calls.short", "calls.hidden", "calls.unknown", "calls.pickUp", "calls.answerPhone", "calls.decline",
        "calls.hangup", "calls.incoming", "calls.ongoing", "calls.open", "calls.second", "calls.onCall"}
words = json.loads((L.SRC / "options" / "calls" / "i18n" / "en.json").read_text())
L.check("the option's words are exactly the documented keys, all under calls.",
        set(words) == KEYS and all(k.startswith("calls.") and isinstance(v, str) and v for k, v in words.items()),
        words)

# 2. the package loaded as the service loads it, with a stand-in root tree
folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_rules_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_rules_check"]
work = Path(tempfile.mkdtemp(prefix="option-calls-rules-"))
state_dir = work / "state"
root = FB.root_tree(work / "root", ADDR)
FB.write_calls_json(state_dir, ADDR)
common.STATE = state_dir
common.EVENTS = work / "events.log"
mod.ROOT = root


class Svc:
    def __init__(self):
        self.locked_value = False
        self.published = 0
        self.said = []
        self.alerts = None
        self.tasks = set()

    def locked(self):
        return self.locked_value

    def publish(self):
        self.published += 1

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def tell(self, text, pressed=False):
        self.said.append((text, pressed))

    def spawn(self, coro):
        import asyncio
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        return t


svc = Svc()
opt = mod.Option(svc)
L.check("with its files and the scoped rule the option is installed, ready and takes calls",
        opt.installed() is True and opt.names() == ["calls"] and opt.need() is None and opt.takes_call() is True,
        (opt.installed(), opt.names(), opt.need()))
L.check("the state at rest has the calls key as null", opt.state() == {"calls": None}, opt.state())

# 3. rules: pairing, hold, second call, revive, chat, state and commands
rules = opt.calls.rules
rules.set_locked(False)
rules.link(True)
out = rules.hfp("/call/1", {"State": "incoming", "Name": NAME, "LineIdentification": NUMBER}, now=100.0)
pops = [d for d in out if d["do"] == "popup"]
st = rules.state()
L.check("the state has the documented keys, an 8 hex id, the caller, digits and phone-only flags",
        set(st) == {"id", "name", "number", "state", "where", "muted", "can_answer_here",
                    "answered_on_phone", "second"}
        and len(st["id"]) == 8 and all(c in "0123456789abcdef" for c in st["id"])
        and st["name"] == NAME and st["number"] == "5550101" and st["state"] == "ringing"
        and st["where"] == "phone" and st["muted"] is False and st["can_answer_here"] is False
        and st["answered_on_phone"] is False and st["second"] is False, st)
L.check("a ringing linked call raises one popup: bypass true, timeout 30000, replace false, three buttons",
        len(pops) == 1 and pops[0]["bypass"] is True and pops[0]["timeout_ms"] == 30000
        and pops[0]["replace"] is False and len(pops[0]["buttons"]) == 3, pops)
if pops:
    p = pops[0]
    labels = [b["label"] for b in p["buttons"]]
    cmds = [b["cmd"] for b in p["buttons"]]
    L.check("the popup's first button opens the panel and the others answer on phone and decline",
            labels == ["Open", "Answer on phone", "Decline"]
            and cmds[0][1:] == [st["id"], "show"] and cmds[1][1:] == [st["id"], "answer-phone"]
            and cmds[2][1:] == [st["id"], "decline"] and p["headline"] == NAME
            and p["body"].startswith("Incoming call") and NUMBER in p["body"], p)
else:
    L.check("the popup's first button opens the panel and the others answer on phone and decline", False, pops)

# a second call on the link is "Second call"
rules2 = mod.calls_mod.CallRules(False)
rules2.link(True)
rules2.hfp("/call/a", {"State": "incoming", "Name": "Example One", "LineIdentification": "555-0111"}, now=1.0)
rules2._sync()
old = rules2.state()["id"]
out2 = rules2.hfp("/call/b", {"State": "waiting", "Name": "Example Two", "LineIdentification": "555-0112"}, now=2.0)
second = [d for d in out2 if d["do"] == "popup" and not d["key"].endswith(old)]
L.check("a waiting call's card body says Second call and its state carries second true",
        second and second[0]["body"].startswith("Second call") and rules2.state()["second"] is True,
        (old, second, rules2.state()))

# pairing: app alert and link within 10 s are one call and one card
rules = mod.calls_mod.CallRules(False)
rules.link(True)
dec = rules.app({"type": "alert", "category": "call", "n": 1, "pkg": "com.android.dialer",
                 "app": "Phone", "title": NAME}, now=10.0)
L.check("an app call alert with the link up waits up to 2 s before it is shown",
        not any(d["do"] == "popup" for d in dec), dec)
dec = rules.hfp("/call/9", {"State": "incoming", "Name": NAME, "LineIdentification": NUMBER}, now=11.0)
pops = [d for d in dec if d["do"] == "popup"]
L.check("the link names the call within 10 s: the alert and link are one call with one card",
        len(rules.calls) == 1 and len(pops) == 1 and rules.state()["name"] == NAME, (list(rules.calls), pops))
out = rules.tick(now=20.0)
L.check("after the link paired it, no second card appears", not [d for d in out if d["do"] == "popup"], out)

# hold ends with no link answer: the app call shows after 2 s
rules = mod.calls_mod.CallRules(False)
rules.link(True)
rules.app({"type": "alert", "category": "call", "n": 1, "pkg": "com.android.dialer", "app": "Phone",
           "title": NAME}, now=10.0)
out = rules.tick(now=12.1)
L.check("an alert not named by the link within 2 s is shown on its own",
        any(d["do"] == "popup" for d in out) and rules.state() is not None, out)

# an alert 11 s later is a call of its own
rules = mod.calls_mod.CallRules(11 + 0)
rules = mod.calls_mod.CallRules(False)
rules.link(True)
rules.app({"type": "alert", "category": "call", "n": 2, "pkg": "com.android.dialer", "app": "Phone",
           "title": "Example Late"}, now=1.0)
rules.tick(now=1.0)
rules.hfp("/call/x", {"State": "incoming", "Name": "Example Late", "LineIdentification": "555-0199"}, now=12.5)
L.check("an app alert and a link call more than 10 s apart are two calls",
        len(rules.calls) == 2, list(rules.calls))

# chat call: never paired with the link, its own card wording
rules = mod.calls_mod.CallRules(False)
rules.link(True)
dec = rules.app({"type": "alert", "category": "call", "n": 7, "pkg": "com.example.chat", "app": "ExampleChat",
                 "title": "Example Chat Name"}, now=5.0)
pops = [d for d in dec if d["do"] == "popup"]
L.check("a chat app's call has its own card and is never paired with the link",
        len(rules.calls) == 1 and pops and "ExampleChat call on your phone" == pops[0]["body"]
        and pops[0]["headline"] == "Example Chat Name", pops)
rules.hfp("/call/chat", {"State": "incoming", "Name": "Example Chat Name", "LineIdentification": "555-0188"}, now=6.0)
L.check("the link's call stays separate from the chat call", len(rules.calls) == 2, list(rules.calls))

# revive 3 s: an ongoing alert right after the incoming one is the same call
rules = mod.calls_mod.CallRules(False)
rules.app({"type": "alert", "category": "call", "n": 1, "pkg": "com.android.dialer", "app": "Phone",
           "title": "Example Revive"}, now=1.0)
rules.app({"type": "gone", "n": 1}, now=1.1)
rules.app({"type": "alert", "category": "call", "n": 2, "pkg": "com.android.dialer", "app": "Phone",
           "title": "Example Revive"}, now=2.0)
L.check("an ongoing alert within 3 s of the same package is the same call, not ringing (On a call)",
        len(rules.calls) == 1 and rules.state() is not None and rules.state()["state"] == "active",
        (len(rules.calls), rules.state()))
rules = mod.calls_mod.CallRules(False)
rules.app({"type": "alert", "category": "call", "n": 1, "pkg": "com.android.dialer", "app": "Phone",
           "title": "Example Revive"}, now=1.0)
rules.app({"type": "gone", "n": 1}, now=1.1)
rules.app({"type": "alert", "category": "call", "n": 2, "pkg": "com.android.dialer", "app": "Phone",
           "title": "Example Revive"}, now=6.0)
L.check("after 3 s the next alert is a new ringing call",
        len(rules.calls) == 1 and rules.state()["state"] == "ringing", rules.state())

# 4. commands and sentences, no answer-here and no mute
rules = mod.calls_mod.CallRules(False)
rules.link(True)
rules.hfp("/call/1", {"State": "incoming", "Name": NAME, "LineIdentification": NUMBER}, now=1.0)
cid = rules.state()["id"]
dec = rules._sync()
opt.calls.rules = rules
ok, text = opt.calls.command(["call", cid, "show"])
L.check("show is accepted and asks the option to open the panel", ok and text == "", (ok, text))
dec, text = rules.command(cid, "answer-phone")
L.check("answer-phone on a ringing call is accepted with no sentence and hides the pop-up",
        text == "" and not any(d["do"] == "hfp" for d in dec)
        and any(d["do"] == "close" for d in dec) and rules.calls[cid].dismissed
        and rules.state()["answered_on_phone"] is True, (text, dec, rules.state()))
dec, text = rules.command(cid, "decline")
L.check("decline on a ringing linked call sends one Hangup decision and no sentence",
        text == "" and dec and dec[0]["do"] == "hfp" and dec[0]["op"] == "decline", (text, dec))
dec, text = rules.command(cid, "hangup")
L.check("hangup on a ringing call re-reads before hanging up", text == "" and dec and dec[0]["op"] == "decline", (text, dec))
# answered meanwhile: not ringing anymore
rules.hfp("/call/1", {"State": "active", "Name": NAME, "LineIdentification": NUMBER}, now=2.0)
rules._sync()
dec, text = rules.command(cid, "decline")
L.check("break: decline hanging up a call answered meanwhile: not ringing makes no Hangup",
        text == "That call isn't ringing." and not dec, (text, dec))
dec, text = rules.command(cid, "hangup")
L.check("hangup on an active linked call sends Hangup", text == "" and dec and dec[0]["op"] == "hangup", (text, dec))
dec, text = rules.command(cid, "answer-here")
L.check("break: answer-here acting: always refused with the fixed sentence and no call decision",
        text == "Couldn't answer from here. Answer on the phone." and not dec, (text, dec))
for verb in ("mute", "unmute"):
    dec, text = rules.command(cid, verb)
    L.check(f"break: {verb} acting: always says the sound is on your phone",
            text == "The sound is on your phone." and not dec, (text, dec))
dec, text = rules.command("0123abcd", "decline")
L.check("a stale call id says the call has ended", text == "That call has ended." and not dec, (text, dec))
dec, text = rules.command(cid, "answer")
L.check("another verb says the command wasn't understood",
        text == "That command wasn't understood." and not dec, (text, dec))

# link loss clears the call and never hangs up
out = rules.link(False)
L.check("break: a call ended on a link drop: the call clears and goes, with no Hangup decision",
        rules.state() is None and not any(d["do"] == "hfp" for d in out), (rules.state(), out))

# lock: caller name is never in the state and no popup; unlock brings the card back
rules = mod.calls_mod.CallRules(False)
rules.link(True)
rules.hfp("/call/3", {"State": "incoming", "Name": NAME, "LineIdentification": NUMBER}, now=1.0)
rules._sync()
cid3 = rules.calls and rules.state()["id"]
out = rules.set_locked(True)
L.check("break: caller name in state while locked: no calls key and no popup",
        rules.state() is None and not any(d["do"] == "popup" for d in out)
        and not any(d["do"] == "hfp" for d in out), (rules.state(), out))
out = rules.set_locked(False)
L.check("after unlock a still ringing call has its card again and keeps its id",
        rules.state() is not None and rules.state()["id"] == cid3 and any(d["do"] == "popup" for d in out),
        (rules.state(), out))
out = rules.set_locked(True)
rules.set_locked(False)
L.check("locking sends no Hangup decision", not any(d["do"] == "hfp" for d in out), out)
dec, text = rules.command(cid3, "answer-phone")
dec, text = rules.command(cid3, "decline")
L.check("decline after unlock works", text == "" and dec and dec[0]["do"] == "hfp", (text, dec))

# locked command
rules.set_locked(True)
dec, text = rules.command(cid3, "decline")
L.check("a call command while locked says Unlock the computer first.",
        text == "Unlock the computer first." and not dec, (text, dec))
rules.set_locked(False)

# app call not linked: hangup and decline refused
rules = mod.calls_mod.CallRules(False)
rules.app({"type": "alert", "category": "call", "n": 5, "pkg": "com.android.dialer", "app": "Phone",
           "title": NAME}, now=1.0)
cid4 = rules.state()["id"]
dec, text = rules.command(cid4, "hangup")
L.check("break: hangup without link: Couldn't end it from here. Use the phone.",
        text == "Couldn't end it from here. Use the phone." and not dec, (text, dec))
dec, text = rules.command(cid4, "decline")
L.check("decline without a link says Couldn't decline from here. Use the phone.",
        text == "Couldn't decline from here. Use the phone." and not dec, (text, dec))

# privacy: cleaned and limited name and number, never in a log
logs = []
rules = mod.calls_mod.CallRules(False, note=lambda e, c: logs.append((e, c)))
marks = [d for d in rules.hfp("/call/p", {"State": "incoming",
                                          "Name": "Example\x07 " + ("A" * 200),
                                          "LineIdentification": "+1 (555) 010-1234567890123456789012345678901234567890"},
                              now=1.0) if d["do"] == "popup"]
L.check("a caller name is cut to 80 characters and its number to 40",
        marks and len(marks[0]["headline"]) <= 81 and "Example" in marks[0]["headline"]
        and len(rules.state()["number"]) <= 40, marks[:1] if marks else marks)
L.check("no caller name or number is in any note", all(len(x) == 2 for x in logs)
        and not any(NAME in str(x) or NUMBER in str(x) for x in logs), logs)
L.check("every note word is from the closed list",
        all(e == "call" and c in ("ring", "end", "answer", "decline", "hangup", "locked", "failed") for e, c in logs),
        logs)

# 5. rule_missing means not installed, no ready name, its own need, and refused command
svc = Svc()
opt2 = mod.Option(svc)
opt2.calls.rule_missing = True
L.check("break: ready with rule_missing: installed false, names empty, need sound_rule_missing, takes_call false",
        opt2.installed() is False and opt2.names() == [] and opt2.takes_call() is False
        and opt2.need() == {"code": "sound_rule_missing",
                            "text": "Calls aren't set up on this computer: the sound rule is missing.",
                            "action": "setup", "label": "Set up"}
        and opt2.state() == {"calls": None}, (opt2.installed(), opt2.names(), opt2.need(), opt2.state()))
ok, text = opt2.command(["call", "0123abcd", "show"], None)
L.check("a call command while not ready says its sound-rule sentence",
        not ok and text == "Calls aren't set up on this computer: the sound rule is missing.", (ok, text))
# missing root files
FB.root_tree(work / "root2", ADDR)
(work / "root2" / "etc/pocketside/phone-bt").unlink()
mod.ROOT = work / "root2"
opt3 = mod.Option(Svc())
L.check("installed() is false without the root files", opt3.installed() is False and opt3.names() == [],
        (opt3.installed(), opt3.names()))
# changed rule content: global line is refused
mod.ROOT = root
(work / "root" / "etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf").write_text(
    'monitor.bluez.properties = { bluez5.telephony.default-reject-sco = true }\n')
opt4 = mod.Option(Svc())
L.check("break: a global reject line does not count as the scoped rule",
        opt4.installed() is False and opt4.names() == [], opt4.installed())
FB.root_tree(root, ADDR)

L.finish()
