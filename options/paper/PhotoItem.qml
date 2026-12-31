// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The page mark in a photo's upper corner: a number once the photo is chosen for a PDF, else a plus. While a choice
// goes on a press on the photo adds or takes it; while it is empty a press on the mark starts one.
Rectangle {
  id: mark

  property var item: null
  property var s: null
  property var act: null
  readonly property var pick: s && s.paper && s.paper.pick ? s.paper.pick : []
  readonly property bool picking: pick.length > 0
  readonly property int page: item && item.id ? pick.indexOf(item.id) + 1 : 0
  readonly property bool shown: !!(s && s.paper && item && item.kind === "image" && s.paper.step === null)
  readonly property string tooltipText: strings.t(page > 0 ? "paper.remove" : "paper.add")

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  implicitWidth: Style.space(24)
  implicitHeight: Style.space(24)
  radius: width / 2
  color: page > 0 ? Commons.Color.accent
    : Util.alpha(Commons.Color.popups.background, hover.containsMouse ? 0.95 : 0.8)
  border.width: page > 0 ? 0 : Style.space(1)
  border.color: Commons.Color.popups.text

  function press() {
    if (mark.act && mark.item && mark.item.id) mark.act(["paper", "pick", mark.item.id])
  }
  function click() { press() }

  Text {
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: mark.page > 0 ? Commons.I18n.formatNumber(mark.page, 0) : "+"
    color: mark.page > 0 ? Commons.Color.popups.background : Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
  }
  MouseArea {
    id: hover
    anchors.fill: parent
    visible: mark.shown
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    property string tooltipText: mark.tooltipText
    onClicked: mark.press()
  }
  PanelToolTip {
    visible: hover.containsMouse
    text: mark.tooltipText
  }
}
