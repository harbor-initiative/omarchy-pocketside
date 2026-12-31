#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shows every state of tests/bar/states on a hidden desktop, all in one Quickshell: the bar, its panel or its menu,
from state files written for that case. Each must show what EXPECT says, and no text may be cut, too big for its box,
outside its part, or lying over another text. With PK_PROOFS set, each state is drawn there in the dark and in the
light theme; view the pictures before accepting a change.
Usage: [PK_PROOFS=<folder>] python3 -I tests/bar_states.py [STATE ...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
DOT = " \u00b7 "
PHONE, AWAY = "\U000F011C", "\U000F0950"


def see(*words):
    return [("see", w) for w in words]


def gone(*words):
    return [("gone", w) for w in words]


# a mark on the photos that counts its presses
MARK = """import QtQuick

Item {
  property int count: 0
  function press() { count += 1 }
  implicitWidth: 24
  implicitHeight: 24

  Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: "k" + parent.count }
}
"""


def head(*parts):
    return DOT.join((SAY["head.connected"],) + parts)


# What each state must show (a text, or a title or head line of a part), or what the bar item must say.
EXPECT = {
    # the phone's app left out at setup: one line, no empty list and no button, also while the list is still "ready"
    "alerts-out": see(SAY["alerts.leftOut"]) + gone(SAY["alerts.empty"], SAY["pause.button"]),
    "ask": see(SAY["ask.title"], SAY["ask.save"], SAY["ask.no"]),
    "away": see("Your phone isn't nearby. Check that it is on.", "Sam") + gone(SAY["screen.close"]),
    "away-never": see(SAY["head.away"], SAY["tile.sound"]),
    "bar-away": [("is", "label", AWAY)],
    "bar-connected": [("is", "label", PHONE + " 80%"), ("is", "alertCountText", "12"), ("is", "urgent", "false"),
                      ("is", "tooltip", "Example phone, connected")],
    # a reason is shown as it is: nothing in it is read as a place for another value, or as markup
    "bar-odd-words": [("somewhere", "Try %2 again <soon> & wait")],
    "bar-setup": [("is", "label", SAY["bar.setup"])],
    "bar-stopped": [("is", "label", AWAY + " " + SAY["bar.stopped"]), ("is", "urgent", "true")],
    "broken-option": see(SAY["choices.title"], SAY["option.broken"]),
    "charging": see(head("55%", SAY["head.charging"])),
    "code": see(SAY["alerts.copy"]),
    "connected-empty": see("Example phone", head("80%"), SAY["screen.open"], SAY["alerts.empty"], SAY["tile.sound"],
                           SAY["tile.clipboard"]),
    "eight-tiles": see(SAY["tile.sound"], SAY["tile.clipboard"], "Ring", "Folio", "Battery", "Quiet", "Calls",
                       "Internet"),
    "finish-setup": see(SAY["finish.title"], SAY["finish.button"]),
    "first-run": see(SAY["setup.title"], SAY["setup.what"], SAY["setup.puts"], SAY["setup.reads"], SAY["setup.asks"],
                     SAY["setup.button"]),
    "full": see(head(SAY["battery.full"], SAY["head.charging"])),
    "keys-page": see(SAY["keys.title"], SAY["keys.without"], "Super + W"),
    "locked": see(SAY["locked.alerts"]) + [("nowhere", "Secret sender"), ("nowhere", "Secret words")],
    "locked-transfer": see(SAY["transfer.toNoName"]),
    "many-alerts": see("Sam 1", "Show 8 more"),
    "menu": see(SAY["menu.openPhone"], SAY["menu.sound"], SAY["menu.clipboard"], SAY["menu.pause"],
                SAY["menu.reconnect"]),
    "menu-away": see(SAY["menu.reconnect"], SAY["menu.log"]) + gone(SAY["menu.openPhone"]),
    "menu-newer": see(SAY["menu.log"]) + gone(SAY["menu.start"], SAY["menu.reconnect"]),
    "menu-option": see("Example"),
    "menu-paused": see(SAY["pause.resume"]) + gone(SAY["menu.pause"]),
    "menu-setup": see(SAY["menu.setup"]) + gone(SAY["menu.log"]),
    "menu-stopped": see(SAY["menu.start"], SAY["menu.log"]),
    # a service that is newer than the bar: the plugin is to be updated, and nothing is to be started
    "newer": see(SAY["need.pluginOld"].replace("%1", "omarchy plugin update harbor-initiative.pocketside"))
    + gone(SAY["stopped.start"], SAY["stopped.title"]) + [("is", "status", "newer"), ("is", "urgent", "true")],
    "not-running": see(SAY["stopped.title"], SAY["stopped.start"], SAY["menu.log"]),
    "notice": see("Your phone did not answer. Try again in a moment."),
    "old-state": see(SAY["stale.title"], SAY["stopped.start"]),
    "one-option": see("Ring", "A line of an option"),
    # P on a photo calls its mark's press()
    "photo-key": [("onphoto", 0), ("key", "P"), ("see", "k1"), ("see", "k0")],
    "opening": see(SAY["screen.opening"]),
    "options-page": see(SAY["choices.title"], SAY["switch.clipboard.title"]),
    "paused-long": see(SAY["alerts.paused"], SAY["pause.resumeShort"]),
    "quiet": see(head("80%", SAY["head.charging"], SAY["head.quiet"])),
    "phone-locked": see("Sam 1"),
    "phone-old": see("Your phone's copy of Pocketside needs an update. Run pocketside update.", "Update"),
    "phone-open": see(SAY["screen.close"]),
    "photos": see(SAY["photos.title"], SAY["photos.more"], SAY["files.send"]),
    "photos-all": see(SAY["alerts.showFewer"]),
    "photos-error": see("Could not read the phone's photos. Press Retry.", SAY["photos.retry"]),
    "photos-error-long": [("lines", "Could not read", 4)],
    "photos-loading": see(SAY["photos.loading"]),
    "reply-changed": see(SAY["reply.checked"]),
    "reply-closed": see(SAY["reply.closed"], "Yes, at noon"),
    "reply-gone": see(SAY["reply.lost"], SAY["reply.discard"], "Yes, at noon"),
    "reply-long": see(SAY["reply.long"]),
    "reply-lost": see(SAY["reply.lostSent"], "Yes, at noon"),
    "reply-refused": see(SAY["reply.refused"]),
    "reply-unsure": see(SAY["reply.unconfirmed"]),
    "right-to-left": see(SAY["photos.title"]),
    "service-old": see(SAY["need.serviceOld"], SAY["need.serviceOldButton"]),
    "silenced": see(SAY["silenced.title"], "News", "Chat"),
    "silenced-empty": see(SAY["silenced.empty"]),
    "sound-not-ready": see(SAY["tile.clipboard"]) + gone(SAY["tile.sound"]),
    "starting": see(SAY["starting.title"], SAY["starting.text"]),
    # a time a month ahead is no fresh state, and is looked at again soon
    "time-ahead": see(SAY["stale.title"], SAY["stopped.start"]) + [("is", "status", "stale"), ("looks", "")],
    "transfer": see(SAY["transfer.cancel"]),
}

proofs = Path(os.environ["PK_PROOFS"]) if os.environ.get("PK_PROOFS") else None
wanted = sys.argv[1:]
# a fixture marked "helper" is only a change that happens in another case
names = [p.stem for p in sorted(quick.STATES.glob("*.json")) if not quick.load_state(p.stem).get("helper")]
# the language stays for the rest of the run, so the other direction of writing comes last
names.sort(key=lambda n: n == "right-to-left")
if wanted:
    names = [n for n in names if n in wanted]
# nothing that was asked for, or that something is expected of, is left out without a word
skipped = sorted(set(wanted or EXPECT) - set(names))
if skipped:
    sys.exit(quick.finish(True, "no state to run for " + " ".join(skipped)))

failed, drawn = [], 0
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        quick.option(top, "mark", {"PhotoItem.qml": MARK}, ["PhotoItem"])
        cases = []
        for light in ((False, True) if proofs else (None,)):
            for name in names:
                fx = quick.load_state(name)
                label = name if light is None else name + ("-light" if light else "-dark")
                out = Path(work, label + ".png") if proofs else None
                cases.append(quick.prepare(work, desk, top, label, fx, steps=EXPECT.get(name, []), out=out,
                                           light=light))
        cases.sort(key=lambda c: c["language"] != "en")
        # with pictures, the dark and the light ones are two runs: no run holds the lock for long
        # without pictures, two runs as well: on a busy computer one alone would not end in the time a run may hold
        # the lock
        batches = ([[c for c in cases if c["name"].endswith(e)] for e in ("-dark", "-light")] if proofs
                   else [b for b in (cases[:len(cases) // 2], cases[len(cases) // 2:]) if b])
        rc, logs = 0, []
        for batch in batches:
            code, log, _ = quick.run_cases(work, desk, batch, drawn=bool(proofs))
            rc, logs = rc or code, logs + [(code, log, batch)]
    finally:
        quick.stop_desktop(desk)
    failed = [bad for code, log, batch in logs for bad in quick.complaints(code, log, batch)]
    if proofs:
        proofs.mkdir(parents=True, exist_ok=True)
        for case in cases:
            raw = Path(case["out"])
            if not raw.exists() or raw.stat().st_size == 0:
                failed.append(case["name"] + ": no picture was drawn")
                continue
            back = [l.split('"')[1] for l in case["colors"].splitlines() if l.startswith("background ")][0]
            subprocess.run(["magick", str(raw), "-background", back, "-flatten", str(proofs / raw.name)],
                           check=True, timeout=60)
            drawn += 1
        print("%d pictures in %s" % (drawn, proofs))
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "%d states show what they should, with no cut, overlapping or outside text"
                      % len(names)))
