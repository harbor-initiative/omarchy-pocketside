#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Drives the onboarding overlay on a hidden desktop through a stand-in protocol backend. Opens it with the bar's own
launcher shapes, advances Welcome/Transport/Programs/Check and a QR event, feeds a malformed matrix and a text
question through the test hook, verifies that only a valid matrix is drawn and that the matrix never mirrors in a
right-to-left language, checks that Escape/cancel stops the backend, that a terminal-remedy refusal opens terminal
setup, that a locked computer refuses to open or stay open on the overlay, and that nothing is written into the
plugin folder or logged with the pairing token.
Usage: python3 -I tests/bar_onboard.py"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SECRET = "SECRET_TOKEN_123"
SECOND = "SECOND_SECRET_456"

BACKEND = r'''import json, os, signal, sys

LOG = os.environ["PB_BACKEND_LOG"]

def log(text):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(text + "\n")

def send(obj):
    sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
    sys.stdout.flush()

def on_term(signum, frame):
    log("signal:%d" % signum)
    sys.exit(0)

signal.signal(signal.SIGTERM, on_term)
signal.signal(signal.SIGINT, on_term)
log("started")
TINY = ["10101", "01010", "10101", "01010", "10101"]

for raw in sys.stdin:
    try:
        cmd = json.loads(raw)
    except ValueError:
        continue
    log("cmd:" + json.dumps(cmd, separators=(",", ":")))
    name = cmd.get("cmd")
    if name == "inspect":
        send({"event": "state", "steps": [
            {"id": "welcome", "state": "done"},
            {"id": "transport", "state": "todo"},
            {"id": "computer", "state": "todo"},
            {"id": "check", "state": "todo"},
        ], "link": None, "phone": {"paired": False}, "done": False})
    elif name == "run":
        step = cmd.get("step")
        if step == "transport":
            send({"event": "ask", "id": "transport", "kind": "choice",
                  "text": "How should your phone reach this computer?",
                  "options": [
                      {"value": "", "label": "Tailscale", "detail": "Private network"},
                      {"value": "lan", "label": "This local network", "detail": "Same Wi-Fi"},
                  ], "default": ""})
        else:
            send({"event": "step", "id": str(step), "state": "running", "text": "Running " + str(step) + "..."})
    elif name == "answer":
        qid = cmd.get("id")
        if qid == "transport":
            send({"event": "step", "id": "transport", "state": "done"})
            send({"event": "step", "id": "computer", "state": "waiting_for_phone",
                  "text": "Run that command in a terminal, then press Enter here and setup looks again."})
            send({"event": "ask", "id": "wait", "kind": "wait",
                  "text": "Press Check again when that command has finished.", "button": "Check again"})
        elif qid == "wait":
            send({"event": "step", "id": "computer", "state": "done"})
            send({"event": "qr", "kind": "install", "text": "https://example.org/",
                  "rows": TINY, "size": 5, "expires": 0})
        elif qid == "hotspot_name":
            send({"event": "ask", "id": "hotspot_key", "kind": "password",
                  "text": "Hotspot password on your phone:"})
        elif qid == "hotspot_key":
            send({"event": "qr", "kind": "pair",
                  "text": "pocketside://pair?v=1&token=%s" % os.environ["PB_SECRET"],
                  "rows": ["111", "101", "111"], "size": 3, "expires": 1800000000})
    elif name == "new_qr":
        send({"event": "qr", "kind": "pair",
              "text": "pocketside://pair?v=1&token=%s" % os.environ["PB_SECOND"],
              "rows": TINY, "size": 5, "expires": 1800000000})
    elif name == "retry":
        send({"event": "refused", "step": str(cmd.get("step") or "check"), "code": "check",
              "text": "Still not working.", "remedy": "terminal"})
    elif name in ("cancel", "quit"):
        pass
'''

HARNESS = r'''import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons

ShellRoot {
  id: root

  property int passed: 0
  property int failed: 0
  property var onboard: null
  property var after: null
  property bool done: false

  Timer {
    id: clock
    repeat: false
    onTriggered: {
      var f = root.after
      root.after = null
      if (f) f()
    }
  }

  QtObject {
    id: fakeShell
    property bool sessionLocked: false
    property var hides: []
    function hide(id) {
      hides = hides.concat([String(id)])
      if (root.onboard && root.onboard.opened) root.onboard.close()
    }
  }

  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 60
    implicitHeight: 60
    Item { id: host; anchors.fill: parent }
  }

  function later(ms, fn) {
    root.after = fn
    clock.interval = ms
    clock.restart()
  }

  function check(name, ok, detail) {
    if (ok) {
      root.passed += 1
      console.log("PASS onboard " + name)
    } else {
      root.failed += 1
      console.log("FAIL onboard " + name + (detail !== undefined ? ": " + String(detail) : ""))
    }
  }

  function card() { return root.onboard ? root.onboard.card : null }

  function nodesUnder(top) {
    var seen = []
    var out = []
    var stack = [top]
    while (stack.length) {
      var n = stack.pop()
      if (!n || n === undefined) continue
      if (seen.indexOf(n) >= 0) continue
      if (n.length !== undefined && typeof n !== "string" && n.objectName === undefined) {
        for (var k = n.length - 1; k >= 0; k--) stack.push(n[k])
        continue
      }
      seen.push(n)
      out.push(n)
      var kids = []
      if (n.children) for (var c = 0; c < n.children.length; c++) kids.push(n.children[c])
      if (n.data) for (var d = 0; d < n.data.length; d++) kids.push(n.data[d])
      if (n.contentItem) kids.push(n.contentItem)
      if (n.item) kids.push(n.item)
      for (var j = kids.length - 1; j >= 0; j--) stack.push(kids[j])
    }
    return out
  }

  function shown(item) {
    var top = root.card()
    for (var p = item; p && p !== top; p = p.parent) if (p.visible === false) return false
    return item.visible !== false
  }

  function find(pred) {
    var list = nodesUnder(root.card())
    for (var i = 0; i < list.length; i++) if (pred(list[i])) return list[i]
    return null
  }

  function pressText(word) {
    var hit = find(function(n) {
      return root.shown(n) && n.enabled !== false && (n.text === word || n.label === word)
        && (typeof n.clicked === "function" || typeof n.click === "function")
    })
    if (!hit) { root.check("press " + word, false, "not found"); return false }
    if (typeof hit.clicked === "function") hit.clicked(); else hit.click()
    return true
  }

  function seeText(word) {
    return find(function(n) {
      return root.shown(n) && typeof n.text === "string" && n.text.indexOf(word) >= 0
    }) !== null
  }

  function events(item) {
    return Qt.createQmlObject("import QtTest; TestEvent {}", item, "events")
  }

  function waitFor(pred, what, then, tries) {
    if (pred()) { then(); return }
    if ((tries || 0) > 120) { root.check(what, false, "timed out"); then(); return }
    root.later(40, function() { root.waitFor(pred, what, then, (tries || 0) + 1) })
  }

  function finish() {
    if (root.done) return
    root.done = true
    console.log("HARNESS done passed=" + root.passed + " failed=" + root.failed)
    Qt.quit()
  }

  Component.onCompleted: root.later(150, start)

  function start() {
    var comp = Qt.createComponent("file://" + encodeURI(Quickshell.env("PB_ONBOARD_QML")))
    if (comp.status === Component.Error) {
      root.check("component loads", false, comp.errorString())
      return root.finish()
    }
    root.onboard = comp.createObject(host, {
      shell: fakeShell,
      manifest: { id: "harbor-initiative.pocketside" },
      servicePath: Quickshell.env("PB_BACKEND"),
    })
    if (!root.onboard) {
      root.check("overlay created", false, comp.errorString())
      return root.finish()
    }
    root.check("overlay loads", true)
    root.phaseWelcome()
  }

  function phaseWelcome() {
    root.onboard.open("{}")
    root.waitFor(function() {
      var c = root.card()
      return c && c.steps.length === 4 && c.primaryVisible
    }, "inspect state", function() {
      var c = root.card()
      root.check("open sets opened", root.onboard.opened === true)
      root.check("state populated", c.steps.length === 4 && c.pendingStep !== null && c.pendingStep.id === "transport",
                 c.pendingStep ? c.pendingStep.id : "none")
      var primary = root.find(function(n) {
        return root.shown(n) && n.objectName === "primaryAction"
      })
      root.check("continue label", primary !== null && primary.text === "Continue", primary ? primary.text : "missing")
      root.pressText("Continue")
      root.waitFor(function() { return root.card().activeAsk !== null && root.card().activeAsk.kind === "choice" },
        "transport ask", function() {
          root.check("transport question shown", root.seeText("How should your phone reach this computer?"))
          root.check("transport options", root.card().activeAsk.options.length === 2)
          root.check("choice hint shown", root.seeText("Choose one to continue."))
          root.pressText("This local network")
          root.waitFor(function() {
            var c = root.card()
            return c.activeAsk !== null && c.activeAsk.kind === "wait"
          }, "wait ask", function() {
            root.check("step progress text", root.card().statusText.indexOf("Run that command") >= 0,
                       root.card().statusText)
            root.pressText("Check again")
            root.waitFor(function() {
              var c = root.card()
              return c.activeQr !== null && c.activeQr.kind === "install"
            }, "install qr", function() {
              var c = root.card()
              root.check("install qr instruction", root.seeText("Scan this code to download Pocketside on your phone."))
              root.check("qr matrix valid", c.qrCode.valid === true)
              root.check("qr size", c.qrCode.size === 5, c.qrCode.size)
              root.check("qr module size", c.qrCode.moduleSize >= 3, c.qrCode.moduleSize)
              var grid = root.find(function(n) { return n.objectName === "qrGrid" })
              root.check("qr grid", grid !== null && grid.columns === 5)
              root.check("rtl mirroring active", Commons.I18n.rightToLeft === true)
              root.check("card mirrored", c.LayoutMirroring.enabled === Commons.I18n.rightToLeft)
              root.check("qr grid not mirrored", grid !== null && grid.LayoutMirroring.enabled === false)
              var bad = JSON.stringify({
                event: "qr", kind: "pair", text: "pocketside://pair?v=1&token=SECRET_TOKEN_123",
                rows: ["10", "1"], size: 2, expires: 0,
              })
              c.onEvent(bad)
              root.later(60, function() {
                root.check("invalid qr hidden", c.qrCode.valid === false && c.qrCode.visible === false)
                root.check("invalid qr fallback", root.seeText("The code can't be shown"))
                c.onEvent(JSON.stringify({
                  event: "ask", id: "hotspot_name", kind: "text", text: "Name the hotspot",
                }))
                root.later(100, function() {
                  var field = root.find(function(n) { return n.objectName === "textInput" })
                  root.check("text ask field", field !== null)
                  if (field) field.text = "My Phone"
                  root.later(60, function() {
                    root.pressText("Submit")
                    root.waitFor(function() { return root.card().askKind === "password" },
                      "password ask", function() {
                        var p = root.card()
                        var pf = root.find(function(n) { return n.objectName === "textInput" })
                        root.check("password ask shown", root.seeText("Hotspot password on your phone:"))
                        root.check("password field masks", pf !== null
                                   && pf.echoMode === TextInput.Password)
                        if (pf) pf.text = "HUNTER2_SECRET"
                        root.later(60, function() {
                          root.check("password not retained in askText", p.askText === "" && p.lastCommand === "",
                                     p.askText)
                          root.pressText("Submit")
                          root.waitFor(function() {
                            var k = root.card()
                            return k.activeQr !== null && k.activeQr.kind === "pair"
                          }, "pair qr", function() {
                            var k = root.card()
                            root.check("password field cleared after submit",
                                       k.askText === "" && k.lastCommand === "" && k.activeAsk === null
                                       && pf !== null && pf.text === "")
                            root.check("pair qr valid", k.qrCode.valid === true)
                            var link = root.find(function(n) { return n.objectName === "qrLink" })
                            root.check("pair link shown", link !== null && link.text.indexOf("SECRET_TOKEN_123") >= 0)
                            root.pressText("Show a new code")
                            root.waitFor(function() {
                              var k2 = root.card()
                              return k2.activeQr !== null && k2.activeQr.text.indexOf("SECOND_SECRET_456") >= 0
                            }, "new qr", function() {
                              root.check("new qr valid", root.card().qrCode.valid === true)
                              root.card().onEvent(JSON.stringify({
                                event: "qr", kind: "adb", text: "pocketside://pair?v=1&token=EXPIRED",
                                rows: ["111", "101", "111"], size: 3, expires: 1,
                              }))
                              root.waitFor(function() {
                                var k3 = root.card()
                                return k3.activeQr !== null && k3.activeQr.kind === "pair"
                                  && k3.activeQr.text.indexOf("SECOND_SECRET_456") >= 0
                              }, "expired qr renews", function() {
                                root.check("expired qr renews automatically", root.card().activeQr !== null)
                                root.card().forceActiveFocus()
                                root.later(100, function() {
                                  root.events(root.card()).keyClick(Qt.Key_Escape, Qt.NoModifier, -1)
                                  root.waitFor(function() { return root.onboard.opened === false },
                                    "escape closes", function() {
                                      root.check("closed on escape", root.onboard.opened === false)
                                      root.check("secrets cleared", root.card().activeQr === null
                                                 && root.card().activeAsk === null
                                                 && root.card().lastCommand === ""
                                                 && root.card().askText === "" && root.card().codeDigits === ""
                                                 && root.card().multiSelected.length === 0)
                                      root.check("hidden via shell", fakeShell.hides.length > 0)
                                      root.later(1100, root.phaseRefusal)
                                    })
                                })
                              })
                            })
                          })
                        })
                      })
                    })
                  })
                })
              })
            })
          })
        })
  }

  function phaseRefusal() {
    var before = fakeShell.hides.length
    root.onboard.open("{}")
    root.waitFor(function() {
      var c = root.card()
      return c.steps.length === 4 && c.primaryVisible
    }, "reopen for refusal", function() {
      var c0 = root.card()
      c0.lastCommand = "SECRET_LAST_COMMAND"
      c0.askText = "SECRET_ASK_TEXT"
      c0.codeDigits = "123456"
      c0.multiSelected = ["1"]
      var cf = root.find(function(n) { return n.objectName === "textInput" })
      if (cf) cf.text = "SECRET_FIELD"
      c0.onEvent(JSON.stringify({
        event: "refused", step: "check", code: "check",
        text: "Phone not answering.", remedy: "retry",
      }))
      root.later(100, function() {
        root.check("refusal clears retained secrets",
                   c0.lastCommand === "" && c0.askText === "" && c0.codeDigits === ""
                   && c0.multiSelected.length === 0 && cf !== null && cf.text === "")
        root.check("refusal shown", root.seeText("Phone not answering."))
        root.pressText("Try again")
        root.waitFor(function() { return root.seeText("Still not working.") }, "retry refusal", function() {
          root.check("retry button asks the backend", root.seeText("Still not working."))
          root.pressText("Open terminal setup")
          root.waitFor(function() {
            return root.onboard.opened === false && fakeShell.hides.length > before
          }, "terminal closes overlay", function() {
            root.check("terminal button closes", root.onboard.opened === false)
            root.check("terminal button hides", fakeShell.hides.length > before)
            root.later(1100, root.phaseLock)
          })
        })
      })
    })
  }

  function phaseLock() {
    fakeShell.sessionLocked = true
    var before = fakeShell.hides.length
    root.onboard.open("{}")
    root.later(150, function() {
      root.check("locked open refused", root.onboard.opened === false)
      root.check("locked starts no backend", root.card().sessionActive === false)
      fakeShell.sessionLocked = false
      root.onboard.open("{}")
      root.waitFor(function() { return root.card().steps.length === 4 }, "open before lock", function() {
        fakeShell.sessionLocked = true
        root.waitFor(function() { return root.onboard.opened === false }, "lock dismisses", function() {
          root.check("lock dismisses overlay", root.onboard.opened === false)
          root.check("lock hides overlay", fakeShell.hides.length > before)
          root.later(1100, root.finish)
        })
      })
    })
  }
}
'''

STANDALONE = r'''import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import qs.Commons

ShellRoot {
  id: root

  property int passed: 0
  property int failed: 0
  property bool done: false
  property var win: null
  property var win2: null
  property var win3: null
  property var after: null
  readonly property string lockFile: Quickshell.env("PB_LOCK_FILE")
  readonly property string backendLog: Quickshell.env("PB_BACKEND2_LOG")

  Timer {
    id: clock
    repeat: false
    onTriggered: {
      var f = root.after
      root.after = null
      if (f) f()
    }
  }

  FloatingWindow {
    visible: true
    implicitWidth: 40
    implicitHeight: 40
    Item { anchors.fill: parent }
  }

  Process {
    id: toggle
    property var then: null
    stdout: StdioCollector { waitForEnd: true }
    stderr: StdioCollector { waitForEnd: true }
    onExited: function() {
      var f = then
      then = null
      if (f) f()
    }
  }

  Process {
    id: reader
    property var then: null
    stdout: StdioCollector { id: readerOut; waitForEnd: true }
    stderr: StdioCollector { waitForEnd: true }
    onExited: function() {
      var f = then
      then = null
      if (f) f(readerOut.text)
    }
  }

  function later(ms, fn) {
    root.after = fn
    clock.interval = ms
    clock.restart()
  }

  function check(name, ok, detail) {
    if (ok) {
      root.passed += 1
      console.log("PASS standalone " + name)
    } else {
      root.failed += 1
      console.log("FAIL standalone " + name + (detail !== undefined ? ": " + String(detail) : ""))
    }
  }

  function waitFor(pred, what, then, tries) {
    if (pred()) { then(); return }
    if ((tries || 0) > 250) { root.check(what, false, "timed out"); then(); return }
    root.later(40, function() { root.waitFor(pred, what, then, (tries || 0) + 1) })
  }

  function finish() {
    if (root.done) return
    root.done = true
    console.log("HARNESS standalone done passed=" + root.passed + " failed=" + root.failed)
    Qt.quit()
  }

  function setLocked(yes, then) {
    toggle.command = yes ? ["touch", root.lockFile] : ["rm", "-f", root.lockFile]
    toggle.then = then
    toggle.running = true
  }

  function readLog(cb) {
    reader.command = ["cat", root.backendLog]
    reader.then = cb
    reader.running = true
  }

  function makeWindow() {
    var comp = Qt.createComponent("file://" + encodeURI(Quickshell.env("PB_WINDOW_QML")))
    if (comp.status === Component.Error) {
      root.check("standalone component loads", false, comp.errorString())
      return null
    }
    var w = comp.createObject(null, {})
    if (!w) root.check("standalone window creates", false, comp.errorString())
    return w
  }

  Component.onCompleted: root.later(150, start)

  function start() {
    root.win = root.makeWindow()
    if (!root.win) return root.finish()
    root.waitFor(function() { return root.win.lockChecked }, "startup lock check", function() {
      root.check("locked startup is detected", root.win.locked === true, root.win.locked)
      root.check("locked startup closes before a session",
                 root.win.visible === false && root.win.card === null, root.win.visible)
      root.setLocked(false, function() { root.later(150, root.phaseUnlocked) })
    })
  }

  function phaseUnlocked() {
    root.win2 = root.makeWindow()
    if (!root.win2) return root.finish()
    root.waitFor(function() {
      var w = root.win2
      return w && w.lockChecked && w.card !== null && w.card.steps.length === 4 && w.card.sessionActive
    }, "unlocked window session", function() {
      var card = root.win2.card
      root.check("unlocked window opens the card", card !== null && root.win2.visible === true)
      card.onEvent(JSON.stringify({
        event: "ask", id: "replace", kind: "confirm", text: "Replace?", confirm: "Replace", cancel: "Keep",
      }))
      root.later(80, function() {
        root.check("confirm ask shown", card.activeAsk !== null && card.activeAsk.kind === "confirm")
        root.win2.escapeAction()
        root.check("escape cancels a confirm instead of closing",
                   card.activeAsk === null && root.win2.visible !== false, card.activeAsk)
        root.win2.escapeAction()
        root.waitFor(function() { return root.win2.visible === false }, "escape closes window", function() {
          root.check("escape with no dialog closes the standalone window", root.win2.visible === false)
          root.check("closing stops the session", card.sessionActive === false)
          root.later(150, root.phaseLockDismiss)
        })
      })
    })
  }

  function phaseLockDismiss() {
    root.win3 = root.makeWindow()
    if (!root.win3) return root.finish()
    root.waitFor(function() {
      var w = root.win3
      return w && w.lockChecked && w.card !== null && w.card.steps.length === 4 && w.card.sessionActive
    }, "window before lock", function() {
      var card = root.win3.card
      root.setLocked(true, function() {
        root.waitFor(function() { return root.win3.locked === true && root.win3.visible === false },
          "lock dismisses standalone window", function() {
            root.check("lock closes the standalone window", root.win3.visible === false, root.win3.visible)
            root.check("lock stops its session", card.sessionActive === false)
            root.later(200, function() {
              root.readLog(function(text) {
                var starts = (text.match(/^started$/gm) || []).length
                root.check("a locked startup started no backend", starts === 2, starts)
                root.check("escape answer reached the backend",
                           text.indexOf('cmd:{"cmd":"answer","id":"replace","value":""}') >= 0, text.slice(-300))
                root.check("closing windows cancelled their sessions",
                           (text.match(/cmd:\{"cmd":"cancel"\}/g) || []).length >= 2, text.slice(-300))
                root.finish()
              })
            })
          })
      })
    })
  }
}
'''


def snapshot(folder):
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(folder))] = p.read_bytes()
    return out


failed = []
work = quick.scratch()
try:
    backend = Path(work, "fake_backend.py")
    backend.write_text(BACKEND, encoding="utf-8")
    backend_log = Path(work, "backend.log")
    backend2_log = Path(work, "backend2.log")
    harness_dir = Path(work, "harness")
    harness_dir.mkdir(parents=True)
    (harness_dir / "Onboard.qml").write_text(HARNESS, encoding="utf-8")
    (harness_dir / "Standalone.qml").write_text(STANDALONE, encoding="utf-8")
    home = Path(work, "home")
    (home / ".config" / "omarchy").mkdir(parents=True, exist_ok=True)
    (home / ".config" / "omarchy" / "language").write_text("ar\n", encoding="utf-8")
    lock_file = Path(work, "standalone.locked")
    lock_file.touch()
    bin_dir = Path(work, "bin")
    bin_dir.mkdir(parents=True, exist_ok=True)
    lock_helper = bin_dir / "omarchy-hyprland-session-locked"
    lock_helper.write_text('#!/bin/sh\n[ -f "$PB_LOCK_FILE" ] && exit 0\nexit 1\n', encoding="utf-8")
    lock_helper.chmod(0o755)

    bar_before = snapshot(quick.ROOT / "bar")
    manifest_before = (quick.ROOT / "manifest.json").read_bytes()

    quick.HARNESS = harness_dir
    desk = quick.start_desktop(work)
    try:
        rc, log = quick.run(work, "Onboard.qml", {
            "PB_BACKEND": str(backend),
            "PB_BACKEND_LOG": str(backend_log),
            "PB_ONBOARD_QML": str(quick.ROOT / "bar" / "Onboard.qml"),
            "PB_SECRET": "SECRET_TOKEN_123",
            "PB_SECOND": "SECOND_SECRET_456",
        }, desk, timeout=90)
        rc2, stand_log = quick.run(work, "Standalone.qml", {
            "PB_BACKEND": str(backend),
            "PB_BACKEND_LOG": str(backend2_log),
            "PB_BACKEND2_LOG": str(backend2_log),
            "PB_WINDOW_QML": str(quick.ROOT / "desktop" / "OnboardWindow.qml"),
            "POCKETSIDE_SERVICE": str(backend),
            "POCKETSIDE_PLUGIN": str(quick.ROOT),
            "PB_LOCK_FILE": str(lock_file),
        }, desk, timeout=90)
    finally:
        quick.stop_desktop(desk)

    passed = [l for l in log.splitlines() if "PASS onboard " in l]
    for l in log.splitlines():
        if "FAIL onboard " in l:
            failed.append(l[l.index("FAIL onboard "):].strip())
    if "HARNESS done" not in log:
        failed.append("the harness did not finish (exit %s)" % rc)
    if not passed:
        failed.append("no onboarding checks passed")
    if rc != 0:
        failed.append("Quickshell did not quit by itself (exit %d)" % rc)
    # The hidden sway has no Hyprland IPC; the overlay's monitor refresh warns there and nowhere else.
    failed += ["log: " + b for b in quick.problems(log)
               if "quickshell.hyprland.ipc: Error making request" not in b]

    # The pairing token and ADB secret never appear in the shell's log or the terminal line.
    for secret in (SECRET, SECOND):
        if secret in log:
            failed.append("the pairing token appeared in the shell log")
        if secret in (backend_log.read_text(errors="replace") if backend_log.exists() else ""):
            failed.append("the pairing token appeared in the backend command log")
    if "HUNTER2_SECRET" in log:
        failed.append("the password appeared in the shell log")

    commands = backend_log.read_text(errors="replace") if backend_log.exists() else ""
    for want in ('cmd:{"cmd":"inspect"}',
                 'cmd:{"cmd":"run","step":"transport"}',
                 'cmd:{"cmd":"answer","id":"transport","value":"lan"}',
                 'cmd:{"cmd":"answer","id":"wait","value":""}',
                 'cmd:{"cmd":"answer","id":"hotspot_name","value":"My Phone"}',
                 'cmd:{"cmd":"answer","id":"hotspot_key","value":"HUNTER2_SECRET"}',
                 'cmd:{"cmd":"retry","step":"check"}',
                 'cmd:{"cmd":"new_qr"}',
                 'cmd:{"cmd":"cancel"}', 'cmd:{"cmd":"quit"}', "signal:15"):
        if want not in commands:
            failed.append("the backend did not receive %s" % want)
    if commands.count("cmd:{\"cmd\":\"new_qr\"}") < 2:
        failed.append("new_qr was not sent for the button and the expiry timer")
    if commands.count("cmd:{\"cmd\":\"cancel\"}") < 2:
        failed.append("cancel was not sent for each close")

    stub_log = Path(work, "stub.log")
    terminal = [l for l in (stub_log.read_text(errors="replace").splitlines() if stub_log.exists() else [])
                if l.startswith("omarchy-launch-floating-terminal-with-presentation")]
    if not any(str(backend) in l and l.endswith(" setup]") for l in terminal):
        failed.append("terminal setup was not launched from the refusal: %r" % terminal)

    bar_after = snapshot(quick.ROOT / "bar")
    if bar_after != bar_before:
        failed.append("the plugin's bar folder was written to")
    if (quick.ROOT / "manifest.json").read_bytes() != manifest_before:
        failed.append("the plugin manifest was written to")

    passed += [l for l in stand_log.splitlines() if "PASS standalone " in l]
    for l in stand_log.splitlines():
        if "FAIL standalone " in l:
            failed.append(l[l.index("FAIL standalone "):].strip())
    if "HARNESS standalone done" not in stand_log:
        failed.append("the standalone harness did not finish (exit %s)" % rc2)
    if rc2 != 0:
        failed.append("the standalone Quickshell did not quit by itself (exit %d)" % rc2)
    failed += ["standalone log: " + b for b in quick.problems(stand_log)
               if "quickshell.hyprland.ipc: Error making request" not in b]
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
print("checks: %d passed" % (len(passed) if "passed" in dir() else 0))
sys.exit(quick.finish(bool(failed), "the onboarding overlay renders, cancels and locks without leaking secrets"))
