// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// One row of the options menu, and of the silenced apps: a glyph in a column of its own, the words, and a switch
// or small buttons at the end. At least 40 high. The words are plain text.
Rectangle {
  id: row

  Ink { id: ink }

  property string icon: ""
  property bool iconColumn: true
  property string label: ""
  property string detail: ""
  property bool isSwitch: false
  property bool checked: false
  // a row that only holds buttons of its own is not pressed as a whole
  property bool pressable: true
  property real pad: Style.space(10)
  readonly property real textX: iconColumn ? pad + Style.space(32) : pad
  readonly property bool hot: pressable && (mouse.containsMouse || activeFocus)
  default property alias trailing: extra.data

  signal clicked()
  function click() { if (pressable) clicked() }

  implicitHeight: Math.max(Math.max(40, Style.space(40)), words.implicitHeight + Style.space(10))
  height: implicitHeight
  radius: Style.cornerRadius
  color: hot ? Style.hoverFill : "transparent"
  border.width: activeFocus ? Style.space(1) : 0
  border.color: Style.hoverBorderColor
  activeFocusOnTab: pressable

  MouseArea {
    id: mouse
    anchors.fill: parent
    enabled: row.pressable
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: row.click()
  }

  Text {
    visible: row.iconColumn
    anchors.left: parent.left
    anchors.leftMargin: row.pad
    anchors.verticalCenter: parent.verticalCenter
    width: Style.space(22)
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    text: row.icon
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.icon
  }

  Column {
    id: words
    anchors.left: parent.left
    anchors.leftMargin: row.textX
    anchors.right: end.left
    anchors.rightMargin: Style.spacing.sm
    anchors.verticalCenter: parent.verticalCenter
    spacing: Style.spacing.xxs

    Text {
      width: parent.width
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: row.label
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Text {
      width: parent.width
      visible: row.detail !== ""
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: row.detail
      color: ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
  }

  Row {
    id: end
    anchors.right: parent.right
    anchors.rightMargin: row.pad
    anchors.verticalCenter: parent.verticalCenter

    ToggleSwitch {
      visible: row.isSwitch
      anchors.verticalCenter: parent.verticalCenter
      checked: row.checked
      interactive: false
      cursorRing: false
      foreground: Commons.Color.popups.text
    }
    Row { id: extra; anchors.verticalCenter: parent.verticalCenter }
  }
}
