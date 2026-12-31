// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQml
import Quickshell.Io
import "Safe.js" as Safe

// Which of the ready options has which place, from each one's option.json. Read once when an option comes: a change
// in the plugin's folder loads the whole bar anew. With no option ready, nothing is read.
QtObject {
  id: list

  property string optionsDir: ""
  property var names: []
  // { "Tile": ["ring", ...], ... }, each in the order of `names`, and each option's title by its name.
  property var places: ({})
  property var titles: ({})

  function collect() {
    var found = {}, heads = {}
    Safe.PLACES.forEach(function(p) { found[p] = [] })
    names.forEach(function(name) {
      for (var i = 0; i < readers.count; i++) {
        var reader = readers.objectAt(i)
        if (!reader || reader.modelData !== name) continue
        heads[name] = reader.info.title
        reader.info.places.forEach(function(p) { found[p].push(name) })
      }
    })
    if (JSON.stringify(found) !== JSON.stringify(places)) places = found
    titles = heads
  }
  onNamesChanged: Qt.callLater(collect)

  property Instantiator readers: Instantiator {
    model: list.names
    delegate: QtObject {
      required property string modelData
      property FileView file: FileView {
        path: Safe.nameOk(modelData) ? list.optionsDir + "/" + modelData + "/option.json" : ""
        blockLoading: true
        printErrors: false
      }
      readonly property var info: Safe.optionOf(file.text())
    }
    onObjectAdded: Qt.callLater(list.collect)
    onObjectRemoved: Qt.callLater(list.collect)
  }
}
