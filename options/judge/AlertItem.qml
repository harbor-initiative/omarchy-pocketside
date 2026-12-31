// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The alert row's mark: a dot before the title when the alert may need the person. No button; an unmarked row adds
// neither a word for screen readers nor any width.
Act {
  id: marker

  property var item: null
  property var act: null
  readonly property bool shown: false
  property Component mark: markDot
  readonly property string markWord: item && item.mark ? "May need you" : ""

  visible: false
  text: ""
  kind: "soft"

  Component {
    id: markDot
    Rectangle {
      implicitWidth: marker.item && marker.item.mark ? Style.space(8) : 0
      implicitHeight: marker.item && marker.item.mark ? Style.space(8) : 0
      radius: width / 2
      visible: !!(marker.item && marker.item.mark)
      color: Commons.Color.accent
    }
  }
}
