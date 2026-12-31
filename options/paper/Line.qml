// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The line under the tiles for a PDF: how many pages are chosen, Make PDF, and an x that lets the choice go. While
// the service makes the PDF, what it is doing, and the x is Stop. The service holds the choice, here shown as state.
Column {
  id: line

  property var s: null
  property var act: null
  property bool locked: false
  readonly property var paper: s && s.paper ? s.paper : null
  readonly property bool busy: !!(paper && paper.step !== null)
  readonly property int count: paper && paper.pick ? paper.pick.length : 0
  readonly property bool shown: !locked && !!(paper && (busy || count > 0))

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function fmt(n) { return Commons.I18n.formatNumber(n, 0) }

  visible: shown
  width: parent ? parent.width : 0
  topPadding: Style.spacing.controlGap

  Item {
    width: parent.width
    height: Math.max(words.implicitHeight, clear.height)

    Text {
      id: words
      anchors.left: parent.left
      anchors.right: make.visible ? make.left : clear.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: line.busy
        ? strings.t(line.paper.step === "getting" ? "paper.getting" : "paper.reading")
          .arg(line.fmt(line.paper.page)).arg(line.fmt(line.paper.of))
        : strings.tn("paper.pages", line.count).arg(line.fmt(line.count))
      opacity: line.busy ? 0.6 : 1
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Act {
      id: make
      visible: !line.busy
      anchors.right: clear.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      kind: "filled"
      text: strings.t("paper.make")
      onClicked: if (line.act) line.act(["paper", "make"])
    }
    Act {
      id: clear
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      iconText: "\u{F0156}"
      tooltipText: line.busy ? strings.t("paper.stop") : strings.t("paper.clear")
      onClicked: if (line.act) line.act(line.busy ? ["paper", "cancel"] : ["paper", "clear"])
    }
  }
}
