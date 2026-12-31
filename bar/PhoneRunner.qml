// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Io
import "Safe.js" as Safe

// Runs pocketside one command at a time, from a queue. Every argument is its
// own list item: no shell, no string joining. Reply text goes to standard
// input, never onto the command line. A command that fails gives the one
// sentence it printed (or a fallback) through `failed`.
QtObject {
  id: root

  // The real command; a test replaces it with a stand-in through the widget.
  property string command: "pocketside"
  readonly property int maxQueue: 20
  readonly property int limitMs: 10000
  property var queue: []
  property bool busy: false
  property string fallbackFailure: ""
  property string notRunningText: ""

  signal failed(string text)

  // done(exitCode, sentence) runs after each command, optional. quiet: a
  // failure is not shown (the bar's lock report, sent without asking).
  function run(args, input, done, quiet) {
    if (queue.length >= maxQueue) return false
    queue.push({ argv: [command].concat(args), input: input || "", done: done || null, quiet: quiet === true })
    queue = queue
    if (!busy) next()
    return true
  }

  function next() {
    if (queue.length === 0) { busy = false; return }
    busy = true
    var job = queue[0]
    queue = queue.slice(1)
    proc.job = job
    proc.command = job.argv
    proc.stdinEnabled = job.input !== ""
    proc.running = true
    watchdog.restart()
  }

  property Process proc: Process {
    property var job: null
    stdout: StdioCollector { id: out; waitForEnd: true }
    // read so that a noisy command never blocks, and never shown: a fault's trace names folders of this computer
    stderr: StdioCollector { waitForEnd: true }
    onStarted: {
      // One line, newline-terminated: the Process API here cannot close stdin,
      // so the command must stop reading after the line, not wait for end of file.
      if (job && job.input !== "") write(job.input + "\n")
    }
    onExited: function(exitCode, exitStatus) {
      watchdog.stop()
      var lines = out.text.split("\n").filter(function(l) { return l.trim() !== "" })
      var text = lines.length > 0 ? Safe.str(lines[lines.length - 1].trim(), 300) : ""
      var sentence = ""
      if (exitCode !== 0) {
        sentence = exitCode === 3 ? root.notRunningText : (text || root.fallbackFailure)
        if (!(job && job.quiet)) root.failed(sentence)
      }
      var done = job ? job.done : null
      job = null
      if (done) done(exitCode, sentence)
      next()
    }
  }

  // pocketside answers within 1 s, and the spec allows 5 s per command. The
  // watchdog is 10 s: a hung child is killed so it cannot block the queue.
  property Timer watchdog: Timer {
    interval: root.limitMs
    repeat: false
    onTriggered: {
      if (proc.running) {
        proc.signal(9)
        return
      }
      // It never started (no such command): there is no exit to wait for.
      var job = proc.job
      proc.job = null
      if (!job) return
      if (!job.quiet) root.failed(root.notRunningText || root.fallbackFailure)
      if (job.done) job.done(3, root.notRunningText)
      root.next()
    }
  }
}
