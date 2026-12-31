#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Bar changes, on a hidden desktop, all cases in one Quickshell. Made-up options declare the new
hooks: a Window's act(args, input, done) receives the failure sentence; toPanel opens the panel and runs, hands a word
to look(), runs "first" after a pause, runs "close" at once; escapePressed() takes Escape or falls back; "/" opens a
PhotosHead part's open() only with no field focused and not parked; toPictures() focuses the first photo; AlertList
sorts marked rows first without touching the part, shows no mark word or width for an unmarked row, updates when a
part's mark changes, and restores the old order when marks clear; a locked computer loads no Line/PhotosHead part and
keeps a Window hidden with s null and locked true; an option's photo list suppresses the core loading/error/Retry
block; Safe.alertOf keeps mark only as a boolean; a part without optional functions still works.
Usage: python3 -I tests/corec_bar_stage_c.py"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
CORE = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]
PHOTOS = quick.load_state("photos")["state"]["photos"]
FAILED = "Your phone did not answer. Try again in a moment."


def sends(*words):
    return "pocketside " + " ".join("[%s]" % w for w in words)


WIN = """import QtQuick
import Quickshell

QtObject {
  id: root
  property var s: null
  property var act: null
  property bool locked: false
  property bool visible: true
  property string result: ""
  signal toPanel(string what, var args, string input)
  function start() {
    var mode = s && s.win && s.win.mode ? s.win.mode : ""
    if (mode === "done" && act)
      act(["win", "ask"], "", function(code, sentence) { root.result = code + "|" + sentence })
    else if (mode === "panel") toPanel("panel", ["win", "panel"], "")
    else if (mode === "photos") toPanel("photos", [], "cat")
    else if (mode === "close") toPanel("close", ["win", "close"], "")
  }
}
"""

FIRSTWIN = """import QtQuick

QtObject {
  id: root
  property var s: null
  property var act: null
  property bool locked: false
  property bool visible: false
  signal toPanel(string what, var args, string input)
  function start() {
    if (s && s.firstwin && s.firstwin.go) toPanel("first", ["firstwin", "go"], "")
  }
}
"""

CHECKWIN = """import QtQuick

QtObject {
  id: root
  property var s: null
  property var act: null
  property bool locked: false
  property bool visible: false
  property Timer timer: Timer {
    interval: 50
    running: false
    onTriggered: root.act(["checkwin", "check"], "")
  }
  function start() {
    if (s && s.checkwin && s.checkwin.go) timer.start()
  }
}
"""

LINEASK = """import QtQuick
import "../../bar"

Column {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  property string result: ""
  Act {
    kind: "soft"
    text: "Ask line"
    onClicked: root.act(["lineask", "ask"], "", function(code, sentence) {
      root.result = code + "|" + sentence
    })
  }
}
"""

LINE_LOOK = """import QtQuick
import qs.Commons
import qs.Commons as Commons

Text {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  property string looked: ""
  width: parent ? parent.width : 100
  textFormat: Text.PlainText
  text: "%s" + looked
  color: Commons.Color.popups.text
  font.family: Style.font.family
  font.pixelSize: Style.font.body
  function look(word) { looked = String(word) }
}
"""

LINE_ESCAPE = """import QtQuick
import qs.Commons
import qs.Commons as Commons

Item {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  property int escaped: 0
  implicitHeight: field.height
  TextInput {
    id: field
    objectName: "field"
    width: parent.width
    height: 28
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
  function escapePressed() { escaped++; return %s }
}
"""

LINE_FIELD = """import QtQuick
import qs.Commons
import qs.Commons as Commons

Item {
  property var s: null
  property bool locked: false
  property var act: null
  implicitHeight: input.height
  TextInput {
    id: input
    objectName: "field"
    width: parent.width
    height: 28
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
}
"""

LINE_PICT = """import QtQuick
import "../../bar"

Column {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  signal toPictures()
  Act {
    kind: "soft"
    text: "Go pictures"
    onClicked: root.toPictures()
  }
}
"""

HEAD_PICT = """import QtQuick
import "../../bar"

Act {
  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  signal toPictures()
  kind: "soft"
  text: "Head pictures"
  onClicked: toPictures()
}
"""

LINE_PLAIN = """import QtQuick
import "../../bar"

Act {
  property var s: null
  property bool locked: false
  property var act: null
  kind: "soft"
  text: "Plain line"
  onClicked: act(["plain", "line"])
}
"""

ROW_DONE = """import QtQuick
import "../../bar"

MenuRow {
  id: root
  property var act: null
  property string result: ""
  label: "Row done"
  onClicked: root.act(["rowdone", "ask"], "", function(code, sentence) {
    root.result = code + "|" + sentence
  })
}
"""

PHOTOS_OPEN = """import QtQuick

Item {
  id: root
  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  property int opened: 0
  implicitWidth: 20
  implicitHeight: 20
  function open() { opened++ }
}
"""

PROBE = """import QtQuick

Item {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  readonly property bool shown: false
  property int tick: 0
  implicitWidth: 1
  implicitHeight: 1
  Timer {
    interval: 50
    repeat: true
    running: true
    onTriggered: root.tick++
  }
  function panelRoot() {
    var p = root.parent
    while (p && p.objectName !== "panelBody") p = p.parent
    return p
  }
  function collect(n, out, depth) {
    if (!n || depth > 40 || out.indexOf(n) >= 0) return
    out.push(n)
    var kids = n.children || []
    for (var i = 0; i < kids.length; i++) collect(kids[i], out, depth + 1)
    if (n.contentItem) collect(n.contentItem, out, depth + 1)
  }
  function rowText(row) {
    var all = []
    collect(row, all, 0)
    var head = null, width = 0
    for (var i = 0; i < all.length; i++) {
      var n = all[i]
      if (n.isRowHead === true) head = n
      if (n.modelData && n.modelData.slot && typeof n.width === "number") width += n.width
    }
    var name = head && head.Accessible ? head.Accessible.name : ""
    return row.modelData + ":" + (width > 0 ? "W" : "0") + ":" + name
  }
  readonly property string summary: {
    tick
    var p = panelRoot()
    if (!p) return "no-panel"
    var all = []
    collect(p, all, 0)
    var out = []
    for (var i = 0; i < all.length; i++)
      if (all[i].isAlertRow === true) out.push(rowText(all[i]))
    return out.join(" | ")
  }
}
"""

MARKER = """import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Act {
  id: marker
  property var item: null
  property var act: null
  readonly property bool shown: false
  property Component mark: markDot
  readonly property string markWord: item && item.mark ? "May need you" : ""
  Component {
    id: markDot
    Rectangle {
      implicitWidth: marker.item && marker.item.mark ? Style.space(8) : 0
      implicitHeight: marker.item && marker.item.mark ? Style.space(8) : 0
      radius: width / 2
      visible: !!(marker.item && marker.item.mark)
      color: Commons.Color.accent
    }
  }
}
"""

TOGGLE = """import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Act {
  id: toggler
  property var item: null
  property var act: null
  property Component mark: null
  readonly property string markWord: mark ? "Mark on" : ""
  kind: "soft"
  text: "Toggle mark"
  onClicked: mark = mark ? null : dot
  Component {
    id: dot
    Rectangle {
      implicitWidth: Style.space(8)
      implicitHeight: Style.space(8)
      radius: width / 2
      color: Commons.Color.accent
    }
  }
}
"""

FIND_HEAD = """import QtQuick
import "../../bar"

Act {
  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  property string source: "findlike"
  kind: "soft"
  text: "Find list"
}
"""

FIND_LINE = """import QtQuick
import qs.Commons
import qs.Commons as Commons

Text {
  id: root
  property var s: null
  property bool locked: false
  property var act: null
  readonly property bool shown: text !== ""
  width: parent ? parent.width : 100
  textFormat: Text.PlainText
  text: s && s.findlike && s.findlike.error ? s.findlike.error.text : ""
  color: Commons.Color.urgent
  font.family: Style.font.family
  font.pixelSize: Style.font.body
}
"""


def alert(id, title, mark=None, reply=False):
    a = {"id": id, "pkg": "example.mail", "app": "Mail", "title": title, "text": "Body", "when": 1799999940,
         "seen": "s1", "code": False, "reply": reply, "clear": True, "open": True, "status": None, "sent": 0,
         "tried": 0, "refused": None, "icon": ""}
    if mark is not None:
        a["mark"] = mark
    return a


def state_for(ready, alerts=None, photos=None, own=None):
    s = json.loads(json.dumps(quick.load_state("many-alerts")["state"]))
    s["ready"] = CORE + list(ready)
    if alerts is not None:
        s["alerts"] = alerts
        s["unread"] = len(alerts)
    if photos is not None:
        s["photos"] = photos
    for name, value in (own or {}).items():
        s[name] = value
    return s


def text_of(work, desk, state):
    raw = json.dumps(quick.moved_to_now(state))
    return raw.replace("@RUN@", str(desk["run_dir"])).replace("@WORK@", str(work))


def case(work, desk, top, name, state, knobs, steps=(), states=None):
    fx = {"knobs": knobs, "placed": {"v": 1, "done": True}, "state": state}
    c = quick.prepare(work, desk, top, name, fx, steps=list(steps))
    if states:
        c["states"] = {k: text_of(work, desk, v) for k, v in states.items()}
    return c


def cases(work, desk, top):
    panel, bar, menu = {"part": "panel"}, {"part": "bar"}, {"part": "menu"}
    two_marked = [alert("a1", "Alpha"), alert("a2", "Beta", mark=True), alert("a3", "Gamma", mark=True)]
    two_clear = [alert("a1", "Alpha"), alert("a2", "Beta"), alert("a3", "Gamma")]
    alpha_beta = [alert("a1", "Alpha"), alert("a2", "Beta", mark=True)]
    orig_ab = "a1:0:Alpha | a2:W:May need you, Beta"
    alpha_beta_reply = [alert("a1", "Alpha", reply=True), alert("a2", "Beta", mark=True, reply=True)]
    out = [
        # (1) a Window's done(code, sentence) receives the runner's failure sentence
        case(work, desk, top, "done-window", state_for(["win"], own={"win": {"mode": "done"}}),
             dict(bar, command="pk-fail"),
             [("part", "win/Window", "result", "1|" + FAILED)]),
        # (1) a panel part's done through the panel also receives it
        case(work, desk, top, "done-panel", state_for(["lineask"]), dict(panel, command="pk-fail"),
             [("press", "Ask line"), ("part", "lineask/Line", "result", "1|" + FAILED)]),
        # (1) a Row part's done through the menu also receives it
        case(work, desk, top, "done-row", state_for(["rowdone"]), dict(menu, command="pk-fail"),
             [("press", "Row done"), ("part", "rowdone/Row", "result", "1|" + FAILED)]),
        # (2) toPanel "panel" opens the panel and runs the command there
        case(work, desk, top, "to-panel", state_for(["win"], own={"win": {"mode": "panel"}}),
             dict(bar, command="pk-fail"),
             [("is", "panelOpen", "true"), ("see", FAILED)]),
        # (2) toPanel "photos" opens the panel and calls look(input) on the first part that has it
        case(work, desk, top, "to-photos",
             state_for(["win", "looker", "looker2"], own={"win": {"mode": "photos"}}), bar,
             [("is", "panelOpen", "true"), ("see", "looked:cat"), ("gone", "looked2:cat")]),
        # (2) toPanel "first" waits: a command sent 50 ms later reaches the runner first
        case(work, desk, top, "to-first",
             state_for(["firstwin", "checkwin"], own={"firstwin": {"go": True}, "checkwin": {"go": True}}),
             bar, [("wait", 400)]),
        # (2) toPanel "close" runs the command at once and leaves the panel closed
        case(work, desk, top, "to-close", state_for(["win"], own={"win": {"mode": "close"}}), bar,
             [("is", "panelOpen", "false")]),
        # (3) Escape reaches a part's escapePressed(); true keeps the part and the panel
        case(work, desk, top, "escape-true", state_for(["esctrue"]), panel,
             [("type", "a"), ("key", "Escape"), ("part", "esctrue/Line", "escaped", "1"),
              ("is", "panelOpen", "true"), ("is", "page", "main")]),
        # (3) escapePressed() false falls back to the bar's old Escape
        case(work, desk, top, "escape-false", state_for(["escfalse"]), panel,
             [("type", "a"), ("key", "Escape"), ("part", "escfalse/Line", "escaped", "1"),
              ("is", "panelOpen", "false")]),
        # (4) "/" on the main page with no field calls open()
        case(work, desk, top, "slash-open", state_for(["opener"], alerts=[alert("a1", "Alpha")]), panel,
             [("part", "opener/PhotosHead", "opened", "0"), ("focus", "a1"), ("key", "/"),
              ("part", "opener/PhotosHead", "opened", "1")]),
        # (4) "/" with a field focused is the field's own key
        case(work, desk, top, "slash-field", state_for(["opener", "fieldline"]), panel,
             [("type", "q"), ("key", "/"), ("part", "opener/PhotosHead", "opened", "0")]),
        # (4) "/" is not taken while the keyboard waits parked after a lost reply field
        case(work, desk, top, "slash-parked",
             state_for(["opener"], alerts=[alert("a1", "Alpha", reply=True)], own={"opener": {}}),
             dict(panel, openId="a1", replyId="a1"),
             [("type", "draft"), ("state", "gone"), ("key", "/"),
              ("part", "opener/PhotosHead", "opened", "0"), ("key", "Escape"), ("state", "back"),
              ("focus", "a1"), ("key", "/"), ("part", "opener/PhotosHead", "opened", "1")],
             states={"gone": state_for(["opener"], alerts=[], own={"opener": {}}),
                     "back": state_for(["opener"], alerts=[alert("a1", "Alpha")], own={"opener": {}})}),
        # (5) toPictures scrolls to the photos and puts the keyboard on the first photo
        case(work, desk, top, "to-pictures", state_for(["pict"], photos=PHOTOS), panel,
             [("press", "Go pictures"), ("keysin", ""), ("key", "Return")]),
        # (5) toPictures from a PhotosHead part too
        case(work, desk, top, "to-pictures-head", state_for(["pichead"], photos=PHOTOS), panel,
             [("press", "Head pictures"), ("key", "Return")]),
        # (6)(8)(9) marked rows sort first; marked has word and width, unmarked has neither
        case(work, desk, top, "sort-marked",
             state_for(["probe", "marker"], alerts=two_marked), panel,
             [("part", "probe/Line", "summary",
               "a2:W:May need you, Beta | a3:W:May need you, Gamma | a1:0:Alpha")]),
        # (6)(9) clearing returns the rows' old order and removes every mark word and width
        case(work, desk, top, "sort-cleared", state_for(["probe", "marker"], alerts=two_clear), panel,
             [("part", "probe/Line", "summary", "a1:0:Alpha | a2:0:Beta | a3:0:Gamma")]),
        # (6) a state change that clears the marks puts the rows back in their old order
        case(work, desk, top, "sort-clear-live", state_for(["probe", "marker"], alerts=two_marked), panel,
             [("part", "probe/Line", "summary",
               "a2:W:May need you, Beta | a3:W:May need you, Gamma | a1:0:Alpha"),
              ("state", "clear"),
              ("part", "probe/Line", "summary", "a1:0:Alpha | a2:0:Beta | a3:0:Gamma")],
             states={"clear": state_for(["probe", "marker"], alerts=two_clear)}),
        # (6) no sort while a reply is open
        case(work, desk, top, "sort-reply", state_for(["probe", "marker"], alerts=alpha_beta_reply),
             dict(panel, openId="a1", replyId="a1"),
             [("part", "probe/Line", "summary", "a1:0:Alpha | a2:W:May need you, Beta")]),
        # (6) no sort while a row has the keyboard
        case(work, desk, top, "sort-keyboard", state_for(["probe", "marker"], alerts=alpha_beta), panel,
             [("focus", "a2"), ("part", "probe/Line", "summary", orig_ab)]),
        # (6) no sort while the menu is open
        case(work, desk, top, "sort-menu", state_for(["probe", "marker"], alerts=alpha_beta), panel,
             [("menu",), ("part", "probe/Line", "summary", orig_ab)]),
        # (9) a part's mark change adds and removes the dot without a part change
        case(work, desk, top, "mark-toggle",
             state_for(["probe", "toggle"], alerts=[alert("a1", "Alpha")]), panel,
             [("part", "probe/Line", "summary", "a1:0:Alpha"), ("row", "a1"), ("press", "Toggle mark"),
              ("part", "probe/Line", "summary", "a1:W:Mark on, Alpha"), ("press", "Toggle mark"),
              ("part", "probe/Line", "summary", "a1:0:Alpha")]),
        # (9) locked has no mark word and no panel place loaded
        case(work, desk, top, "mark-locked",
             state_for(["probe", "marker", "looker", "opener"],
                       alerts=[alert("a1", "Beta", mark=True)]), dict(panel, locked=True),
             [("nowhere", "May need you"), ("gone", "Beta"),
              ("part", "probe/Line", "summary", "not loaded"),
              ("part", "looker/Line", "looked", "not loaded"),
              ("part", "opener/PhotosHead", "opened", "not loaded")]),
        # Window stays loaded while locked, with s null, locked true and hidden
        case(work, desk, top, "window-locked", state_for(["win"], own={"win": {"mode": "done"}}),
             dict(bar, locked=True),
             [("part", "win/Window", "locked", "true"), ("part", "win/Window", "s", "null"),
              ("part", "win/Window", "visible", "false")]),
        # (7) an option list suppresses the core Photos error block and its Retry
        case(work, desk, top, "photos-option-error",
             state_for(["findlike"], own={"findlike": {
                 "state": "error", "items": [], "error": {"code": "x", "text": "Option list failed."}}}), panel,
             [("see", "Option list failed."), ("gone", SAY["photos.retry"]),
              ("gone", SAY["photos.error"])]),
        # (7) and its loading text
        case(work, desk, top, "photos-option-loading",
             state_for(["findlike"], own={"findlike": {"state": "loading", "items": [], "error": None}}), panel,
             [("gone", SAY["photos.loading"])]),
        # (7) Photos shows the option list's own items
        case(work, desk, top, "photos-option-items",
             state_for(["findlike"], own={"findlike": {
                 "state": "ready", "items": [{"id": "f1", "kind": "image", "name": "found.jpg",
                                             "when": 1799998999, "thumb": "", "path": ""}], "error": None}}),
             panel, [("onphoto", 0), ("key", "Return")]),
        # a part missing every optional function still loads and its control sends its command
        case(work, desk, top, "plain-part", state_for(["plain"]), panel,
             [("key", "/"), ("press", "Plain line"), ("is", "panelOpen", "true")]),
    ]
    return out


failed = []
work = quick.scratch()
try:
    # (8) Safe.alertOf keeps mark only as a boolean
    raw = {"v": 1, "time": 100, "alerts": [
        {"id": "a", "mark": True}, {"id": "b", "mark": 1}, {"id": "c", "mark": "true"},
        {"id": "d", "mark": False}, {"id": "e", "mark": {"x": 1}}, {"id": "f"}]}
    parsed = quick.parse_state(raw)
    marks = [a.get("mark") for a in parsed["alerts"]]
    if marks != [True, False, False, False, False, False] or any(type(m) is not bool for m in marks):
        failed.append("Safe.alertOf mark: %r" % (marks,))
    desk = quick.start_desktop(work, keyboard=True)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        quick.option(top, "win", {"Window.qml": WIN}, ["Window"])
        quick.option(top, "firstwin", {"Window.qml": FIRSTWIN}, ["Window"])
        quick.option(top, "checkwin", {"Window.qml": CHECKWIN}, ["Window"])
        quick.option(top, "lineask", {"Line.qml": LINEASK}, ["Line"])
        quick.option(top, "looker", {"Line.qml": LINE_LOOK % "looked:"}, ["Line"])
        quick.option(top, "looker2", {"Line.qml": LINE_LOOK % "looked2:"}, ["Line"])
        quick.option(top, "esctrue", {"Line.qml": LINE_ESCAPE % "true"}, ["Line"])
        quick.option(top, "escfalse", {"Line.qml": LINE_ESCAPE % "false"}, ["Line"])
        quick.option(top, "opener", {"PhotosHead.qml": PHOTOS_OPEN}, ["PhotosHead"])
        quick.option(top, "fieldline", {"Line.qml": LINE_FIELD}, ["Line"])
        quick.option(top, "pict", {"Line.qml": LINE_PICT}, ["Line"])
        quick.option(top, "pichead", {"PhotosHead.qml": HEAD_PICT}, ["PhotosHead"])
        quick.option(top, "plain", {"Line.qml": LINE_PLAIN}, ["Line"])
        quick.option(top, "rowdone", {"Row.qml": ROW_DONE}, ["Row"])
        quick.option(top, "probe", {"Line.qml": PROBE}, ["Line"])
        quick.option(top, "marker", {"AlertItem.qml": MARKER}, ["AlertItem"])
        quick.option(top, "toggle", {"AlertItem.qml": TOGGLE}, ["AlertItem"])
        quick.option(top, "findlike", {"PhotosHead.qml": FIND_HEAD, "Line.qml": FIND_LINE},
                     ["PhotosHead", "Line"])
        built = cases(work, desk, top)
        rc, log, got = quick.run_cases(work, desk, built)
    finally:
        quick.stop_desktop(desk)
    failed += quick.complaints(rc, log, built)
    stub = Path(work, "stub.log")
    lines = stub.read_text(encoding="utf-8").splitlines() if stub.exists() else []
    commands = [l for l in lines if not l.startswith("pk-mark ") and l != "pocketside [locked] [no]"]
    for expected in (sends("win", "close"), sends("photo", "get", "p1"), sends("plain", "line")):
        if expected not in commands:
            failed.append("command not sent: " + expected)
    check = [i for i, l in enumerate(commands) if l == sends("checkwin", "check")]
    first = [i for i, l in enumerate(commands) if l == sends("firstwin", "go")]
    if not check or not first:
        failed.append("toPanel first commands missing: check %r first %r" % (check, first))
    elif check[0] > first[0]:
        failed.append("toPanel first did not wait: first at %d, a 50 ms command at %d" % (first[0], check[0]))
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "bar hooks and rules: done, toPanel, Escape, /, toPictures, marks and sorting, "
                      "option-list Photos, locked window, Safe mark"))
