// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// One button of the panel, on the kit's Button. "quiet": words or a glyph, a fill only when pointed at or
// reached by the keyboard. "soft": always a soft fill. "filled": the accent, for the one main action of an area.
// At least 40 high.
Button {
  id: act

  property string kind: "quiet"
  property color tone: Commons.Color.popups.text
  // How far the last letter's (or glyph's) ink stops short of the right edge of a button at its own width: so
  // much the box may reach past an edge, for the ink to end on it.
  readonly property real inkRight: horizontalPadding + (_reservedBorderLeft + _reservedBorderRight) / 2
    + (Math.ceil(implicitWidth) - implicitWidth) / 2
    + ends.right

  foreground: kind === "filled" ? Commons.Color.popups.background : tone
  accent: foreground
  background: kind === "soft" ? Style.normalFill : "transparent"
  focusable: true
  // a held Enter or Space presses once
  Keys.forwardTo: [repeats]
  Item {
    id: repeats
    Keys.onPressed: function(event) { event.accepted = event.isAutoRepeat }
  }
  horizontalPadding: Style.space(10)
  width: Math.ceil(implicitWidth)        // a part of a pixel would reach past the edge it is anchored to
  height: Math.max(implicitHeight, Math.max(40, Style.space(40)))
  opacity: enabled ? 1 : 0.45

  Bearing {
    id: ends
    family: act.fontFamily
    size: act.text !== "" ? act.fontSize : act.iconSize
    of: act.text !== "" ? act.text : act.iconText
  }

  // Behind the button's own fill, so that pointing at it still shows.
  Rectangle {
    z: -1
    visible: act.kind === "filled"
    anchors.fill: parent
    radius: act.radius
    color: ink.filled
  }
  Ink { id: ink }
  // The keyboard's place must show on the accent too.
  Rectangle {
    visible: act.kind === "filled" && act.activeFocus
    anchors.fill: parent
    anchors.margins: -Style.space(3)
    radius: act.radius
    color: "transparent"
    border.width: Style.space(1)
    border.color: Commons.Color.accent
  }
}
