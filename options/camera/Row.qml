// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// One row of the options menu: opens the camera's browser page.
MenuRow {
  id: row

  property var s: null
  property var act: null
  signal openPage()

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  icon: "\u{F0100}"
  label: strings.t("camera.menu")
  onClicked: row.openPage()
}
