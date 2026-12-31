// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons

// The switches: the shared clipboard, the phone's sound, and a tile from each option that is ready and has one (its
// Tile.qml). One that is not there takes no room, and the others share the width: up to four in one row, then rows
// of three or four.
Grid {
  id: tiles

  required property var panel
  readonly property var s: panel.s

  readonly property bool clipboardShown: panel.running && s.on.clipboard !== undefined
  // a phone that is away keeps its tile, dimmed
  readonly property bool soundShown: panel.running && (panel.has("sound") || panel.away)
  property int optionCount: 0
  readonly property int count: (clipboardShown ? 1 : 0) + (soundShown ? 1 : 0) + optionCount
  readonly property int across: count <= 4 ? Math.max(1, count) : count <= 6 ? 3 : 4
  // never below zero: with no width given, the grid would otherwise size itself from its tiles without end
  readonly property real tileWidth: Math.max(0, Math.floor((width - columnSpacing * (across - 1)) / across))

  function recount() {
    var n = 0
    for (var i = 0; i < slots.count; i++) if (slots.itemAt(i) && slots.itemAt(i).drawn) n++
    optionCount = n
  }

  columns: across
  columnSpacing: Style.spacing.controlGap
  rowSpacing: Style.spacing.controlGap

  Tile {
    visible: tiles.clipboardShown
    width: tiles.tileWidth
    on: tiles.clipboardShown && tiles.s.on.clipboard
    idle: tiles.panel.away
    icon: on ? "\u{F014D}" : "\u{F014C}"
    name: tiles.panel.strings.t("tile.clipboard")
    value: tiles.panel.strings.t(on ? "tile.on" : "tile.off")
    tooltipText: tiles.panel.strings.t("menu.clipboard")
    onClicked: tiles.panel.act(["option", "clipboard", tiles.s.on.clipboard ? "off" : "on"])
  }
  Tile {
    visible: tiles.soundShown
    width: tiles.tileWidth
    on: tiles.soundShown && tiles.s.sound
    idle: tiles.panel.away
    icon: on ? "\u{F057E}" : "\u{F0581}"
    name: tiles.panel.strings.t("tile.sound")
    value: tiles.panel.strings.t(on ? "tile.on" : "tile.off")
    tooltipText: tiles.panel.strings.t("menu.sound")
    onClicked: tiles.panel.act(["sound", tiles.s.sound ? "off" : "on"])
  }

  Repeater {
    id: slots
    model: ScriptModel { values: tiles.panel.places.Tile || [] }
    onItemRemoved: Qt.callLater(tiles.recount)
    delegate: PanelPart {
      id: tilePart
      panel: tiles.panel
      place: "Tile"
      wanted: tiles.panel.running      // a switch holds no words of the phone: it stays on a locked computer
      slotWidth: tiles.tileWidth
      tallest: Style.space(96)
      onDrawnChanged: Qt.callLater(tiles.recount)

      // a tile that says `openPage()` opens its option's Page.qml, where it has one; never on a locked computer
      Connections {
        target: tilePart.part
        ignoreUnknownSignals: true
        function onOpenPage() {
          if (!tiles.panel.locked && (tiles.panel.places.Page || []).indexOf(tilePart.name) >= 0)
            tiles.panel.pageRequested("option:" + tilePart.name)
        }
      }
    }
  }
}
