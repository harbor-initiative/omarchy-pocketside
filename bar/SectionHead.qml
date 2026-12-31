// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A section's head: its name in small capitals, a number and a short note beside it, and quiet buttons at the end.
Item {
  id: head

  Ink { id: ink }

  property string title: ""
  property string count: ""
  property string note: ""
  default property alias actions: buttons.data

  width: parent ? parent.width : 0
  implicitHeight: Math.max(40, Style.space(40))
  height: implicitHeight

  Row {
    id: words
    anchors.left: parent.left
    anchors.verticalCenter: parent.verticalCenter
    width: Math.max(0, parent.width - buttons.width)
    spacing: Style.spacing.controlGap
    clip: true

    PanelSectionHeader {
      id: name
      text: head.title
      foreground: Commons.Color.popups.text
      color: ink.dim
      font.capitalization: Font.AllUppercase
      anchors.verticalCenter: parent.verticalCenter
    }
    PanelSectionHeader {
      id: number
      visible: head.count !== ""
      text: head.count
      foreground: Commons.Color.popups.text
      color: Commons.Color.popups.text
      anchors.verticalCenter: parent.verticalCenter
    }
    Text {
      visible: head.note !== ""
      anchors.verticalCenter: parent.verticalCenter
      // from the widths before it, not from its own x: written from right to left, x comes from the width
      width: Math.max(0, words.width - name.width - words.spacing - (number.visible ? number.width + words.spacing : 0))
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: head.note
      color: ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
  }

  // The last button's box reaches past the edge, so that the ink of its words ends on the edge.
  Row {
    id: buttons
    anchors.right: parent.right
    anchors.rightMargin: {
      for (var i = children.length - 1; i >= 0; i--)
        if (children[i].visible && children[i].inkRight !== undefined) return -children[i].inkRight
      return 0
    }
    anchors.verticalCenter: parent.verticalCenter
  }
}
