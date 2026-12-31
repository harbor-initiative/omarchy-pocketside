// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Ui

// Test harness for tests/bar_load.py, copied into a throwaway config. For each file in the files JSON (a list of
// absolute paths) it makes a component, then an object of it in a hidden window, and prints one line: LOAD ok PATH,
// or LOAD fail PATH: the message. The props JSON maps a path to the properties to give that object. The markers
// "@panel", "@act", "@bar", "@anchor" and "@memory" stand for the panel's contents (PB_PANEL, given the state
// sample), a function that takes commands, the bar API, an item to anchor to, and the bar's memory. The JSON files
// are named by environment paths: the props map can be larger than one environment value may hold. Quickshell
// prints every QML warning to its log; the test reads those too.
ShellRoot {
  id: root

  FileView { id: filesFile; path: Quickshell.env("PB_FILES_FILE") || ""; blockLoading: true; printErrors: false }
  FileView { id: propsFile; path: Quickshell.env("PB_PROPS_FILE") || ""; blockLoading: true; printErrors: false }
  FileView { id: sampleFile; path: Quickshell.env("PB_SAMPLE_FILE") || ""; blockLoading: true; printErrors: false }
  readonly property var files: JSON.parse(filesFile.text() || "[]")
  readonly property var props: JSON.parse(propsFile.text() || "{}")
  readonly property var sample: JSON.parse(sampleFile.text() || "null")

  PluginBarApi {
    id: api
    pluginId: "harbor-initiative.pocketside"
    moduleName: "harbor-initiative.pocketside"
  }

  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 480
    implicitHeight: 900
    Rectangle {
      id: holder
      anchors.fill: parent
      color: "white"
      Rectangle { id: anchor; x: 10; y: 10; width: 40; height: 28 }
      // what the parts of the panel read from it
      Loader {
        id: panel
        visible: false
        Component.onCompleted: setSource(Quickshell.env("PB_PANEL"),
          { s: root.sample, status: "ok" })
      }
    }
  }

  function given(v) {
    if (v === "@panel") return panel.item
    if (v === "@bar") return api
    if (v === "@anchor") return anchor
    if (v === "@memory") return { drafts: {}, shown: 0 }
    if (v === "@act") return function(args, input) { console.log("ACT " + JSON.stringify(args)) }
    return v
  }

  Timer {
    interval: 200
    running: true
    repeat: false
    onTriggered: {
      for (var i = 0; i < root.files.length; i++) {
        var path = root.files[i]
        var c = Qt.createComponent("file://" + encodeURI(path))
        if (c.status === Component.Error) {
          console.log("LOAD fail " + path + ": " + c.errorString().replace(/\n/g, " | "))
          continue
        }
        var given_ = {}
        var wanted = root.props[path] || {}
        for (var k in wanted) given_[k] = root.given(wanted[k])
        var o = c.createObject(holder, given_)
        if (o === null) {
          console.log("LOAD fail " + path + ": could not be made: " + c.errorString().replace(/\n/g, " | "))
          continue
        }
        console.log("LOAD ok " + path)
        o.destroy()
      }
      console.log("LOAD done " + root.files.length)
      Qt.quit()
    }
  }
}
