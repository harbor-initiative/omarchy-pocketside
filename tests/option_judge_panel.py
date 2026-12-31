#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The judge parts in the bar on a hidden desktop: the AlertsHead button appears only while ready, unlocked, at
least three alerts can be asked and no look is running; the Line shows looking/done/none/failed and sends Stop or
clear; marked rows stand first with the real AlertItem mark and word, an unmarked row adds no word or width, and a
reply open or a locked computer keeps the order or shows nothing. A direct QML run checks AlertItem's always-present
mark Component and its zero size when unmarked, and the Line's plain text and no timer."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

CORE = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]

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

HARNESS = r'''import QtQuick
import QtQuick.Controls
import Quickshell
import qs.Commons

ShellRoot {
  id: root
  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 640
    implicitHeight: 800
    Rectangle { id: holder; anchors.fill: parent; color: "white" }
  }
  property string dir: Quickshell.env("JUDGE_DIR")
  property var calls: []
  function act(args, input) { calls.push({ args: args, input: input || "" }) }
  function ok(name, cond) { console.log("CHECK " + name + " " + (cond ? "pass" : "fail")) }
  function find(n, test) {
    if (!n) return null
    if (test(n)) return n
    var kids = n.children || []
    for (var i = 0; i < kids.length; i++) {
      var r = find(kids[i], test)
      if (r) return r
    }
    if (n.contentItem) return find(n.contentItem, test)
    return null
  }
  function alertItem(item) {
    var c = Qt.createComponent("file://" + dir + "/AlertItem.qml")
    if (c.status === Component.Error) { console.log("FAIL load " + c.errorString()); return null }
    return c.createObject(holder, { item: item, act: act })
  }
  function first() {
    var o = alertItem({ id: "a1", mark: true })
    ok("AlertItem.qml loads", o !== null)
    if (o) {
      ok("AlertItem root is not shown as a button", o.shown === false && o.visible === false)
      ok("AlertItem always has a mark Component", o.mark !== null && o.mark !== undefined)
      var dot = o.mark ? o.mark.createObject(holder) : null
      ok("AlertItem marks with a dot of 8 and says May need you",
         dot !== null && dot.visible === true && dot.implicitWidth > 0 && dot.implicitWidth <= Style.space(16)
         && dot.implicitHeight > 0 && dot.implicitHeight <= Style.space(16)
         && o.markWord === "May need you",
         (dot && dot.implicitWidth, o.markWord))
      calls = []
      if (o.clicked) o.clicked()
      ok("AlertItem sends no command when clicked", calls.length === 0, JSON.stringify(calls))
      o.item = { id: "a2", mark: false }
      ok("an unmarked alert has no mark word and a zero-size invisible dot",
         o.markWord === "" && dot.implicitWidth === 0 && dot.implicitHeight === 0 && dot.visible === false,
         (o.markWord, dot && dot.implicitWidth, dot && dot.visible))
      o.item = { id: "a3", mark: true }
      ok("a mark coming back gives the dot its size and word again",
         o.markWord === "May need you" && dot.implicitWidth > 0 && dot.visible === true,
         (o.markWord, dot && dot.implicitWidth))
      o.item = null
      ok("no alert: no word and no size", o.markWord === "" && dot.implicitWidth === 0 && dot.visible === false)
      o.destroy()
    }
    var lc = Qt.createComponent("file://" + dir + "/Line.qml")
    ok("Line.qml loads", lc.status === Component.Ready)
    if (lc.status === Component.Ready) {
      var line = lc.createObject(holder, {
        s: { judge: { state: "failed", text: "<b>x</b>", can: 3, n: 0, marked: 0, more: false, at: 0 } },
        act: act
      })
      ok("Line loads as an Item for the Line place", line !== null)
      if (line) {
        var words = find(line, function(n) { return n.objectName === "judgeWords" })
        ok("Line shows the failure text as plain text",
           words !== null && words.text === "<b>x</b>" && words.textFormat === Text.PlainText,
           words && (words.text, words.textFormat))
        ok("Line has no timer", find(line, function(n) { return typeof n.interval === "number" && typeof n.restart === "function" }) === null)
        line.s = { judge: { state: "looking", n: 3, at: 1, can: 3, marked: 0, more: false, text: null } }
        ok("Line shows Stop while looking", find(line, function(n) { return n.text === "Stop" && n.visible === true }) !== null)
        line.destroy()
      }
    }
    console.log("DONE")
    Qt.quit()
  }
  Component.onCompleted: Qt.callLater(first)
}
'''


def alert(id, title, mark=None, reply=False):
    a = {"id": id, "pkg": "example.mail", "app": "Mail", "title": title, "text": "Body", "when": 1799999940,
         "seen": "s1", "code": False, "reply": reply, "clear": True, "open": True, "status": None, "sent": 0,
         "tried": 0, "refused": None, "icon": ""}
    if mark is not None:
        a["mark"] = mark
    return a


def idle(can=3, state=None, **judge):
    j = {"state": state, "can": can, "n": 0, "marked": 0, "more": False, "at": 0, "text": None}
    j.update(judge)
    return j


def state_for(ready, alerts=None, judge=None, locked=False):
    s = json.loads(json.dumps(quick.load_state("many-alerts")["state"]))
    s["ready"] = CORE + list(ready)
    s["locked"] = locked
    if alerts is not None:
        s["alerts"] = alerts
        s["unread"] = len(alerts)
    if judge is not None:
        s["judge"] = judge
    return s


def run_custom(work, desk, harness, env_extra):
    cfg = Path(work) / "custom-config"
    cfg.mkdir(parents=True, exist_ok=True)
    for item in quick.OMARCHY.iterdir():
        if item.name != "shell.qml":
            (cfg / item.name).symlink_to(item)
    (cfg / "shell.qml").write_text(harness, encoding="utf-8")
    home = Path(work, "custom-home")
    home.mkdir(exist_ok=True)
    extra = {"WAYLAND_DISPLAY": desk["socket"], "QT_QPA_PLATFORM": "wayland", "QT_QUICK_BACKEND": "software"}
    extra.update(env_extra)
    env = quick.clean_env(home, desk["run_dir"], extra)
    log = Path(work, "custom-log.txt")
    cmd = ["timeout", "60", "nice", "-n", "15", "quickshell", "-p", str(cfg), "--no-color"]
    with quick.heavy(), open(log, "w", encoding="utf-8") as out:
        rc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                            stderr=subprocess.STDOUT).returncode
    return rc, log.read_text(errors="replace")


failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        top = quick.plugin(work)
        shutil.copytree(HERE.parent / "options" / "judge", top / "options" / "judge")
        quick.option(top, "probe", {"Line.qml": PROBE}, ["Line"])

        def case(name, state, steps, knobs=None, states=None):
            fx = {"knobs": dict({"part": "panel"}, **(knobs or {})), "placed": {"v": 1, "done": True},
                  "state": state}
            c = quick.prepare(work, desk, top, name, fx, steps=steps)
            if states:
                c["states"] = {k: json.dumps(quick.moved_to_now(v)).replace("@RUN@", str(desk["run_dir"]))
                               .replace("@WORK@", str(work)) for k, v in states.items()}
            return c

        marked = [alert("a1", "Alpha"), alert("a2", "Beta", mark=True)]
        cleared = [alert("a1", "Alpha"), alert("a2", "Beta")]
        reply_open = [alert("a1", "Alpha", reply=True), alert("a2", "Beta", mark=True, reply=True)]
        cases = [
            case("head-shown", state_for(["judge"], judge=idle(can=3)),
                 [("see", "What needs me?"), ("part", "judge/AlertsHead", "shown", "true"),
                  ("press", "What needs me?")]),
            case("head-can2", state_for(["judge"], judge=idle(can=2)),
                 [("gone", "What needs me?"), ("part", "judge/AlertsHead", "shown", "false")]),
            case("head-looking", state_for(["judge"], judge=idle(can=3, state="looking", n=3, at=1)),
                 [("gone", "What needs me?"), ("part", "judge/AlertsHead", "shown", "false"),
                  ("see", "Reading 3 alerts. About half a minute."), ("press", "Stop")]),
            case("line-looking-long", state_for(["judge"], judge=idle(can=20, state="looking", n=20, at=1)),
                 [("see", "Reading 20 alerts. About a minute."), ("press", "Stop")]),
            case("line-done", state_for(["judge"], judge=idle(can=14, state="done", n=14, marked=3, more=False, at=5)),
                 [("see", "3 of 14 may need you. It can miss one."), ("press", "Take the marks away")]),
            case("line-done-newest", state_for(["judge"], judge=idle(can=25, state="done", n=25, marked=3, more=True, at=5)),
                 [("see", "3 of the newest 25 may need you. It can miss one.")]),
            case("line-done-none", state_for(["judge"], judge=idle(can=14, state="done", n=14, marked=0, more=False, at=5)),
                 [("see", "None of the 14 looks like it needs you. It can miss one.")]),
            case("line-failed", state_for(["judge"], judge=idle(can=4, state="failed", text="That didn't work. Try again.")),
                 [("see", "That didn't work. Try again."), ("gone", "Stop"), ("none", "Take the marks away"),
                  ("part", "judge/Line", "shown", "true")]),
            case("line-gone", state_for(["judge"], judge=idle(can=4, state="done", n=4, marked=1, at=5)),
                 [("see", "1 of 4 may need you. It can miss one."), ("state", "idle"),
                  ("gone", "1 of 4 may need you. It can miss one."),
                  ("part", "judge/Line", "shown", "false"), ("keysin", "")],
                 states={"idle": state_for(["judge"], judge=idle(can=4))}),
            case("sort-marked", state_for(["judge", "probe"], alerts=marked,
                                          judge=idle(can=2, state="done", n=2, marked=1, at=5)),
                 [("part", "probe/Line", "summary", "a2:W:May need you, Beta | a1:0:Alpha"),
                  ("part", "judge/AlertItem", "shown", "false"),
                  ("state", "clear"),
                  ("part", "probe/Line", "summary", "a1:0:Alpha | a2:0:Beta"),
                  ("nowhere", "May need you")],
                 states={"clear": state_for(["judge", "probe"], alerts=cleared,
                                            judge=idle(can=2, state="done", n=2, marked=0, at=5))}),
            case("sort-reply-open", state_for(["judge", "probe"], alerts=reply_open,
                                              judge=idle(can=2, state="done", n=2, marked=1, at=5)),
                 [("part", "probe/Line", "summary", "a1:0:Alpha | a2:W:May need you, Beta")],
                 knobs={"openId": "a1", "replyId": "a1"}),
            case("locked", state_for(["judge", "probe"], alerts=[alert("a2", "Beta", mark=True)],
                                     judge=idle(can=0), locked=True),
                 [("see", "Locked. Alerts are hidden."), ("gone", "What needs me?"), ("gone", "May need you"),
                  ("loaded", "")],
                 knobs={"locked": True}),
            case("not-ready", state_for(["probe"], alerts=marked),
                 [("loaded", "probe/Line"), ("gone", "What needs me?"), ("gone", "May need you")]),
        ]
        rc, log, got = quick.run_cases(work, desk, cases)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))

        check("head: pressing What needs me? sends judge",
              "pocketside [judge]" in lines("head-shown", 2), lines("head-shown", 2))
        check("looking: Stop sends judge stop",
              "pocketside [judge] [stop]" in lines("head-looking", 3), lines("head-looking", 3))
        check("looking long: Stop sends judge stop",
              "pocketside [judge] [stop]" in lines("line-looking-long", 1), lines("line-looking-long", 1))
        check("done: the x sends judge clear",
              "pocketside [judge] [clear]" in lines("line-done", 1), lines("line-done", 1))

        rc2, log2 = run_custom(work, desk, HARNESS,
                              {"JUDGE_DIR": str(HERE.parent / "options" / "judge")})
        got_checks = []
        for line in log2.splitlines():
            if "CHECK " in line:
                tail = line[line.index("CHECK ") + 6:]
                marker = " pass" if tail.endswith(" pass") else " fail"
                name = tail[:-len(marker)].strip()
                got_checks.append((name, marker == " pass"))
            elif "FAIL " in line:
                failed.append(line[line.index("FAIL "):].strip())
        for name, ok in got_checks:
            if not ok:
                failed.append("check failed: " + name)
        if "DONE" not in log2:
            failed.append("the AlertItem/Line harness did not finish (exit %s)" % rc2)
        failed += ["log: " + b for b in quick.problems(log2)]
        wanted = ["AlertItem.qml loads", "AlertItem root is not shown as a button",
                  "AlertItem always has a mark Component", "AlertItem marks with a dot of 8 and says May need you",
                  "AlertItem sends no command when clicked",
                  "an unmarked alert has no mark word and a zero-size invisible dot",
                  "a mark coming back gives the dot its size and word again",
                  "no alert: no word and no size", "Line.qml loads",
                  "Line loads as an Item for the Line place",
                  "Line shows the failure text as plain text", "Line has no timer",
                  "Line shows Stop while looking"]
        seen = {n for n, _ in got_checks}
        for w in wanted:
            if w not in seen:
                failed.append("missing check: " + w)
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "judge's head, line and alert mark work in the bar and show nothing private"))
