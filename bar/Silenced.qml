// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons

// The silenced apps, opened from the menu's "Silenced apps...": each with its switch.
Column {
  id: silenced

  required property var panel
  readonly property bool shown: panel.onMain && panel.silencedOpen && panel.has("alerts") && !panel.locked
  readonly property var apps: shown ? panel.s.silenced : []

  visible: shown
  spacing: Style.spacing.xxs

  SectionHead { title: silenced.panel.strings.t("silenced.title") }

  // no one silenced yet, or how to take one back: said once, not under every app
  Text {
    width: parent.width
    wrapMode: Text.Wrap
    horizontalAlignment: Text.AlignLeft
    bottomPadding: Style.spacing.md
    textFormat: Text.PlainText
    text: silenced.panel.strings.t(silenced.apps.length === 0 ? "silenced.empty" : "silenced.hint")
    color: silenced.panel.ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Repeater {
    model: ScriptModel { values: silenced.apps.map(function(a) { return a.pkg }) }

    delegate: Item {
      id: entry
      required property string modelData
      readonly property var app: silenced.apps.find(function(a) { return a.pkg === entry.modelData }) || null
      width: silenced.width
      height: line.height

      MenuRow {
        id: line
        x: -silenced.panel.bleed
        width: parent.width + silenced.panel.bleed * 2
        iconColumn: false
        pad: silenced.panel.bleed
        isSwitch: true
        checked: true
        label: entry.app && entry.app.app !== "" ? entry.app.app : entry.modelData
        onClicked: silenced.panel.act(["silence", entry.modelData, "off"])
      }
    }
  }
}
