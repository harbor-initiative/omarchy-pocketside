// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// One of the panel's switches: a glyph, its name and how it stands. On is the accent.
Rectangle {
  id: tile

  property string icon: ""
  property string name: ""
  property string value: ""
  property string tooltipText: ""
  property bool on: false
  // It cannot do anything just now (the phone is away): dimmed, and without the accent.
  property bool idle: false
  property bool accentValue: false
  readonly property bool lit: on && !idle
  readonly property bool hot: (mouse.containsMouse || activeFocus) && enabled
  // Up and down leave the row of tiles; left and right walk it.
  readonly property string keyGroup: "tiles"

  signal clicked()
  // In an option's Tile.qml: opens that option's Page.qml.
  signal openPage()
  function click() { if (enabled) clicked() }

  implicitHeight: Math.max(Style.space(56), labels.implicitHeight + Style.space(8))
  height: implicitHeight
  radius: Style.cornerRadius
  // An idle tile has no fill, only its outline: it recedes, and its words can still be read.
  color: lit ? Util.alpha(Commons.Color.accent, hot ? 0.30 : 0.20)
    : hot ? Style.hoverFill : idle ? "transparent" : Style.normalFill
  border.width: activeFocus || idle ? Style.space(1) : 0
  border.color: activeFocus ? Commons.Color.accent : Util.alpha(Commons.Color.popups.text, 0.12)
  activeFocusOnTab: true
  scale: mouse.pressed ? 0.97 : 1

  Behavior on color { ColorAnimation { duration: Style.duration(120) } }
  Behavior on scale {
    NumberAnimation { duration: Style.duration(160); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
  }

  Ink { id: ink }

  Column {
    id: labels
    anchors.centerIn: parent
    width: parent.width - Style.space(8)

    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: tile.icon
      color: tile.idle ? ink.dim : tile.lit ? Commons.Color.accent : Commons.Color.popups.text
      opacity: tile.idle ? 0.5 : 1
      font.family: Style.font.family
      font.pixelSize: Style.font.icon
    }
    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: tile.name
      color: tile.idle ? ink.dim : Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.bodySmall
      font.bold: !tile.idle
    }
    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      elide: Text.ElideRight
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: Math.round(Style.font.caption * 0.85)
      textFormat: Text.PlainText
      text: tile.value
      color: tile.accentValue ? ink.litAccent : tile.lit ? ink.litDim : ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: tile.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
    onClicked: { tile.forceActiveFocus(); tile.click() }
  }

  PanelToolTip {
    visible: tile.tooltipText !== "" && mouse.containsMouse
    text: tile.tooltipText
  }
}
