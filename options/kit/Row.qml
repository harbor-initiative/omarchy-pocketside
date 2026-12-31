// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The row of the testing kit in the options menu: opens the page, and says how many pages are on the phone.
MenuRow {
  id: row

  property var s: null
  property bool connected: false
  property bool locked: false
  property var act: null
  readonly property var kit: s && s.kit ? s.kit : null
  readonly property int pages: kit && kit.doors ? kit.doors.length : 0

  signal openPage()

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  icon: "\u{F0668}"
  label: strings.t("kit.menu")
  detail: pages > 0 ? strings.tn("kit.pages", pages).arg(Commons.I18n.formatNumber(pages, 0)) : ""
  onClicked: row.openPage()
}
