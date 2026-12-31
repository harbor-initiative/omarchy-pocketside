// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons

// A file on its way: its name, how far it is, a way to stop it, and a thin bar in the accent.
Column {
  id: transfer

  required property var panel
  readonly property var t: panel.onMain ? panel.s.transfer : null
  readonly property real share: t !== null && t.total > 0 ? Math.max(0, Math.min(1, t.done / t.total)) : 0

  visible: t !== null
  spacing: Style.spacing.xs

  Item {
    width: parent.width
    height: cancel.height

    Text {
      anchors.left: parent.left
      anchors.right: percent.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideMiddle
      textFormat: Text.PlainText
      // no file's name while this computer is locked
      text: {
        if (transfer.t === null) return ""
        var from = transfer.t.direction === "from_phone"
        if (transfer.panel.locked || transfer.t.name === "")
          return transfer.panel.strings.t(from ? "transfer.fromNoName" : "transfer.toNoName")
        return transfer.panel.strings.t(from ? "transfer.from" : "transfer.to").arg(transfer.t.name)
      }
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Text {
      id: percent
      anchors.right: cancel.left
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: transfer.t !== null && transfer.t.total > 0
        ? Commons.I18n.formatNumber(Math.round(transfer.share * 100), 0) + " %" : ""
      color: transfer.panel.ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
    Act {
      id: cancel
      anchors.right: parent.right
      anchors.rightMargin: -inkRight
      anchors.verticalCenter: parent.verticalCenter
      text: transfer.panel.strings.t("transfer.cancel")
      onClicked: transfer.panel.act(["cancel"])
    }
  }

  Rectangle {
    width: parent.width
    height: Style.space(3)
    color: Util.alpha(Commons.Color.popups.text, 0.12)
    Rectangle {
      anchors.left: parent.left
      width: parent.width * transfer.share
      height: parent.height
      color: Commons.Color.accent
    }
  }
}
