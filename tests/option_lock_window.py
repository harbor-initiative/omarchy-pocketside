#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option's QML window on a hidden desktop: it loads, shows only while the state has a card and this computer
is not locked, takes digits and Backspace and Return through keys and drawn keys, sends the PIN only as input, shows
the refused sentence from s.lock.said, the titles and texts, and empties the field on lock, on Enter, on a wrong try
and after 60 s (a shortened wait here)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

HARNESS = r'''import QtQuick
import Quickshell

ShellRoot {
  id: root
  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 520
    implicitHeight: 1000
    Rectangle { id: holder; anchors.fill: parent; color: "white" }
  }
  property var part: null
  property var calls: []
  property var after: null
  property string phase: "first"

  Timer { id: later; onTriggered: { if (root.after) root.after() } }
  function wait(ms, fn) { root.after = fn; later.interval = ms; later.restart() }
  function ok(name, cond) { console.log("CHECK " + name + " " + (cond ? "pass" : "fail")) }

  function st(card, over) {
    var lock = { card: card, kind: "pin", why: null, until: null, left: 4, "for": null, n: 0, failed: false,
                 step: 1, alone: false, said: null }
    if (over) for (var k in over) lock[k] = over[k]
    return { phone: { name: "Example phone" }, lock: lock }
  }

  function make(s, locked) {
    if (part) { part.destroy(); part = null }
    calls = []
    var c = Qt.createComponent("file://" + encodeURI(Quickshell.env("LOCK_QML")))
    if (c.status === Component.Error) { console.log("FAIL load " + c.errorString()); return false }
    part = c.createObject(holder, { s: s, locked: locked,
      act: function(args, input) { calls.push({ args: args, input: input }) } })
    if (part === null) { console.log("FAIL make " + c.errorString()); return false }
    return true
  }
  function sent(args, input) {
    return calls.filter(function(c) {
      return JSON.stringify(c.args) === JSON.stringify(args) && c.input === input
    }).length
  }
  function anyArg(word) {
    return calls.filter(function(c) { return c.args.indexOf(word) >= 0 }).length
  }

  function first() {
    var s, p3
    // load and texts
    s = st("ask")
    ok("load", make(s, false))
    ok("visible ask", part.visible === true)
    ok("title asked", part.title === "Pocketside lock")
    ok("title heading", part.askText === "Type your PIN")
    ok("help", part.help === "or unlock it on the phone")
    ok("phone heading in i18n text", part.phoneName === "Example phone")
    s = st("ask", { alone: true })
    make(s, false)
    ok("title alone", part.title === "Pocketside lock is back")
    s = st("ask", { why: "restart" })
    make(s, false); ok("why restart help", part.help === "The phone restarted, so it asks for your PIN.")
    s = st("ask", { why: "days" })
    make(s, false); ok("why days help", part.help === "The phone asks for your PIN every three days.")
    s = st("ask", { "for": "alert" })
    make(s, false); ok("alert help", part.help === "Unlock to open this message")
    s = st("ask", { kind: "password" })
    make(s, false); ok("password text", part.askText === "Type your password" && part.textField === true)
    s = st("ask", { kind: "pattern" })
    make(s, false); ok("pattern goes to phone", part.shown === "phone_only" && part.askText === "Unlock it on the phone")
    s = st("ask", { failed: true })
    make(s, false); ok("failed text", part.askText === "That didn't work. Try again.")
    s = st("wrong", { left: 3, n: 1 })
    make(s, false); ok("wrong text", part.askText === "That PIN is not right")
    s = st("wait", { until: Date.now() / 1000 + 60 })
    make(s, false); ok("wait text needs a moment", part.askText === "Too many tries")
    s = st("phone_only")
    make(s, false); ok("phone only text", part.askText === "Unlock it on the phone")
    s = st("asleep")
    make(s, false); ok("asleep text", part.askText === "The phone went to sleep. Click to go on.")

    // hidden while this computer is locked; card null hides too
    s = st("ask")
    make(s, true)
    ok("locked computer hides the window", part.visible === false)
    make(s, false)
    ok("unlocked card shows the window", part.visible === true)
    make(st(null), false)
    ok("no card hides the window", part.visible === false)

    // keys: digits, dots, backspace, Return sends the PIN as input only
    s = st("ask")
    make(s, false)
    var keyColor = part.keyOneColor
    part.keyPress(Qt.Key_4, "4")
    part.keyPress(Qt.Key_2, "2")
    part.keyPress(Qt.Key_8, "8")
    part.keyPress(Qt.Key_9, "9")
    ok("keyboard digits build the secret", part.secret === "4289")
    ok("keyboard does not light a drawn key", part.keyOneColor === keyColor)
    part.keyPress(Qt.Key_Backspace, "")
    ok("backspace takes one off", part.secret === "428")
    part.keyPress(Qt.Key_9, "9")
    part.keyPress(Qt.Key_Return, "\r")
    ok("Return sends the PIN as input, not in arguments",
        sent(["unlock"], "4289") === 1 && anyArg("4289") === 0, JSON.stringify(calls))
    ok("Return empties the secret and waits", part.secret === "" && part.sent === true)
    ok("another Return while Opening sends nothing", (function() {
      part.keyPress(Qt.Key_Return, "\r"); return sent(["unlock"], "4289") === 1 })())

    // an invalid short PIN still goes, for the service to refuse through said
    make(st("ask"), false)
    part.keyPress(Qt.Key_1, "1")
    part.keyPress(Qt.Key_Return, "\r")
    ok("a short PIN goes to the service", sent(["unlock"], "1") === 1, JSON.stringify(calls))

    // drawn keys: go and back
    make(st("ask"), false)
    part.press("7"); part.press("7"); part.press("back"); part.press("1"); part.press("2"); part.press("3")
    ok("drawn keys build and delete", part.secret === "7123")
    part.press("go")
    ok("drawn go sends the PIN", sent(["unlock"], "7123") === 1, JSON.stringify(calls))
    ok("over 32 characters are not taken", (function() {
      make(st("ask"), false)
      for (var i = 0; i < 40; i++) part.add("1")
      return part.secret.length === 32
    })())

    // a refused sentence comes from the state
    make(st("ask", { said: null }), false)
    part.s = st("ask", { said: { n: 1, text: "That isn't a PIN." } })
    ok("said shows on the card", part.note === "That isn't a PIN.", part.note)
    part.s = st("ask", { said: { n: 2, text: "That didn't work. Try again." } })
    ok("a new said shows again", part.note === "That didn't work. Try again.", part.note)

    // lock empties the field at once
    make(st("ask"), false)
    part.keyPress(Qt.Key_1, "1"); part.keyPress(Qt.Key_2, "2")
    part.locked = true
    ok("locking empties the field and hides the window", part.secret === "" && part.visible === false)

    // Esc asks to close and hides; asleep and phone_only wake on Return and Space
    make(st("ask"), false)
    part.keyPress(Qt.Key_Escape, "")
    ok("Esc asks for screen close and hides", sent(["screen", "close"], "") === 1 && part.visible === false,
        JSON.stringify(calls))
    make(st("asleep"), false)
    part.keyPress(Qt.Key_Return, "\r")
    ok("Return on asleep wakes", sent(["unlock", "wake"], "") === 1, JSON.stringify(calls))
    make(st("phone_only"), false)
    part.keyPress(Qt.Key_Space, " ")
    ok("Space on phone_only wakes", sent(["unlock", "wake"], "") === 1, JSON.stringify(calls))

    // 60 s without a key empties the field (shortened)
    make(st("ask"), false)
    part.forgetMs = 150
    part.keyPress(Qt.Key_5, "5")
    var had = part.secret
    wait(350, function() {
      ok("a quiet field empties after the timer", had === "5" && part.secret === "")
      // a card that came by itself takes keyboard keys only after a pause
      make(st("ask", { alone: true }), false)
      part.keyPress(Qt.Key_6, "6")
      ok("typing before the pause is swallowed with its sentence",
          part.secret === "" && part.note === "Pause a moment, then type your PIN", part.note)
      wait(1200, function() {
        ok("after the pause the keyboard counts", part.settled === true)
        part.keyPress(Qt.Key_6, "6")
        ok("the key after the pause is taken", part.secret === "6", part.secret)
        part.press("4")
        ok("a drawn key counts at once", part.secret === "64", part.secret)
        console.log("DONE")
        Qt.quit()
      })
    })
  }

  Component.onCompleted: Qt.callLater(first)
}
'''

expected = [
    "load", "visible ask", "title asked", "title heading", "help", "phone heading in i18n text", "title alone",
    "why restart help", "why days help", "alert help", "password text", "pattern goes to phone", "failed text",
    "wrong text", "wait text needs a moment", "phone only text", "asleep text", "locked computer hides the window",
    "unlocked card shows the window", "no card hides the window", "keyboard digits build the secret",
    "keyboard does not light a drawn key", "backspace takes one off", "Return sends the PIN as input, not in arguments",
    "Return empties the secret and waits", "another Return while Opening sends nothing", "a short PIN goes to the service",
    "drawn keys build and delete", "drawn go sends the PIN", "over 32 characters are not taken", "said shows on the card",
    "a new said shows again", "locking empties the field and hides the window",
    "Esc asks for screen close and hides", "Return on asleep wakes", "Space on phone_only wakes",
    "a quiet field empties after the timer", "typing before the pause is swallowed with its sentence",
    "after the pause the keyboard counts", "the key after the pause is taken", "a drawn key counts at once",
]

failed = []
log = ""
work = quick.scratch()
try:
    home = Path(work, "home")
    home.mkdir(exist_ok=True)
    desk = quick.start_desktop(work)
    try:
        cfg = Path(work, "config")
        cfg.mkdir(parents=True)
        for item in quick.OMARCHY.iterdir():
            if item.name != "shell.qml":
                (cfg / item.name).symlink_to(item)
        (cfg / "shell.qml").write_text(HARNESS, encoding="utf-8")
        extra = {"WAYLAND_DISPLAY": desk["socket"], "QT_QPA_PLATFORM": "wayland",
                 "QT_QUICK_BACKEND": "software", "LOCK_QML": str(quick.ROOT / "options/lock/Window.qml")}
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
                marker = " pass" if tail.endswith(" pass") else " fail"
                name = tail[:-len(marker)].strip()
                got[name] = marker == " pass"
            elif "FAIL " in line:
                failed.append(line[line.index("FAIL "):].strip())
        for name in expected:
            if name not in got:
                failed.append("missing check: " + name)
            elif not got[name]:
                failed.append("check failed: " + name)
        if "DONE" not in log:
            failed.append("the harness did not finish (exit %s)" % rc)
        failed += ["log: " + b for b in quick.problems(log)]
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:10] + failed[-10:]:
    print("  " + f)
if failed and "DONE" not in log:
    print("--- log ---")
    print(log[-3000:])
sys.exit(quick.finish(bool(failed), "the lock window loads, hides while locked, takes keys and empties the field"))
