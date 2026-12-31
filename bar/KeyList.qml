// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons

// The keyboard shortcuts page: what each key does with Super and Ctrl held, and the few that go without. They are off
// until "keys" is switched on under "What may it do?"; the list still shows what they are. The head above it leads back.
Column {
  id: page

  required property var panel

  readonly property var chords: [["1", "keys.home"], ["2", "keys.open"], ["3", "keys.all"], ["4", "keys.settings"],
    ["5", "keys.shot"], ["←", "keys.back"], ["→", "keys.last"], ["↓", "keys.shade"], ["↑", "keys.close"]]
  // These work from anywhere, not only in the phone's window. Q opens quick add, where that option is.
  readonly property var anywhere: [["0", "keys.show"], ["J", "keys.page"], ["G", "keys.grab"]]
    .concat(panel.has("add") ? [["Q", "keys.add"]] : [])
  readonly property var others: [["Esc", "keys.back"], ["Super + W", "keys.hide"],
    ["Super + " + panel.strings.t("keys.drag"), "keys.move"]]
  readonly property real keyWidth: Style.space(30)

  component Note: Text {
    width: page.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    topPadding: Style.spacing.sm
    bottomPadding: Style.spacing.sm
    textFormat: Text.PlainText
    color: page.panel.ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  component Line: Item {
    id: line
    required property var modelData
    width: page.width
    height: Math.max(cap.height, words.implicitHeight) + Style.spacing.sm

    Rectangle {
      id: cap
      anchors.left: parent.left
      anchors.verticalCenter: parent.verticalCenter
      width: Math.max(page.keyWidth, key.implicitWidth + Style.space(12))
      height: key.implicitHeight + Style.space(6)
      radius: Style.cornerRadius
      color: Style.normalFill
      Text {
        id: key
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: line.modelData[0]
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        font.bold: true
      }
    }
    Text {
      id: words
      anchors.left: cap.right
      anchors.leftMargin: Style.space(12)
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: page.panel.strings.t(line.modelData[1])
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
  }

  Note { text: page.panel.running ? page.panel.strings.t(page.panel.s.on.keys === true ? "keys.onNote" : "keys.offNote") : "" }
  Note { text: page.panel.strings.t("keys.with") }
  Repeater { model: page.chords; delegate: Line {} }
  Note { text: page.panel.strings.t("keys.anywhere") }
  Repeater { model: page.anywhere; delegate: Line {} }
  Note { text: page.panel.strings.t("keys.without") }
  Repeater { model: page.others; delegate: Line {} }
}
