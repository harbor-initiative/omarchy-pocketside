// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The panel's card for the call that rings or is active on the phone. Only the buttons act; the card itself has no
// press. While the computer is locked it shows one word and no name, number or button.
Rectangle {
  id: card

  property int rank: 50
  property var s: null
  property bool locked: false
  property var act: null
  property string picked: ""
  readonly property var call: s !== null && s !== undefined && s.ready
    && s.ready.indexOf("calls") >= 0 && s.calls !== null && s.calls !== undefined ? s.calls : null
  property bool shown: call !== null
  readonly property bool ringing: call !== null && call.state === "ringing"
  readonly property bool active: call !== null && call.state === "active"
  readonly property bool second: call !== null && call.second === true
  readonly property string name: call === null ? "" : call.name !== "" ? call.name : strings.t("calls.unknown")
  readonly property bool otherNumber: call !== null && !locked && call.number !== ""
    && call.number !== call.name
  readonly property bool pickedUp: ringing && (picked === call.id || call.answered_on_phone === true)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  implicitHeight: shown ? column.implicitHeight + Style.space(20) : 0
  height: implicitHeight
  radius: Style.cornerRadius
  color: Style.normalFill

  Rectangle {
    anchors.left: parent.left
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    width: Style.space(3)
    color: Commons.Color.accent
  }

  Text {
    anchors.left: parent.left
    anchors.top: column.top
    width: Style.space(28)
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    text: "\u{F03F6}"
    color: Commons.Color.accent
    font.family: Style.font.family
    font.pixelSize: Style.font.iconLarge
  }

  Column {
    id: column
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.leftMargin: Style.space(42)
    anchors.rightMargin: Style.space(10)
    anchors.verticalCenter: parent.verticalCenter
    spacing: Style.spacing.sm

    Text {
      visible: !card.locked
      width: parent.width
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: card.active ? strings.t("calls.onCall")
        : card.second ? strings.t("calls.second")
        : strings.t("calls.incoming")
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
      font.bold: true
      font.letterSpacing: 1.2
      font.capitalization: Font.AllUppercase
      opacity: 0.7
    }
    Text {
      width: parent.width
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: card.locked ? strings.t("calls.hidden") : card.name
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.title
      font.bold: true
    }
    Text {
      visible: card.otherNumber
      width: parent.width
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: card.call === null ? "" : card.call.number
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Text {
      visible: card.pickedUp && !card.locked
      width: parent.width
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      maximumLineCount: 2
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: strings.t("calls.pickUp")
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }

    Flow {
      id: buttons
      width: parent.width
      spacing: Style.spacing.controlGap
      topPadding: Style.spacing.xs
      visible: !card.locked && card.call !== null

      Act {
        kind: card.ringing ? "filled" : "soft"
        text: strings.t("calls.open")
        onClicked: if (card.act) card.act(["call", card.call.id, "show"])
      }
      Act {
        visible: card.ringing
        kind: "soft"
        text: strings.t("calls.answerPhone")
        onClicked: {
          card.picked = card.call.id
          if (card.act) card.act(["call", card.call.id, "answer-phone"])
        }
      }
      Act {
        visible: card.ringing
        kind: "soft"
        tone: Commons.Color.urgent
        text: strings.t("calls.decline")
        onClicked: if (card.act) card.act(["call", card.call.id, "decline"])
      }
      Act {
        visible: card.active
        kind: "soft"
        tone: Commons.Color.urgent
        text: strings.t("calls.hangup")
        onClicked: if (card.act) card.act(["call", card.call.id, "hangup"])
      }
    }
  }
}
