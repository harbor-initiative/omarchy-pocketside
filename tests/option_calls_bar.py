#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The calls Card and Glyph in the bar on a hidden desktop: called places and ranks, the caller, number, state words
and buttons only when a call is there, Open/Answer on phone/Decline/Hang up sending their commands, the pick-up
line, no Answer here and no Mute, active shows Hang up, no call hides the card, and while locked no caller name,
number or button stands and the glyph is only its sign."""
import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

GLYPH = "\U000f03f6"
CALL = {"id": "0123abcd", "name": "Example Caller", "number": "5550101", "state": "ringing",
        "where": "phone", "muted": False, "can_answer_here": False,
        "answered_on_phone": False, "second": False}
ACTIVE = dict(CALL, state="active")
SECOND = dict(CALL, second=True)
ANSWERED = dict(CALL, answered_on_phone=True)

failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        top = quick.plugin(work)
        shutil.rmtree(top / "options" / "calls")
        shutil.copytree(HERE.parent / "options" / "calls", top / "options" / "calls")

        def make_case(name, calls, steps, locked=False, ready=True):
            fx = quick.load_state("connected-empty")
            fx["knobs"] = dict(fx["knobs"])
            st = copy.deepcopy(fx["state"])
            st["ready"] = [n for n in st["ready"] if n != "calls"] + (["calls"] if ready else [])
            st["calls"] = calls
            if locked:
                st["locked"] = True
            fx["knobs"]["locked"] = locked
            fx["state"] = st
            return quick.prepare(work, desk, top, name, fx, steps=steps)

        ringing_steps = [
            ("slots", "calls/Card calls/Glyph"),
            ("see", "Incoming call"),
            ("see", "Example Caller"),
            ("see", "5550101"),
            ("see", "Open"),
            ("see", "Answer on phone"),
            ("see", "Decline"),
            ("gone", "Hang up"),
            ("nowhere", "Answer here"),
            ("nowhere", "Mute"),
            ("nowhere", "Unmute"),
            ("part", "calls/Card", "rank", "50"),
            ("part", "calls/Glyph", "rank", "50"),
            ("part", "calls/Glyph", "glyph", GLYPH + " Examp\u2026"),
            ("press", "Open"),
            ("press", "Answer on phone"),
            ("see", "Pick up on your phone."),
            ("press", "Decline"),
        ]
        active_steps = [
            ("see", "On a call"),
            ("see", "Hang up"),
            ("see", "Open"),
            ("gone", "Decline"),
            ("gone", "Answer on phone"),
            ("part", "calls/Glyph", "glyph", GLYPH + " Examp\u2026"),
            ("press", "Hang up"),
        ]
        no_call_steps = [
            ("slots", "calls/Card calls/Glyph"),
            ("gone", "Incoming call"),
            ("gone", "Example Caller"),
            ("none", "Open"),
            ("part", "calls/Card", "shown", "false"),
            ("part", "calls/Glyph", "shown", "false"),
        ]
        locked_steps = [
            ("nowhere", "Example Caller"),
            ("nowhere", "5550101"),
            ("gone", "Open"),
            ("part", "calls/Glyph", "glyph", GLYPH),
            ("part", "calls/Glyph", "word", "Call"),
        ]
        second_steps = [
            ("see", "Second call"),
            ("see", "Example Caller"),
            ("gone", "On a call"),
            ("see", "Decline"),
        ]
        answered_steps = [
            ("see", "Pick up on your phone."),
            ("see", "Incoming call"),
            ("see", "Answer on phone"),
        ]
        cases = [
            make_case("ringing", CALL, ringing_steps),
            make_case("active", ACTIVE, active_steps),
            make_case("no-call", None, no_call_steps),
            make_case("locked", CALL, locked_steps, locked=True),
            make_case("second", SECOND, second_steps),
            make_case("answered", ANSWERED, answered_steps),
        ]
        rc, log, got = quick.run_cases(work, desk, cases)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("press Open sends call ID show", "pocketside [call] [0123abcd] [show]" in lines("ringing", 14),
              lines("ringing", 14))
        check("press Answer on phone sends call ID answer-phone",
              "pocketside [call] [0123abcd] [answer-phone]" in lines("ringing", 15), lines("ringing", 15))
        check("break: Answer here button present: no answer-here command is ever sent from the card",
              not any("answer-here" in x for v in got.get("ringing", {}).values() for x in v)
              and not any("answer-here" in x for v in got.get("active", {}).values() for x in v),
              got.get("ringing"))
        check("press Decline sends call ID decline", "pocketside [call] [0123abcd] [decline]" in lines("ringing", 17),
              lines("ringing", 17))
        check("press Hang up sends call ID hangup", "pocketside [call] [0123abcd] [hangup]" in lines("active", 6),
              lines("active", 6))
        check("break: a card with no call: no call button or word is on show and the card says shown false",
              not any("pocketside [call]" in x for v in got.get("no-call", {}).values() for x in v),
              got.get("no-call"))
        check("break: locked name shown: while locked no command is sent from the bar",
              not any(x for v in got.get("locked", {}).values() for x in v), got.get("locked"))
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "calls Card and Glyph show the call, send its commands and hide private words while locked"))
