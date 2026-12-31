// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Safe.js" as Safe

// The one card at the top of the panel, only when something needs saying: what needs the user, a service that is not
// running or no longer answers, a failed command's sentence, why the phone is away, the window's error, a reply field
// that closed by itself. The first of these that holds gives the bar's colour, the glyph and the buttons. A sentence
// that answers a press is not lost behind a higher one: it stands under it.
// On the other pages (What may it do?, the shortcuts) only a failed command's sentence shows.
Rectangle {
  id: card

  required property var panel
  readonly property var s: panel.s
  readonly property var need: panel.onSub ? null : panel.needShown
  readonly property bool down: panel.status === "stopped" || panel.status === "stale"
  readonly property string kind: need !== null ? "needs"
    : down ? "stopped"
    : panel.notice !== "" ? "notice"
    : panel.onSub ? ""
    : whyNot !== "" ? "away"
    : screenError !== "" ? "screen"
    : panel.kept !== "" ? "kept" : ""
  readonly property string whyNot: panel.onSub ? "" : panel.whyNot
  readonly property string screenError: panel.running && !panel.onSub && s.screen.error !== null ? s.screen.error.text : ""
  // the card has the filled button then, and the head's button steps back
  readonly property bool leads: kind === "stopped" || (kind === "needs" && need.action !== null)
  readonly property color tone: kind === "kept" ? Commons.Color.accent : Commons.Color.urgent
  readonly property real textX: Style.space(42)
  readonly property var lines: {
    var out = []
    function add(t) { if (t !== "" && out.indexOf(t) < 0) out.push(t) }
    if (kind === "needs") add(need.text !== "" ? need.text : panel.strings.t("needs.default"))
    if (kind === "stopped") add(panel.strings.t(panel.status === "stale" ? "stale.title" : "stopped.title"))
    add(panel.notice)
    add(whyNot)
    add(screenError)
    add(panel.kept !== "" && !panel.onSub ? panel.strings.t(panel.kept) : "")
    return out
  }

  visible: kind !== ""
  implicitHeight: visible ? column.implicitHeight + Style.space(20) : 0
  height: implicitHeight
  radius: Style.cornerRadius
  color: Style.normalFill

  Rectangle {
    anchors.left: parent.left
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    width: Style.space(3)
    color: card.tone
  }

  Text {
    anchors.left: parent.left
    anchors.top: column.top
    width: Style.space(28)
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    text: card.kind === "away" ? "\u{F0950}" : card.kind === "kept" ? "\u{F02FD}" : "\u{F05D6}"
    color: card.tone
    font.family: Style.font.family
    font.pixelSize: Style.font.icon
  }

  Column {
    id: column
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.leftMargin: card.textX
    anchors.rightMargin: Style.space(10)
    anchors.verticalCenter: parent.verticalCenter
    spacing: Style.spacing.sm

    Repeater {
      model: card.lines
      delegate: Text {
        required property string modelData
        width: column.width
        horizontalAlignment: Text.AlignLeft
        wrapMode: Text.Wrap
        maximumLineCount: 4
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: modelData
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }

    Flow {
      id: buttons
      width: parent.width
      spacing: Style.spacing.controlGap
      topPadding: Style.spacing.xs
      visible: card.kind === "stopped" || (card.kind === "needs" && card.need.action !== null)

      Act {
        visible: card.kind === "needs" && card.need.action !== null
        kind: "filled"
        enabled: !card.panel.locked
        text: !visible ? "" : card.need.label !== "" ? card.need.label : card.panel.needsLabel(card.need.action)
        onClicked: if (!card.panel.locked) card.panel.need(card.need.action)
      }
      Act {
        visible: card.kind === "stopped"
        kind: "filled"
        enabled: !card.panel.locked
        text: card.panel.strings.t("stopped.start")
        onClicked: if (!card.panel.locked) card.panel.act(["start"])
      }
      Act {
        visible: card.kind === "stopped"
        kind: "soft"
        enabled: !card.panel.locked
        text: card.panel.strings.t("menu.log")
        onClicked: if (!card.panel.locked) card.panel.need("log")
      }
    }
  }
}
