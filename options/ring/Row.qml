// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

MenuRow {
  id: row

  property var s: null
  property var act: null
  readonly property bool ringing: !!(s && s.ring && s.ring.ringing === true)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  icon: ringing ? "\u{F009F}" : "\u{F009A}"
  label: strings.t(ringing ? "ring.stopRing" : "ring.menu")
  onClicked: if (row.act) row.act(["ring", row.ringing ? "off" : "on"], "")
}
