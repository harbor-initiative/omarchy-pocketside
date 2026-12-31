// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A reply whose alert has gone: what was typed stays, to be read and copied, under no other alert.
Column {
  id: lostItem

  required property string modelData
  required property var panel
  readonly property var draft: panel.memory.drafts[modelData] || null
  // confirmed, but the alert left before a row could show it
  readonly property bool delivered: !!draft && !!draft.sent && draft.sent === draft.text
    && draft.run === panel.s.run && (panel.s.replied[modelData] || 0) > draft.base

  spacing: Style.spacing.xs
  bottomPadding: Style.spacing.md

  Item {
    width: parent.width
    height: Math.max(sentence.implicitHeight, done.height)

    Text {
      id: sentence
      anchors.left: parent.left
      anchors.right: done.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: lostItem.delivered ? lostItem.panel.strings.t("reply.sentGone")
        : lostItem.draft && lostItem.draft.sent === lostItem.draft.text
        ? lostItem.panel.strings.t("reply.lostSent") : lostItem.panel.strings.t("reply.lost")
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Act {
      id: done
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      kind: "soft"
      text: lostItem.delivered ? lostItem.panel.strings.t("reply.ok") : lostItem.panel.strings.t("reply.discard")
      onClicked: {
        var panel = lostItem.panel
        delete panel.memory.drafts[lostItem.modelData]
        panel.replyId = ""; panel.editing = false; panel.discarded++
      }
    }
  }
  TextField {
    readonly property string replyOf: lostItem.modelData
    // it goes by itself (the alert came back, the state is old, the computer locked) under the keyboard
    function gone() { if (lostItem.panel.typingId === replyOf) lostItem.panel.park(replyOf) }
    onVisibleChanged: if (!visible) gone()
    visible: !lostItem.delivered
    width: parent.width
    foreground: Commons.Color.popups.text
    readOnly: true                      // there to be read and copied
    text: lostItem.draft ? lostItem.draft.text : ""
    onActiveFocusChanged: lostItem.panel.editing = activeFocus
    Component.onDestruction: {
      if (activeFocus) lostItem.panel.editing = false
      gone()
    }
  }
}
