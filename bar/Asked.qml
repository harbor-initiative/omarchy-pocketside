// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons

// What the phone shared and that waits for the user: a file (save it or say no), text (copy it or say no), a link
// (open it, copy it, or say no). Nothing here is written or opened before the click. Hidden while the computer is locked.
Column {
  id: asked

  required property var panel
  readonly property var list: panel.onMain && !panel.locked ? panel.s.ask : []
  readonly property bool shown: list.length > 0

  visible: shown
  spacing: Style.spacing.xs

  SectionHead {
    title: asked.panel.strings.t("ask.title")
    count: Commons.I18n.formatNumber(asked.list.length, 0)
  }

  Repeater {
    model: ScriptModel { values: asked.list.map(function(a) { return a.n }) }
    delegate: Column {
      id: entry
      required property int modelData
      readonly property var one: asked.list.find(function(a) { return a.n === entry.modelData })
        || ({ kind: "", name: "" })
      width: asked.width
      spacing: Style.spacing.xs
      bottomPadding: Style.spacing.md

      Text {
        width: parent.width
        horizontalAlignment: Text.AlignLeft
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: entry.one.kind === "file" ? asked.panel.strings.t("ask.file").arg(entry.one.name) : entry.one.name
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Flow {
        width: parent.width
        spacing: Style.spacing.controlGap

        Act {
          visible: entry.one.kind === "file"
          kind: "filled"
          text: asked.panel.strings.t("ask.save")
          onClicked: asked.panel.act(["ask", "yes", String(entry.modelData)])
        }
        Act {
          visible: entry.one.kind === "link"
          kind: "filled"
          text: asked.panel.strings.t("ask.open")
          onClicked: asked.panel.act(["ask", "open", String(entry.modelData)])
        }
        Act {
          visible: entry.one.kind !== "file"
          kind: entry.one.kind === "text" ? "filled" : "soft"
          text: asked.panel.strings.t("ask.copy")
          onClicked: asked.panel.act(["ask", "copy", String(entry.modelData)])
        }
        Act {
          kind: "soft"
          text: asked.panel.strings.t("ask.no")
          onClicked: asked.panel.act(["ask", "no", String(entry.modelData)])
        }
      }
    }
  }
}
