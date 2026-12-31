// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The alerts' head button: asks the phone's model about the newest alerts. Shown only while it is ready, this
// computer is unlocked, at least three alerts would be asked and no look is running.
Act {
  id: head

  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  readonly property bool shown: !locked && !!s && !!s.judge && s.judge.can >= 3 && s.judge.state !== "looking"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  kind: "soft"
  text: strings.t("judge.button")
  onClicked: if (head.act) head.act(["judge"])
}
