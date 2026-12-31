#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera in the bar on a hidden desktop: the sign window shows only while the camera is on, says starting,
paused, on and the keep question, hides while locked, and lets Stop and Keep act through `act`; the tile switches the
camera on and off and opens the page on the first use; the row opens the page; the page shows the browser steps, sends
camera told when shown with the camera on, Front and Turn buttons, and copies text to wl-copy on standard input, never
on the command line."""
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
import qs.Commons
import qs.Commons as Commons

ShellRoot {
  id: root
  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 560
    implicitHeight: 1000
    Rectangle { id: holder; anchors.fill: parent; color: "white" }
  }
  property var calls: []
  property var opts: Quickshell.env("CAMERA_DIR")
  property var optionsRoot: Quickshell.env("CAMERA_OPTIONS")
  property var barOpts: Quickshell.env("CAMERA_BAR")
  property var phase: 0

  function ok(name, cond) { console.log("CHECK " + name + " " + (cond ? "pass" : "fail")) }
  function act(args, input) { calls.push({ args: args, input: input }) }
  function count(word) { return calls.filter(function(c) { return c.args.indexOf(word) >= 0 }).length }
  function st(over) {
    var c = { on: false, live: false, used: false, facing: "back", ask: false, why: null, since: null,
              denied: [], told: true }
    if (over) for (var k in over) c[k] = over[k]
    return { phone: { name: "Example phone" }, camera: c }
  }
  function make(path, parent, props) {
    var c = Qt.createComponent("file://" + encodeURI(path))
    if (c.status === Component.Error) { console.log("FAIL load " + path + " " + c.errorString()); return null }
    var o = c.createObject(parent || holder, props || {})
    if (o === null) console.log("FAIL make " + path + " " + c.errorString())
    return o
  }
  function findText(item, text) {
    if (!item) return null
    if (item.text === text) return item
    var kids = []
    if (item.children) for (var i = 0; i < item.children.length; i++) kids.push(item.children[i])
    for (var j = 0; j < kids.length; j++) {
      var f = findText(kids[j], text)
      if (f) return f
    }
    return null
  }
  function hasText(item, part) {
    if (!item) return false
    if (typeof item.text === "string" && item.text.indexOf(part) >= 0) return true
    var kids = []
    if (item.children) for (var i = 0; i < item.children.length; i++) kids.push(item.children[i])
    for (var j = 0; j < kids.length; j++) if (hasText(kids[j], part)) return true
    return false
  }
  Timer { id: clock; property var fn: null; onTriggered: if (fn) fn() }
  function later(ms, fn) { clock.fn = fn; clock.interval = ms; clock.restart() }

  function first() {
    // --- the sign window
    var w = make(opts + "/Window.qml", root, { s: st({ on: false }), act: act })
    ok("window hidden when off", w !== null && w.visible === false)
    ok("sign never shows with no state", (function() { w.s = null; return w.visible === false })())
    w.s = st({ on: true, live: true })
    ok("window visible while on", w.visible === true && w.kind === "on" && w.words === "Phone camera on",
       w.kind + " " + w.words)
    w.s = st({ on: true, live: false, why: "starting" })
    ok("sign says starting", w.kind === "starting" && w.words === "Phone camera starting", w.words)
    w.s = st({ on: true, live: false, why: null })
    ok("sign says paused when no picture", w.kind === "paused" && w.words === "Phone camera paused", w.words)
    w.s = st({ on: true, live: true, ask: true })
    ok("sign asks the keep question", w.kind === "ask" && w.words === "Still using your phone's camera?", w.words)
    calls = []
    w.stop()
    w.keep()
    ok("Stop and Keep go through act with camera off and keep",
       calls.length === 2 && calls[0].args.join(" ") === "camera off" && calls[1].args.join(" ") === "camera keep",
       JSON.stringify(calls))
    w.s = st({ on: false })
    ok("sign goes off at once when the state says off", w.visible === false)
    w.destroy()

    // --- the tile
    var t = make(opts + "/Tile.qml", holder, { s: st({ on: false, told: true }), act: act })
    ok("tile is Camera and Off", t && t.name === "Camera" && t.value === "Off" && t.on === false, t && (t.name + " " + t.value))
    calls = []
    t.click()
    ok("tile off sends camera on with no word in arguments",
       calls.length === 1 && JSON.stringify(calls[0].args) === JSON.stringify(["camera", "on"])
       && calls[0].input === "", JSON.stringify(calls))
    var opened = 0
    t.openPage.connect(function() { opened++ })
    t.s = st({ on: false, told: false })
    t.click()
    ok("tile opens the page the first time (told false)", opened === 1, opened)
    calls = []
    t.s = st({ on: true, live: true, told: true })
    ok("tile on says On", t.on === true && t.value === "On", t.value)
    t.click()
    ok("tile on sends camera off", calls.length === 1 && calls[0].args.join(" ") === "camera off", JSON.stringify(calls))
    t.s = st({ on: true, live: false, why: "starting", told: true })
    ok("tile shows starting", t.value === "Starting", t.value)
    t.s = st({ on: true, live: false, why: null, told: true })
    ok("tile shows paused", t.value === "Paused", t.value)
    t.destroy()

    // --- the row
    var r = make(opts + "/Row.qml", holder, { s: st(), act: act })
    opened = 0
    r.openPage.connect(function() { opened++ })
    r.click()
    ok("row says Use as camera and opens the page", r.label === "Use as camera" && opened === 1, r.label + " " + opened)
    r.destroy()

    // --- the page
    calls = []
    var p = make(opts + "/Page.qml", holder, { s: st({ on: true, live: true, told: false }), act: act,
      copyCommand: Quickshell.env("CAMERA_COPY") })
    ok("page title is Set up your browser", p && p.title === "Set up your browser", p && p.title)
    p.start()
    ok("page shown with the camera on sends camera told once",
       calls.length === 1 && calls[0].args.join(" ") === "camera told", JSON.stringify(calls))
    p.start()
    ok("page does not send told twice", calls.length === 1, calls.length)
    ok("page says this computer for the microphone and own cameras",
       hasText(p, "Your microphone stays this computer's.")
       && hasText(p, "this computer's own cameras"), "missing this computer")
    ok("page shows the browser addresses and the denied browser sentence",
       hasText(p, "media.webrtc.camera.allow-pipewire")
       && hasText(p, "chrome://flags/#enable-webrtc-pipewire-camera")
       && hasText(p, "Firefox isn't allowed to use cameras."), "missing address or denied")
    calls = []
    var front = findText(p, "Front camera")
    var turn = findText(p, "Turn the picture")
    if (front) front.clicked()
    if (turn) turn.clicked()
    ok("page Front and Turn buttons send camera front and camera turn",
       calls.length === 2 && calls[0].args.join(" ") === "camera front"
       && calls[1].args.join(" ") === "camera turn", JSON.stringify(calls))
    p.copy("about:config")
    ok("copy shows Copied and does not put the address in act arguments",
       p.copied === "about:config" && calls.length === 2, p.copied)
    p.s = st({ on: false })
    ok("page hides Front and Turn when the camera is off", p.on === false, p.on)
    later(700, second)
  }

  function second() {
    // --- locked: the bar hides a Window part and passes no state
    var slot = make(barOpts + "/OptionSlot.qml", holder, {
      name: "camera", place: "Window", optionsDir: optionsRoot, wanted: true,
      s: st({ on: true, live: true }), locked: true, act: act })
    ok("OptionSlot accepts the QtObject window", slot !== null && slot.part !== null
       && slot.window !== null && typeof slot.window.visible === "boolean", slot && String(slot.out))
    ok("window hidden while the computer is locked", slot !== null && slot.window !== null
       && slot.window.visible === false, slot && slot.window && String(slot.window.visible))
    slot.locked = false
    later(400, function() {
      ok("window shows again when unlocked and on", slot.window !== null && slot.window.visible === true,
         slot.window && String(slot.window.visible))
      slot.s = st({ on: false })
      later(300, function() {
        ok("window hides at once when on is false through the bar", slot.window !== null
           && slot.window.visible === false, slot.window && String(slot.window.visible))
        console.log("DONE")
        Qt.quit()
      })
    })
  }
  Component.onCompleted: Qt.callLater(first)
}
'''

expected = [
    "window hidden when off", "sign never shows with no state", "window visible while on", "sign says starting",
    "sign says paused when no picture", "sign asks the keep question",
    "Stop and Keep go through act with camera off and keep", "sign goes off at once when the state says off",
    "tile is Camera and Off", "tile off sends camera on with no word in arguments",
    "tile opens the page the first time (told false)", "tile on says On", "tile on sends camera off",
    "tile shows starting", "tile shows paused", "row says Use as camera and opens the page",
    "page title is Set up your browser", "page shown with the camera on sends camera told once",
    "page does not send told twice", "page says this computer for the microphone and own cameras",
    "page shows the browser addresses and the denied browser sentence",
    "page Front and Turn buttons send camera front and camera turn", "copy shows Copied and does not put the address in act arguments",
    "page hides Front and Turn when the camera is off", "OptionSlot accepts the QtObject window",
    "window hidden while the computer is locked", "window shows again when unlocked and on",
    "window hides at once when on is false through the bar",
]

failed = []
work = quick.scratch()
try:
    home = Path(work, "home")
    home.mkdir(exist_ok=True)
    copy = Path(work, "copy.sh")
    copy_log = Path(work, "copy.log")
    copy.write_text('''#!/bin/sh
{ printf 'args'; for a in "$@"; do printf ' [%s]' "$a"; done; printf '\\n'; cat; printf '\\n'; } >> "$PK_COPY_LOG"
''')
    copy.chmod(0o755)
    desk = quick.start_desktop(work)
    try:
        cfg = Path(work, "config")
        cfg.mkdir(parents=True)
        for item in quick.OMARCHY.iterdir():
            if item.name != "shell.qml":
                (cfg / item.name).symlink_to(item)
        (cfg / "shell.qml").write_text(HARNESS, encoding="utf-8")
        extra = {"WAYLAND_DISPLAY": desk["socket"], "QT_QPA_PLATFORM": "wayland",
                 "QT_QUICK_BACKEND": "software", "CAMERA_DIR": str(quick.ROOT / "options" / "camera"),
                 "CAMERA_OPTIONS": str(quick.ROOT / "options"),
                 "CAMERA_BAR": str(quick.ROOT / "bar"), "CAMERA_COPY": str(copy),
                 "PK_COPY_LOG": str(copy_log)}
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
        text = copy_log.read_text() if copy_log.exists() else ""
        lines = text.splitlines()
        if not lines or lines[0].strip() != "args":
            failed.append("break: words as arguments: copy put an address on the command line: " + repr(lines[:2]))
        if len(lines) < 2 or lines[1].strip() != "about:config":
            failed.append("copy did not deliver the address on standard input: " + repr(lines[:2]))
        if "about:config" in lines[0] if lines else False:
            failed.append("copy address appeared in arguments")
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:10] + failed[-10:]:
    print("  " + f)
if failed and "DONE" not in log:
    print("--- log ---")
    print(log[-3000:])
sys.exit(quick.finish(bool(failed), "camera tile, row, page and sign window work and hide while locked"))
