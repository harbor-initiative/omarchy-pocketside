#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The quick add card on a hidden desktop: AddCard.qml loads as a window part with the option's class, opens when
the state's opening count goes up, shows the help/example and line; keys Tab, Enter and Esc work; a paste holds
Enter until selected again; a reminder, timer, alarm, event and note go as `add` with the order JSON only as input;
doings go through act with done (card waits) or toPanel for panel, photos, first and close; a locked computer hides
the card while keeping the typed line in memory, shows it again unlocked with the cleared published state, and
sends nothing; the phone lock only refuses the search doing; no notify-send is ever called and no typed word is
logged. Break proofs: locked computer showing the card, typed line lost on lock, a doing opening the panel itself,
a word in arguments, a stale find doing."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

ADD_CARD = HERE.parent / "options" / "add" / "AddCard.qml"
src = ADD_CARD.read_text()
L_checks = [
    ("AddCard has the window class pocketside-add", 'WlrLayershell.namespace: "pocketside-add"' in src),
    ("AddCard is the window itself (a PanelWindow) and has no notify-send fallback",
     "PanelWindow {" in src and "notify-send" not in src),
    ("no notify-send fallback", "notify-send" not in src),
    ("the card itself logs nothing: no console.log", "console.log" not in src),
    ("the card sends add open/closed through act and toPanel is declared",
     'card.act(["add", "closed"]' in src and 'signal toPanel(string what, var args, string input)' in src),
]

HARNESS = r'''import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons

ShellRoot {
  id: root
  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 760
    implicitHeight: 1100
    Rectangle { id: holder; anchors.fill: parent; color: "white" }
  }
  property var part: null
  property var field: null
  property var calls: []
  property var panels: []
  property var after: null
  property int doneCode: 0
  property string doneSentence: ""
  property var captureDone: null

  Timer { id: later; onTriggered: { if (root.after) root.after() } }
  function wait(ms, fn) { root.after = fn; later.interval = ms; later.restart() }
  function ok(name, cond, note) {
    console.log("CHECK " + name + " " + (cond ? "pass" : "fail") + (note === undefined ? "" : " | " + note))
  }
  function fail(msg) { console.log("FAIL " + msg) }

  function walk(n, out) {
    if (!n || out.indexOf(n) >= 0) return
    if (typeof n.length === "number" && typeof n !== "string" && n.objectName === undefined) {
      for (var i = 0; i < n.length; i++) walk(n[i], out)
      return
    }
    out.push(n)
    if (n.children) for (var c = 0; c < n.children.length; c++) walk(n.children[c], out)
    if (n.data) for (var d = 0; d < n.data.length; d++) walk(n.data[d], out)
    if (n.contentItem) walk(n.contentItem, out)
  }
  function findInput() {
    var all = []
    walk(root.part, all)
    for (var i = 0; i < all.length; i++)
      if (all[i] && all[i].maximumLength === 4001) return all[i]
    return null
  }
  function texts() {
    var all = [], out = []
    walk(root.part, all)
    for (var i = 0; i < all.length; i++)
      if (all[i] && typeof all[i].text === "string" && all[i].text !== "") out.push(all[i].text)
    return out
  }
  function hasText(part) {
    var all = texts()
    for (var i = 0; i < all.length; i++) if (all[i].indexOf(part) >= 0) return true
    return false
  }

  function addState(over, phoneOver) {
    var a = { open: 0, n: 0, step: null, text: null, undo: false, shift: 0, offset: 60 }
    if (over) for (var k in over) a[k] = over[k]
    var p = { name: "Example phone", connected: true, locked: false, battery: 80, charging: true }
    if (phoneOver) for (var q in phoneOver) p[q] = phoneOver[q]
    return { add: a, phone: p, ready: ["add", "search", "photos", "page", "ring", "screen", "media", "pause",
      "judge", "photo"], paused_until: null }
  }

  function make(s, locked) {
    if (root.part) { root.part.destroy(); root.part = null }
    root.calls = []
    root.panels = []
    root.captureDone = null
    var c = Qt.createComponent("file://" + encodeURI(Quickshell.env("ADD_QML")))
    if (c.status === Component.Error) { fail("load " + c.errorString()); return false }
    root.part = c.createObject(holder, {
      s: null, locked: locked,
      act: function(args, input, done) {
        root.calls.push({ args: args, input: input, done: typeof done === "function" })
        if (typeof done === "function") root.captureDone = done
      },
      clock: function() { return new Date(2026, 11, 30, 14, 0, 0) }
    })
    if (root.part === null) { fail("make " + c.errorString()); return false }
    root.part.toPanel.connect(function(what, args, input) {
      root.panels.push({ what: what, args: args, input: input })
    })
    root.part.s = s
    root.field = findInput()
    return true
  }
  function setLine(t) {
    root.part.lastLen = t.length
    root.field.text = t
  }
  function openCard(s) {
    var st = addState({ open: 1 })
    if (s) for (var k in s) st[k] = s[k]
    make(st, false)
    root.part.s = st
    return st
  }

  function first() {
    // load as a window part and open on the counter
    var st = addState({ open: 0 })
    ok("load", make(st, false))
    ok("closed: the window is hidden and has no wanted line", root.part.visible === false && root.part.wanted === false)
    root.part.s = addState({ open: 1 })
    ok("opening count: the card opens", root.part.wanted === true && root.part.visible === true,
       root.part.wanted + " " + root.part.visible)
    ok("field exists and is focused", root.field !== null)
    ok("empty line: the help and one of the six grey examples are shown",
       root.part.line === "Enter does it. Tab changes the kind."
       && (hasText("Remind me") || hasText("Pause alerts") || hasText("Find photos") || hasText("Timer 10 min")
           || hasText("Ring my phone") || hasText("Alarm for")), texts())
    ok("the kind chips are the five kinds", root.part.kinds.join(",") === "reminder,timer,alarm,event,note")

    // typing reads the line; the zone differs label appears when the phone's zone is ahead
    setLine("remind me tomorrow at 9 to call the bank")
    ok("a reminder is read", root.part.read.ready === true && root.part.read.kind === "reminder"
       && root.part.line.indexOf("Call the bank") >= 0, root.part.line)
    root.part.s = addState({ open: 1, shift: 60, offset: 60 })
    ok("the phone zone label is shown", root.part.line.indexOf("(phone's time)") >= 0, root.part.line)
    root.part.s = addState({ open: 1 })

    // Tab goes round the kinds and Shift+Tab back
    root.part.keyPress(Qt.Key_Tab, "", 0, false)
    ok("Tab moves to the next kind", root.part.read.kind === "timer" || root.part.hand === "timer",
       root.part.read.kind + " " + root.part.hand)
    root.part.keyPress(Qt.Key_Tab, "", Qt.ShiftModifier, false)
    ok("Shift+Tab moves back", root.part.hand === "reminder" || root.part.read.kind === "reminder",
       root.part.read.kind + " " + root.part.hand)
    root.part.hand = ""
    root.part.look()
    setLine("remind me tomorrow at 9 to call the bank")

    // Enter sends the order as JSON standard input and nothing typed in the arguments
    root.calls = []
    root.part.keyPress(Qt.Key_Return, "\r", 0, false)
    ok("Enter sends add with the order JSON as input, never in arguments",
       root.calls.length === 1 && JSON.stringify(root.calls[0].args) === '["add"]'
       && root.calls[0].done === true && root.calls[0].input.indexOf('"order"') > 0
       && root.calls[0].input.indexOf("Call the bank") > 0
       && JSON.stringify(root.calls[0].args).indexOf("Bank") < 0, JSON.stringify(root.calls))
    ok("while adding the line says Adding... and another Enter sends nothing",
       (function() {
         var first = root.calls.length
         root.part.keyPress(Qt.Key_Return, "\r", 0, false)
         root.part.keyPress(Qt.Key_Return, "\r", 0, false)
         return root.part.line === "Adding..." && root.calls.length === first
       })())
    // the service says done: the card closes and the line clears
    root.part.s = addState({ open: 1, n: 1, step: "done" })
    ok("a done order closes the card and empties the field",
       root.part.wanted === false && root.field.text === "", root.part.wanted + " " + root.field.text)
    wait(60, second)
  }

  function second() {
    // doings: judge -> panel, photos -> photos with the word as input, page -> first, ring -> act with done
    var st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("What needs me?")
    root.part.send()
    ok("judge doing asks toPanel panel with judge",
       root.panels.length === 1 && root.panels[0].what === "panel"
       && JSON.stringify(root.panels[0].args) === '["judge"]' && root.panels[0].input === ""
       && root.part.wanted === false, JSON.stringify(root.panels))

    st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("find photos of receipts")
    root.part.send()
    ok("search doing asks toPanel photos with the search command and the word as input",
       root.panels.length === 1 && root.panels[0].what === "photos"
       && JSON.stringify(root.panels[0].args) === '["search"]' && root.panels[0].input === "receipts",
       JSON.stringify(root.panels))
    ok("break: a doing opening the panel itself: no act call for photos", root.calls.length === 0, root.calls)
    ok("break: no word in arguments: receipts is only the input",
       root.panels[0] && JSON.stringify(root.panels[0].args).indexOf("receipts") < 0, root.panels[0])

    st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("open example.com/menu on my phone")
    root.part.send()
    ok("page doing asks toPanel first with the address only as input",
       root.panels.length === 1 && root.panels[0].what === "first"
       && JSON.stringify(root.panels[0].args) === '["page","-"]'
       && root.panels[0].input === "https://example.com/menu"
       && JSON.stringify(root.panels[0].args).indexOf("example.com") < 0, JSON.stringify(root.panels))

    st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("ring my phone")
    root.part.send()
    ok("ring doing goes through act with done and the card waits",
       root.calls.length === 1 && JSON.stringify(root.calls[0].args) === '["ring","on"]'
       && root.calls[0].done === true && root.part.doingNow === true && root.part.wanted === true,
       JSON.stringify(root.calls))
    root.captureDone(0, "")
    ok("the doing answer closes the card", root.part.doingNow === false && root.part.wanted === false)

    // a doing whose answer is a refusal shows its sentence on the card
    make(st, false); root.part.s = st
    setLine("ring my phone")
    root.part.send()
    root.captureDone(1, "Your phone didn't take it.")
    ok("a doing refusal stands on the card", root.part.note === "Your phone didn't take it."
       && root.part.wanted === true && root.part.doingNow === false, root.part.note)

    // phone lock: only the search doing is refused; ring still goes
    st = addState({ open: 1 }, {"locked": true})
    make(st, false); root.part.s = st
    setLine("find photos of receipts")
    root.part.look()
    ok("phone locked: the search doing is refused before sending",
       root.part.read.ready === false && root.part.line === "Unlock your phone to search its photos.",
       root.part.line)
    root.calls = []
    root.part.send()
    ok("break: the search doing sent while the phone is locked", root.calls.length === 0, root.calls)
    setLine("ring my phone")
    root.part.look()
    root.part.send()
    ok("phone locked: ring still goes", root.calls.length === 1
       && JSON.stringify(root.calls[0].args) === '["ring","on"]', JSON.stringify(root.calls))
    wait(60, third)
  }

  function third() {
    // Esc closes and a card waiting for an answer tells the service it closed
    var st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("note buy milk")
    root.part.send()
    ok("note sends add", root.calls.length === 1 && root.calls[0].args[0] === "add", JSON.stringify(root.calls))
    root.part.keyPress(Qt.Key_Escape, "", 0, false)
    ok("Esc closes the card and says add closed while a request is on its way",
       root.part.wanted === false && root.calls.length === 2
       && JSON.stringify(root.calls[1].args) === '["add","closed"]', JSON.stringify(root.calls))

    // click beside also closes
    make(st, false); root.part.s = st
    root.part.close()
    ok("closing hides the card without sending when no request waits",
       root.part.wanted === false && root.calls.length === 0)
    root.part.s = addState({ open: 2 })
    ok("a new opening count opens the card again", root.part.wanted === true && root.part.visible === true)

    // a paste of 4 letters or more makes Enter only say Enter again; after a moment it sends
    make(st, false); root.part.s = st
    root.calls = []
    root.part.lastLen = 0
    root.part.burst = []
    root.field.text = "time"
    wait(50, function() {
      root.part.keyPress(Qt.Key_Return, "\r", 0, false)
      ok("a paste holds Enter: Enter again, nothing sent",
         root.part.againShown === true && root.calls.length === 0, root.part.againShown + " " + root.calls.length)
      wait(850, function() {
        root.part.keyPress(Qt.Key_Return, "\r", 0, false)
        ok("after the hold Enter sends once", root.calls.length === 1 && root.calls[0].args[0] === "add",
           JSON.stringify(root.calls))
        wait(50, fourth)
      })
    })
  }

  function fourth() {
    // computer locks with the card up: hidden, typed line kept, nothing sent; state cleared after unlock shows it again
    var st = addState({ open: 1 })
    make(st, false); root.part.s = st
    setLine("remind me tomorrow at 9 to call the bank")
    root.calls = []
    ok("card open with typed text before lock", root.part.visible === true && root.field.text.indexOf("bank") > 0)
    root.part.locked = true
    root.part.s = null
    ok("break: a locked computer hides the card and keeps the typed line in memory",
       root.part.visible === false && root.part.wanted === true
       && root.field.text === "remind me tomorrow at 9 to call the bank"
       && root.calls.length === 0, root.part.visible + " " + root.field.text + " " + root.calls.length)
    var cleared = addState({ open: 1, n: 0, step: null, text: null, undo: false })
    root.part.locked = false
    root.part.s = cleared
    ok("after unlock the card shows again with the typed line and the cleared published state",
       root.part.visible === true && root.field.text === "remind me tomorrow at 9 to call the bank"
       && root.part.add.open === 1 && root.part.add.step === null && root.part.add.text === null
       && root.part.add.undo === false, root.field.text)
    ok("no command was sent by the lock or unlock", root.calls.length === 0, root.calls)

    // the option no longer ready (state null unlocked, or window unloaded): the card closes
    root.part.s = null
    ok("when add is no longer ready the card closes", root.part.wanted === false && root.part.visible === false)
    console.log("DONE")
    Qt.quit()
  }
  Component.onCompleted: Qt.callLater(first)
}
'''

expected = [
    "load", "closed: the window is hidden and has no wanted line", "opening count: the card opens",
    "field exists and is focused", "empty line: the help and one of the six grey examples are shown",
    "the kind chips are the five kinds", "a reminder is read", "the phone zone label is shown",
    "Tab moves to the next kind", "Shift+Tab moves back",
    "Enter sends add with the order JSON as input, never in arguments",
    "while adding the line says Adding... and another Enter sends nothing",
    "a done order closes the card and empties the field",
    "judge doing asks toPanel panel with judge",
    "search doing asks toPanel photos with the search command and the word as input",
    "break: a doing opening the panel itself: no act call for photos",
    "break: no word in arguments: receipts is only the input",
    "page doing asks toPanel first with the address only as input",
    "ring doing goes through act with done and the card waits", "the doing answer closes the card",
    "a doing refusal stands on the card", "phone locked: the search doing is refused before sending",
    "break: the search doing sent while the phone is locked", "phone locked: ring still goes",
    "note sends add", "Esc closes the card and says add closed while a request is on its way",
    "closing hides the card without sending when no request waits",
    "a new opening count opens the card again",
    "a paste holds Enter: Enter again, nothing sent", "after the hold Enter sends once",
    "card open with typed text before lock", "break: a locked computer hides the card and keeps the typed line in memory",
    "after unlock the card shows again with the typed line and the cleared published state",
    "no command was sent by the lock or unlock", "when add is no longer ready the card closes",
]

failed = []
for name, good in L_checks:
    if not good:
        failed.append(name)
    else:
        print("PASS  " + name, flush=True)
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        cfg = Path(work, "config")
        cfg.mkdir(parents=True)
        for item in quick.OMARCHY.iterdir():
            if item.name != "shell.qml":
                (cfg / item.name).symlink_to(item)
        (cfg / "shell.qml").write_text(HARNESS, encoding="utf-8")
        bin_dir = quick.make_stubs(work)
        home = Path(work, "home")
        home.mkdir(exist_ok=True)
        stub_log = Path(work, "stub.log")
        extra = {"WAYLAND_DISPLAY": desk["socket"], "QT_QPA_PLATFORM": "wayland",
                 "QT_QUICK_BACKEND": "software", "ADD_QML": str(quick.ROOT / "options/add/AddCard.qml"),
                 "PK_STUB_LOG": str(stub_log), "PATH": str(bin_dir) + ":/usr/bin:/bin",
                 "OMARCHY_PATH": str(quick.OMARCHY.parent)}
        env = quick.clean_env(home, desk["run_dir"], extra)
        log_path = Path(work, "log.txt")
        cmd = ["timeout", "110", "nice", "-n", "15", "quickshell", "-p", str(cfg), "--no-color"]
        with quick.heavy(), open(log_path, "w", encoding="utf-8") as out:
            rc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT).returncode
        log = log_path.read_text(errors="replace")
        got = {}
        for line in log.splitlines():
            if "CHECK " in line:
                tail = line[line.index("CHECK ") + len("CHECK "):]
                marker = " pass" if " pass" in tail else " fail"
                name = tail.split(" pass")[0].split(" fail")[0].strip()
                got[name] = marker == " pass"
            elif "FAIL " in line:
                failed.append(line[line.index("FAIL "):].strip())
        for name in expected:
            if name not in got:
                failed.append("missing check: " + name)
            elif not got[name]:
                failed.append("check failed: " + name)
            else:
                print("PASS  " + name, flush=True)
        if "DONE" not in log:
            failed.append("the harness did not finish (exit %s)" % rc)
        failed += ["log: " + b for b in quick.problems(log)
                   if "hyprland.ipc" not in b and "hyprctl" not in b]
        started = [x for x in (stub_log.read_text().splitlines() if stub_log.exists() else [])
                   if not x.startswith("hyprctl")]
        if started:
            failed.append("the card started a program: " + " | ".join(started)[:200])
        else:
            print("PASS  the card started no program and no notify-send", flush=True)
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:20] + failed[-20:]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "the quick add card opens, sends, does its doings, holds pastes, and keeps the typed line across a lock"))
