// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQml
import qs.Commons
import qs.Commons as Commons

QtObject {
  id: mark

  property int rank: 10
  property var s: null
  property bool locked: false
  readonly property var net: s && s.internet ? s.internet : null
  readonly property bool hot: !!net && (net.now === "phone" || net.now === "bluetooth")
  property var strings: Commons.Translations { directory: Qt.resolvedUrl("i18n") }
  property string glyph: hot ? "\u{F0003}" : ""
  property string word: hot ? strings.t("internet.tile") : ""
}
