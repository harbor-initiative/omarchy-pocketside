// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import "Safe.js" as Safe

// What the bar knows about the service. The files are watched, so a change is seen at once. A folder that is not there
// yet can't be watched, so while placed.json or, once set up, the state is missing, both are read again every 30 s. A
// state that nobody writes any more is noticed by one timer set for the moment it gets too old.
// status: "setup" (no placed.json), "finish" (placed.json not done), "starting" (done, no state, 15 s), "stopped"
// (done, no state), "stale" (a state more than 90 s behind or ahead of now: the service stopped answering), "newer"
// (a state of a later service than this bar knows) or "ok".
QtObject {
  id: root

  property string statePath: ""
  property string placedPath: ""
  // How long "Starting" stays before the service counts as not running.
  property int startLimit: 15000
  property int staleAfter: 90

  property WatchedFile stateFile: WatchedFile {
    path: root.statePath
  }
  property WatchedFile placedFile: WatchedFile {
    path: root.placedPath
  }

  readonly property var parsed: Safe.parseState(stateFile.text, Quickshell.env("XDG_RUNTIME_DIR") || "")
  readonly property bool newer: parsed !== null && parsed.newer === true
  readonly property var data: parsed !== null && !parsed.bad && !newer ? parsed : null

  readonly property var placed: {
    var t = placedFile.text
    if (typeof t !== "string" || t.trim() === "") return null
    try {
      var o = JSON.parse(t)
      return o !== null && typeof o === "object" ? o : { done: false }
    } catch (e) {
      return { done: false }
    }
  }
  readonly property bool placedDone: placed !== null && placed.done === true

  // Set once the wait for a state has run out; a state that comes back starts a new wait the next time it goes.
  property bool waitOver: false
  readonly property bool missing: data === null && !newer
  onMissingChanged: if (!missing) waitOver = false

  property bool stale: false
  function judge() {
    if (data === null) {
      stale = false
      return old.stop()
    }
    var age = Date.now() / 1000 - data.time
    stale = Math.abs(age) > staleAfter
    // a fresh state is looked at when it gets too old; an old one, or one from a clock that is ahead, again later
    var left = stale ? staleAfter : staleAfter - age
    old.interval = Math.max(1000, Math.min(staleAfter * 1000, Math.ceil(left * 1000)))
    old.restart()
  }
  onDataChanged: judge()
  Component.onCompleted: judge()
  property Timer old: Timer {
    onTriggered: root.judge()
  }

  property Timer wait: Timer {
    interval: root.startLimit
    running: root.placedDone && root.missing && !root.waitOver
    onTriggered: root.waitOver = true
  }

  property Timer look: Timer {
    interval: 30000
    repeat: true
    running: root.placed === null || (root.placedDone && root.missing)
    onTriggered: root.reread()
  }

  readonly property string status: {
    if (placed === null) return "setup"
    if (!placedDone) return "finish"
    if (newer) return "newer"
    if (data !== null) return stale ? "stale" : "ok"
    return waitOver ? "stopped" : "starting"
  }

  function reread() {
    stateFile.reread()
    placedFile.reread()
  }
}
