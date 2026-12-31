// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// Under the tiles: what "What needs me?" is doing or has found, with one button at its end. It is Stop while the
// phone reads, and an x that takes the marks away afterwards; a refusal has none and goes by itself. The marks are a
// guess, and the line says so each time.
Item {
  id: line

  property var s: null
  property bool locked: false
  property var act: null
  readonly property var look: s && s.judge ? s.judge : null
  readonly property string stage: look && !locked ? (look.state || "") : ""
  readonly property bool ends: stage === "looking" || stage === "done"
  readonly property bool shown: stage !== ""

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  width: parent ? parent.width : 0
  implicitHeight: visible ? Math.max(words.implicitHeight + Style.spacing.md, end.visible ? end.height : 0) : 0
  height: implicitHeight

  function n(x) { return Commons.I18n.formatNumber(x || 0, 0) }

  Text {
    id: words
    objectName: "judgeWords"
    anchors.left: parent.left
    anchors.right: end.visible ? end.left : parent.right
    anchors.rightMargin: end.visible ? Style.spacing.controlGap : 0
    anchors.verticalCenter: parent.verticalCenter
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    text: {
      var l = line.look
      if (!l || line.locked) return ""
      if (l.state === "looking")
        return strings.tn(l.n > 15 ? "judge.lookingLong" : "judge.looking", l.n || 0).arg(line.n(l.n))
      if (l.state === "failed") return l.text || ""
      if (!l.marked) return strings.t(l.more ? "judge.noneNewest" : "judge.none").arg(line.n(l.n))
      return strings.t(l.more ? "judge.someNewest" : "judge.some").arg(line.n(l.marked)).arg(line.n(l.n))
    }
    color: Commons.Color.popups.text
    opacity: 0.75
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Act {
    id: end
    objectName: "judgeEnd"
    anchors.right: parent.right
    anchors.rightMargin: -inkRight
    anchors.verticalCenter: parent.verticalCenter
    visible: line.ends
    text: line.stage === "looking" ? strings.t("judge.stop") : ""
    iconText: line.stage === "done" ? "\u{F0156}" : ""
    tooltipText: line.stage === "done" ? strings.t("judge.clear") : ""
    onClicked: if (line.act) line.act(["judge", line.stage === "looking" ? "stop" : "clear"])
  }
}
