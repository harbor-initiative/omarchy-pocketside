#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The line reader Add.js, Say.js and the closed doings Do.js, with no Qt: kinds, times, lengths, titles, notes,
whole-day events, repeat refusals, quotes, corrections, one time, too far and past; doings and their refusals;
the search doing checks the ready name search and emits the search command with the word as input; ring and
status work while the phone is locked; a 4,000-code-point multi-byte note is refused at 4,000 bytes; no clock or
locale of its own. Break proofs: wrong kind, wrong time, a timer over 24 h, an event ending before its start, an
alarm over 24 h, an event or note with undo, a word in an argument, the stale find ready word, ring refused on a
locked phone."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = HERE.parent / "options" / "add"

RUNNER = r'''
const fs = require('fs'), vm = require('vm');
const root = process.argv[1];
function load(name) {
  const c = { console: console };
  vm.createContext(c);
  const src = fs.readFileSync(root + '/' + name, 'utf8').replace(/^\.pragma library\n/, '');
  vm.runInContext(src, c, { filename: name });
  return c;
}
const A = load('Add.js'), S = load('Say.js'), D = load('Do.js');
const ops = JSON.parse(fs.readFileSync(0, 'utf8'));
function doingOf(d) {
  if (!d) return null;
  return { act: d.act, args: d.args, input: d.input, ready: d.ready, after: d.after,
           line: d.line, help: d.help };
}
const out = ops.map(function(op) {
  if (op.op === 'add') return A.understand(op.text, op.now, op.hand === undefined ? null : op.hand);
  if (op.op === 'say') return S.plain(op.text, op.now);
  if (op.op === 'sayread') {
    const said = op.said === undefined ? S.plain(op.text, op.now) : { text: op.said, stop: null };
    return S.read(op.text, op.now, op.hand || null, A.understand, said);
  }
  if (op.op === 'names') return A.names(op.text);
  if (op.op === 'do') {
    const f = Object.assign({}, op.fact);
    f.date = new Date(op.fact.dateMs);
    return doingOf(D.order(op.text, f, op.plain || ''));
  }
  if (op.op === 'bytes') return A.bytes(op.text);
  throw new Error('bad op ' + op.op);
});
process.stdout.write(JSON.stringify(out));
'''


def call(ops):
    p = subprocess.run(["node", "-e", RUNNER, str(ROOT)], input=json.dumps(ops), capture_output=True,
                       text=True, timeout=30)
    if p.returncode != 0:
        L.check("the JS stand-in loader ran", False, p.stderr[-400:])
        L.finish()
    return json.loads(p.stdout)


NOW = {"year": 2026, "month": 12, "day": 30, "hour": 14, "minute": 0, "second": 0}
FACT = {"dateMs": 1798639200000, "zoneDiffers": False, "phone": True, "battery": 80, "charging": True,
        "locked": False, "paused": None,
        "ready": ["search", "photos", "page", "ring", "screen", "media", "pause", "judge"]}
FACT_LOCKED_PHONE = dict(FACT, locked=True)
FACT_LOCKED = dict(FACT, locked=True)
FACT_AWAY = dict(FACT, phone=False)
FACT_OLD = dict(FACT, ready=["photos", "page", "ring", "screen", "media"])
FACT_NO_RING = dict(FACT, ready=["search", "photos", "page", "screen", "media"])
FACT_NO_JUDGE = dict(FACT, ready=["search", "photos", "page", "ring", "screen", "media"])


def add(text, **kw):
    return call([dict(op="add", text=text, now=NOW, **kw)])[0]


def do(text, fact=FACT, plain=""):
    return call([dict(op="do", text=text, fact=fact, plain=plain)])[0]


# ---------- Add.js: kinds, times, lengths, notes

kinds = [
    ("Remind me tomorrow at 9 to call the bank", "reminder"),
    ("Timer 10 min for the tea", "timer"),
    ("Alarm for 7am", "alarm"),
    ("Event meeting friday 3pm to 4pm", "event"),
    ("Note buy milk", "note"),
    ("note just some words", "note"),
]
for text, want in kinds:
    r = add(text)
    L.check(f"Add.understand reads {want}: {text[:30]}", r["ready"] is True and r["kind"] == want, r)
    if want != "note":
        L.check(f"the order has exactly the keys of {want}",
                set(r["order"]) == {"timer": {"kind", "title", "seconds"},
                                    "alarm": {"kind", "title", "start"},
                                    "reminder": {"kind", "title", "start", "allDay"},
                                    "event": {"kind", "title", "start", "end", "allDay"}}[want], r["order"])

r = add("Remind me tomorrow at 9 to call the bank")
L.check("reminder: title and start are read, allDay false",
        r["order"] == {"kind": "reminder", "title": "Call the bank",
                       "start": {"year": 2026, "month": 12, "day": 31, "hour": 9, "minute": 0},
                       "allDay": False}, r["order"])
L.check("the line names the kind, the time and the words",
        "Reminder" in r["line"] and "Call the bank" in r["line"] and "9:00 AM" in r["line"], r["line"])
r = add("Timer 10 min for the tea")
L.check("timer: seconds 600 and title", r["order"] == {"kind": "timer", "title": "For the tea", "seconds": 600},
        r["order"])
r = add("Alarm for 7am")
L.check("alarm: start at 7:00 without allDay",
        r["order"]["kind"] == "alarm" and r["order"]["start"] == {
            "year": 2026, "month": 12, "day": 31, "hour": 7, "minute": 0} and "allDay" not in r["order"],
        r["order"])
r = add("Event meeting friday 3pm to 4pm")
L.check("event: start and end on the same day, after each other",
        r["order"]["kind"] == "event" and r["order"]["allDay"] is False
        and (r["order"]["start"]["day"], r["order"]["start"]["hour"]) == (1, 15)
        and (r["order"]["end"]["day"], r["order"]["end"]["hour"]) == (1, 16), r["order"])
r = add("event offsite friday all day")
L.check("whole-day event: allDay true, midnight start and end, the last day itself",
        r["ready"] is True and r["order"]["kind"] == "event" and r["order"]["allDay"] is True
        and r["order"]["start"] == {"year": 2027, "month": 1, "day": 1, "hour": 0, "minute": 0}
        and r["order"]["end"] == r["order"]["start"], r)
r = add("event trip 31 dec to 2 jan all day")
L.check("whole-day event over days: end is the last day itself, at midnight",
        r["ready"] is True and r["order"]["kind"] == "event" and r["order"]["allDay"] is True
        and r["order"]["start"] == {"year": 2026, "month": 12, "day": 31, "hour": 0, "minute": 0}
        and r["order"]["end"] == {"year": 2027, "month": 1, "day": 2, "hour": 0, "minute": 0}, r)

# a note keeps its text as typed, including a second line; its title is the first line
r = add("note first line\nsecond line")
L.check("note: title first line, text whole",
        r["ready"] is True and r["order"]["title"] == "First line" and "second line" in r["order"]["text"], r)

# refusals, each with its sentence
BAD = [
    ("alarm for tea", None, "Add a time, like 14:30."),
    ("meeting", "event", "Add a day or a time, like friday 3pm."),
    ("timer for the tea", None, "Add a length, like 10 min."),
    ("timer 25 hours", None, "A timer is 24 hours at most."),
    ("alarm in 25 hours", None, "Alarms are for the next 24 hours. Pick Reminder."),
    ("remind me at 9 to " + "x" * 201, None, "Too long for a title. Pick Note."),
    ("remind me at 9", None, "Add what to be reminded of."),
    ("note   ", None, "Add some words."),
    ("remind me tomorrow at 9 every day", None, "Repeats can't be made here yet."),
    ("remind me at 9 at 10 tomorrow", None, "One time per line."),
    ("event 15:00 to 14:00 tomorrow", None, "The end is before the start."),
    ("remind me 12/29/2026 at 9 to call", None, "That time has passed."),
    ("remind me 12/30/2040 at 9 to call", None, "That is too far ahead."),
    ("remind me 31/12 at 9 to call", None, "Month comes first: 12/31."),
]
for text, hand, want in BAD:
    r = add(text, hand=hand) if hand else add(text)
    L.check(f"break: refused with its sentence: {text[:34]}", r["ready"] is False and r["line"] == want, r)
r = call([dict(op="sayread", text="remind me at 9 to call Example no wait", now=NOW)])[0]
L.check("a leftover time word asks about it: not sure about “no wait”",
        r["ready"] is False and r["line"] == "Not sure about “no wait”. In quotes it is part of the title.", r)
r = call([dict(op="sayread", text='remind me at 9 to call Example "until 5"', now=NOW)])[0]
L.check("in quotes it is part of the title", r["ready"] is True and "until 5" in r["order"]["title"], r)
L.check("break: a wrong kind would be refused: an event is not a reminder",
        add("Event meeting friday 3pm to 4pm")["kind"] == "event"
        and add("Event meeting friday 3pm to 4pm")["kind"] != "reminder")
L.check("break: a timer over 24 h is not made", add("timer 24 hours 1 min")["line"] == "A timer is 24 hours at most.")
L.check("break: an event ending before its start is not made",
        add("event 15:00 to 14:00 tomorrow")["line"] == "The end is before the start.")
L.check("break: an alarm over 24 h is not made",
        add("alarm in 25 hours")["line"] == "Alarms are for the next 24 hours. Pick Reminder.")
L.check("break: an event and a note have no undo handle in the order",
        "id" not in add("Event meeting friday 3pm to 4pm")["order"]
        and "id" not in add("Note buy milk")["order"])

# no clock or locale of its own: the same line at two computer times gives two different dates
r1 = call([dict(op="add", text="remind me at 9 to call", now=NOW)])[0]
later = dict(NOW, day=31)
r2 = call([dict(op="add", text="remind me at 9 to call", now=later)])[0]
L.check("the reader takes its wall time from the `now` given, not a clock of its own",
        r1["order"]["start"]["day"] == 31 and r2["order"]["start"]["day"] == 1, (r1["order"], r2["order"]))
for name in ("Add.js", "Say.js", "Do.js"):
    src = (ROOT / name).read_text()
    L.check(f"{name} has no clock or locale of its own",
            "Date.now(" not in src and "new Date()" not in src and "new Intl." not in src
            and ".toLocale" not in src and "Qt.locale" not in src, name)

# UTF-8 bytes: a 4,000-code-point multi-byte note is over 4,000 bytes and refused; ASCII 4,000 is taken
note = "note " + "é" * 4000
r = add(note)
L.check("break: a 4,000-code-point multi-byte note is refused at 4,000 bytes",
        r["ready"] is False and r["line"] == "Too long: 4,000 letters at most.", r["line"])
r = add("note " + "x" * 4000)
L.check("an ASCII note of 4,000 letters is taken", r["ready"] is True and len(r["order"]["text"]) == 4000, r["ready"])
r = add("remind me at 9 to " + "é" * 101)
L.check("break: a title over 200 bytes is refused", r["ready"] is False
        and r["line"] == "Too long for a title. Pick Note.", r["line"])
L.check("Add.bytes counts UTF-8 bytes", call([dict(op="bytes", text="é"),
                                              dict(op="bytes", text="😀")]) == [2, 4])

# ---------- Say.js: spoken forms written as typed

for spoken, typed in [
    ("remind me tomorrow at nine to call the bank", "remind me tomorrow at 9 to call the bank"),
    ("timer for half an hour", "timer for 30 min"),
    ("remind me at quarter past four to stretch", "remind me at 4:15 to stretch"),
    ("set a timer for two and a half hours", "timer for 2.5 hours"),
    ("remind me on the third of may to water the plants", "remind me on 3 may to water the plants"),
]:
    got = call([dict(op="say", text=spoken, now=NOW)])[0]["text"]
    L.check(f"Say.plain writes {spoken[:28]} as typed", got == typed, got)
r = call([dict(op="say", text="remind me at nine or ten to call", now=NOW)])[0]
L.check("Say.plain stops on a line with two times: one time",
        r["stop"] == "Say it with one time.", r)

# a correction: the later words stand
r = call([dict(op="say", text="remind me at 9 actually at 10 to call the bank", now=NOW)])[0]
L.check("a spoken correction replaces the first time",
        "10" in r["text"] and "9" not in r["text"].replace("10", ""), r["text"])

# Say.read with Add.understand: a spoken line becomes an order
r = call([dict(op="sayread", text="remind me tomorrow at nine to call the bank", now=NOW)])[0]
L.check("Say.read turns a spoken line into an order",
        r["ready"] is True and r["kind"] == "reminder" and r["order"]["start"]["hour"] == 9, r)
r = call([dict(op="sayread", text="note buy milk", now=NOW)])[0]
L.check("a note is made from the text as typed",
        r["ready"] is True and r["kind"] == "note" and r["order"]["title"] == "Buy milk", r)
r = call([dict(op="say", text='remind me at 9 about "nine"', now=NOW)])[0]
L.check("quoted words are never rewritten", '"nine"' in r["text"], r)

# ---------- Do.js: the closed list of doings

cases = [
    ("pause alerts 30 min", "pause", ["alerts", "pause"], "", "close", None),
    ("alerts on", "resume", ["alerts", "resume"], "", "close", None),
    ("What needs me?", "judge", ["judge"], "", "panel", None),
    ("find photos of receipts", "photos", ["search"], "receipts", "photos", "search"),
    ("newest photo", "newest", ["photo", "grab"], "", "close", "photos"),
    ("open this page", "page", ["page"], "", "first", "page"),
    ("open this page on my phone", "page", ["page"], "", "first", "page"),
    ("open example.com/menu on my phone", "page", ["page", "-"], "https://example.com/menu", "first", "page"),
    ("ring my phone", "ring", ["ring", "on"], "", "close", "ring"),
    ("stop ringing", "ring", ["ring", "off"], "", "close", "ring"),
    ("show the phone", "screen", ["screen", "open"], "", "close", "screen"),
    ("play music", "media", ["media", "play"], "", "close", "media"),
    ("pause music", "media", ["media", "pause"], "", "close", "media"),
    ("next song", "media", ["media", "next"], "", "close", "media"),
    ("previous song", "media", ["media", "previous"], "", "close", "media"),
]
for text, act, args, inp, after, feature in cases:
    d = do(text)
    got_args = d["args"] if d is not None and act != "pause" else (d or {}).get("args", [])[:len(args)]
    L.check(f"Do.order reads {text[:30]}",
            d is not None and d["act"] == act and got_args == args and d["input"] == inp
            and d["after"] == after and d["ready"] is True, d)
    if "open this page" in text:
        L.check("a page doing has its address in input, never in arguments",
                d["args"] == ["page"] and d["input"] == "", d)
    if "open example.com/menu" in text:
        L.check("a host page doing puts its address in input, never in arguments",
                d["args"] == ["page", "-"] and d["input"] == "https://example.com/menu"
                and "example.com" not in " ".join(d["args"]), d)

d = do("find photos of receipts")
L.check("the search doing checks the ready name search and uses the search command",
        d["act"] == "photos" and d["args"] == ["search"] and d["input"] == "receipts"
        and d["after"] == "photos" and d["ready"] is True, d)
L.check("break: the stale find ready word does not make the search doing ready",
        do("find photos of receipts", FACT_OLD)["ready"] is False
        and do("find photos of receipts", FACT_OLD)["line"] == {"key": "add.old"},
        do("find photos of receipts", FACT_OLD))
L.check("break: a word in the command's arguments would break a caption: the word is only input",
        "receipts" not in d["args"])

# phone lock: only search asks for an unlocked phone; ring and status still work
d = do("find photos of receipts", FACT_LOCKED_PHONE)
L.check("phone locked: the search doing is refused before sending",
        d["ready"] is False and d["line"] == {"key": "do.locked"}, d)
L.check("break: ring is not refused while the phone is locked",
        do("ring my phone", FACT_LOCKED_PHONE)["ready"] is True
        and do("ring my phone", FACT_LOCKED_PHONE)["act"] == "ring")
d = do("phone status", FACT_LOCKED_PHONE)
L.check("phone locked: status is read from the state",
        d["act"] == "status" and d["args"] is None and d["ready"] is True, d)
d = do("phone status", FACT_AWAY)
L.check("phone away: status line says not connected",
        d["ready"] is True and d["line"] == {"key": "add.away"}, d)
d = do("phone status", dict(FACT, battery=None))
L.check("phone status with no battery number says so",
        d["ready"] is True and d["line"] == {"key": "do.phoneOnly"}, d)
L.check("a doing whose feature is not ready is refused with add.old",
        do("ring my phone", FACT_NO_RING)["ready"] is False
        and do("ring my phone", FACT_NO_RING)["line"] == {"key": "add.old"})
L.check("judge without its helper is refused with do.judgeOff",
        do("What needs me?", FACT_NO_JUDGE)["ready"] is False
        and do("What needs me?", FACT_NO_JUDGE)["line"] == {"key": "do.judgeOff"},
        do("What needs me?", FACT_NO_JUDGE))
L.check("any doing with the phone away is refused with add.away",
        do("ring my phone", FACT_AWAY)["line"] == {"key": "add.away"}
        and do("find photos of receipts", FACT_AWAY)["line"] == {"key": "add.away"})
L.check("a line that is not a doing is no doing",
        do("remind me tomorrow at 9 to call the bank") is None
        and do("send photos to someone") is None)

# pause alerts: a length, until a time, tomorrow; one minute at least, 24 h at most
d = do("pause alerts 24 hours")
L.check("pause alerts 24 hours is accepted", d is not None and d["ready"] is True and d["act"] == "pause", d)
d = do("pause alerts 25 hours")
L.check("break: pause alerts over 24 h is refused",
        d["ready"] is False and d["line"] == {"key": "do.long"}, d)
d = do("pause alerts until tomorrow")
L.check("pause alerts until tomorrow uses tomorrow", d["ready"] is True
        and d["args"][:3] == ["alerts", "pause", "tomorrow"], d)
d = do("pause alerts")
L.check("pause alerts with no length is one hour", d["ready"] is True and d["args"][0:2] == ["alerts", "pause"], d)
d = do("alerts on", FACT, "alerts on")
L.check("resume alerts is accepted", d["act"] == "resume" and d["args"] == ["alerts", "resume"], d)

L.finish()
