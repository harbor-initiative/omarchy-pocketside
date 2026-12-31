// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The quick add row in the options menu: opens the card with an empty line.
MenuRow {
  id: row

  property var s: null
  property bool connected: false
  property bool locked: false
  property var act: null

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  icon: "\u{F0415}"
  label: strings.t("add.name")
  pressable: connected
  opacity: connected ? 1 : 0.55
  onClicked: if (row.act && row.connected) row.act(["add", "open"], "")
}
