// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The magnifier in "Photos and scans": opens the search line and asks that the photos show the search's own list
// while the line is open. No word is here, and nothing runs by itself.
Act {
  id: head

  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  readonly property bool ready: !!(s && Array.isArray(s.ready) && s.ready.indexOf("search") >= 0)
  readonly property bool shown: !locked && connected && ready
  property string source: s && s.search && s.search.open === true ? "search" : ""

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  iconText: "\u{F0349}"
  tooltipText: strings.t("search.open")
  onClicked: open()

  function open() {
    if (head.act) head.act(["search", "open"])
  }
}
