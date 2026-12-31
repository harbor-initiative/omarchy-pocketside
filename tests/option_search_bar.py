#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The search parts in the bar on a hidden desktop: the magnifier in PhotosHead opens the line and makes the photos
show the search's own list; the Line's field, Enter, look(), Tab/Down, x, Escape and Retry work with the word only on
standard input; count and no-result messages; the option's error owns its Retry and the core Photos error/Retry stay
hidden; `/` opens the line but not from a field; a locked computer loads no search part and keeps no word."""
import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

CORE = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]
SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text())
BASE = quick.load_state("photos")["state"]

WIN_PHOTOS = '''import QtQuick
QtObject {
  id: root
  property var s: null
  property var act: null
  property bool locked: false
  property bool visible: true
  signal toPanel(string what, var args, string input)
  function start() { if (s && s.win && s.win.mode === "photos") toPanel("photos", [], "receipt") }
}
'''


def found(i, name):
    return {"id": i, "kind": "image", "name": name, "when": 1799998999, "thumb": "@RUN@/pocketside/thumbs/1.png",
            "path": ""}


def alert(aid="a1", title="Alpha"):
    return {"id": aid, "pkg": "example.mail", "app": "Mail", "title": title, "text": "Body", "when": 1799999940,
            "seen": "s1", "code": False, "reply": False, "clear": True, "open": True, "status": None, "sent": 0,
            "tried": 0, "refused": None, "icon": "", "mark": False}


def state(open=False, how="idle", items=(), total=None, more=False, error=None, locked=False, alerts=(),
          photos_error=None, win=False):
    s = copy.deepcopy(BASE)
    s["locked"] = locked
    s["alerts"] = list(alerts)
    s["unread"] = len(alerts)
    if photos_error is not None:
        s["photos"] = {"state": "error", "items": [], "error": {"code": "x", "text": photos_error}}
    s["ready"] = CORE + ["search"] + (["win"] if win else [])
    s["search"] = {"open": open, "state": how, "items": list(items), "error": error, "total": total,
                   "more": more}
    if win:
        s["win"] = {"mode": "photos"}
    return s


failed = []
work = quick.scratch()
try:
    cmd = Path(work, "cmd")
    cmd.write_text('''#!/bin/sh
{ printf 'pocketside'; for a in "$@"; do printf ' [%s]' "$a"; done; printf '\\n'; } >> "$PK_STUB_LOG"
if { [ "$1" = search ] && [ "$#" -eq 1 ]; } || { [ "$1" = alert ] && [ "$2" = reply ]; }; then
  IFS= read -r text
  printf 'stdin %s\\n' "$text" >> "$PK_STUB_LOG"
fi
exit 0
''', encoding="utf-8")
    cmd.chmod(0o755)
    desk = quick.start_desktop(work, keyboard=True)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        shutil.copytree(HERE.parent / "options" / "search", top / "options" / "search")
        quick.option(top, "win", {"Window.qml": WIN_PHOTOS}, ["Window"])

        def make_case(name, st, steps, locked=False, after=None):
            fx = {"knobs": {"part": "panel", "locked": locked, "command": str(cmd)},
                  "placed": {"v": 1, "done": True}, "state": st}
            c = quick.prepare(work, desk, top, name, fx, steps=list(steps))
            if after is not None:
                c["states"] = {"closed": json.dumps(quick.moved_to_now(after))}
            return c

        cases = [
            make_case("search-head", state(), [
                ("part", "search/PhotosHead", "shown", "true"),
                ("part", "search/PhotosHead", "source", ""),
                ("press", "Find a photo"),
            ]),
            make_case("search-open", state(open=True), [
                ("part", "search/PhotosHead", "source", "search"),
                ("part", "search/Line", "shown", "true"),
                ("keysin", "search/Line"),
                ("somewhere", "What's on it?"),
                ("gone", "Picture 1.jpg"),
            ]),
            make_case("search-type", state(open=True), [
                ("type", "receipt"),
                ("key", "Return"),
                ("somewhere", "receipt"),
            ]),
            make_case("search-result", state(open=True, how="ready", items=[found("f1", "Found one.jpg"),
                                                                            found("f2", "Found two.jpg")],
                                             total=5, more=False), [
                ("part", "search/PhotosHead", "source", "search"),
                ("see", "2 of 5"),
                ("onphoto", 0),
                ("key", "Return"),
            ]),
            make_case("search-more", state(open=True, how="ready", items=[found("f1", "Found one.jpg"),
                                                                           found("f2", "Found two.jpg")],
                                           total=50, more=True), [
                ("see", "2 of 50+"),
            ]),
            make_case("search-none", state(open=True, how="ready", items=[], total=0, more=False), [
                ("see", "Nothing found. Try one simple word, like receipt."),
                ("gone", "Retry"),
            ]),
            make_case("search-loading", state(open=True, how="loading", items=[found("f1", "Found one.jpg")],
                                              total=1, more=False), [
                ("see", "Searching..."),
                ("onphoto", 0),
            ]),
            make_case("search-error", state(open=True, how="error", error={"code": "x", "text": "Phone said no."},
                                            photos_error="Core photos failed."), [
                ("type", "receipt"),
                ("see", "Phone said no."),
                ("see", "Retry"),
                ("gone", "Core photos failed."),
                ("gone", SAY["photos.retry"] + "core"),
                ("press", "Retry"),
            ]),
            make_case("search-error-fallback", state(open=True, how="error", error=None), [
                ("see", "Couldn't search your phone's photos. Try again."),
                ("press", "Retry"),
            ]),
            make_case("search-escape", state(open=True, how="ready", items=[found("f1", "Found one.jpg")],
                                             total=1, more=False), [
                ("type", "zqmadeup"),
                ("key", "Escape"),
                ("is", "panelOpen", "true"),
                ("part", "search/Line", "fieldText", ""),
                ("nowhere", "zqmadeup"),
            ], after=state(open=False)),
            make_case("search-escape-panel", state(open=True, how="ready", items=[found("f1", "Found one.jpg")],
                                                    total=1, more=False), [
                ("type", "receipt"),
                ("key", "Escape"),
                ("state", "closed"),
                ("key", "Escape"),
                ("is", "panelOpen", "false"),
            ], after=state(open=False)),
            make_case("search-escape-idle", state(open=True), [
                ("type", "receipt"),
                ("key", "Escape"),
            ]),
            make_case("search-tab", state(open=True, how="ready", items=[found("f1", "Found one.jpg"),
                                                                          found("f2", "Found two.jpg")],
                                          total=2, more=False), [
                ("type", "receipt"),
                ("key", "Tab"),
                ("key", "Return"),
            ]),
            make_case("search-look", state(open=True, win=True), [
                ("is", "panelOpen", "true"),
                ("somewhere", "receipt"),
            ]),
            make_case("search-slash", state(alerts=[alert()]), [
                ("focus", "a1"),
                ("key", "/"),
            ]),
            make_case("search-slash-field", state(open=True), [
                ("type", "q"),
                ("key", "/"),
            ]),
            make_case("search-locked", state(open=True, how="ready", items=[found("f1", "Found one.jpg")],
                                             total=1, locked=True), [
                ("part", "search/PhotosHead", "source", "not loaded"),
                ("part", "search/Line", "shown", "not loaded"),
                ("nowhere", "Found one.jpg"),
                ("nowhere", "What's on it?"),
            ], locked=True),
        ]
        rc, log, got = quick.run_cases(work, desk, cases)
        failed += quick.complaints(rc, log, cases)

        def lines(name, step=None):
            groups = got.get(name, {})
            if step is None:
                return [x for v in groups.values() for x in v]
            return groups.get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("PhotosHead button sends search open",
              "pocketside [search] [open]" in lines("search-head", 2), lines("search-head", 2))
        check("Line takes the keyboard and shows the placeholder",
              not quick.complaints(rc, log, cases), quick.complaints(rc, log, cases)[:3])
        check("Enter sends search with the word on standard input only",
              "pocketside [search]" in lines("search-type", 1) and "stdin receipt" in lines("search-type", 1)
              and not any("receipt" in l and l.startswith("pocketside ") for l in lines("search-type", 1)),
              lines("search-type", 1))
        check("search list tiles come from the option's list and Enter fetches f1",
              "pocketside [photo] [get] [f1]" in lines("search-result", 3), lines("search-result", 3))
        check("more shows N of M+", not [f for f in failed if "2 of 50+" in f])
        check("loading keeps previous tiles and says Searching...",
              not [f for f in failed if "Searching..." in f])
        err = lines("search-error", 5)
        check("Retry sends search with the field word as stdin and never photos refresh",
              "pocketside [search]" in err and "stdin receipt" in err
              and not any(l == "pocketside [photos] [refresh]" for l in err), err)
        check("Retry with an empty field sends nothing",
              not any(l.startswith("pocketside ") for l in lines("search-error-fallback", 1)),
              lines("search-error-fallback", 1))
        esc = lines("search-escape")
        check("Escape closes the line with search close only (the service asks for photos refresh), panel stays open",
              "pocketside [search] [close]" in lines("search-escape", 1)
              and "pocketside [photos] [refresh]" not in lines("search-escape", 1), lines("search-escape", 1))
        check("Escape when idle sends only search close",
              "pocketside [search] [close]" in lines("search-escape-idle", 1)
              and "pocketside [photos] [refresh]" not in lines("search-escape-idle", 1),
              lines("search-escape-idle", 1))
        tab = lines("search-tab")
        check("Tab in the field moves the keyboard to the first found tile",
              "pocketside [photo] [get] [f1]" in lines("search-tab", 2), lines("search-tab", 2))
        look = lines("search-look")
        check("look(word) sets the field and sends search with the word as stdin",
              "pocketside [search]" in look and "stdin receipt" in look and any(True for _ in look), look)
        slash = lines("search-slash")
        check("/ opens the search line from the main page",
              "pocketside [search] [open]" in slash, slash)
        check("break: / in a focused field is not search open",
              not any(l == "pocketside [search] [open]" for l in lines("search-slash-field", 1)),
              lines("search-slash-field", 1))
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "search's PhotosHead and Line work in the bar and a lock shows nothing"))
