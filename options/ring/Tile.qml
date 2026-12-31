// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Tile {
  id: tile

  property var s: null
  property var act: null
  readonly property bool ringing: !!(s && s.ring && s.ring.ringing === true)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  on: ringing
  accentValue: ringing
  icon: ringing ? "\u{F009E}" : "\u{F009A}"
  name: strings.t("ring.tile")
  value: strings.t(ringing ? "ring.stop" : "ring.find")
  tooltipText: strings.t(ringing ? "ring.stopRing" : "ring.menu")
  onClicked: if (tile.act) tile.act(["ring", tile.ringing ? "off" : "on"], "")
}
