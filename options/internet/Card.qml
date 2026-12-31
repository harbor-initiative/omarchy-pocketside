// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons

Rectangle {
  id: card

  property int rank: 10
  property var s: null
  property bool locked: false
  readonly property var net: s && s.internet ? s.internet : null
  property bool shown: !locked && !!net && net.now === "none"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  implicitHeight: words.implicitHeight + Style.space(20)
  radius: Style.cornerRadius
  color: Style.normalFill

  Text {
    id: words
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: strings.t("internet.noneCard")
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
}
