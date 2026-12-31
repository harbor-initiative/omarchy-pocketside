// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The alert row's button: opens the alert's app in a window of its own here. A login code has none.
Act {
  id: button

  property var item: null
  property var act: null
  readonly property bool shown: !!(item && item.open === true && item.code !== true)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  kind: "soft"
  text: strings.t("apps.open")
  onClicked: if (button.act && button.item) {
    button.act(["app", "open", button.item.id, button.item.seen || "-"], "")
  }
}
