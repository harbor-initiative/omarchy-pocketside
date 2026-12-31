// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Tile {
  id: tile

  property var s: null
  property bool connected: false
  property bool locked: false
  property var act: null
  property real pressedAt: 0
  readonly property var net: s && s.internet ? s.internet : null
  readonly property bool viaPhone: !!net && (net.now === "phone" || net.now === "bluetooth")
  readonly property bool busy: !!net && net.busy !== null && net.busy !== undefined
  readonly property bool auto: busy && net.auto === true

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function amount(n) {
    if (!(n > 0)) return "0 B"
    var units = ["B", "KB", "MB", "GB", "TB"]
    var i = 0, v = n
    while (v >= 1000 && i < units.length - 1) { v /= 1000; i++ }
    var r = i === 0 ? String(Math.round(v)) : String(Math.round(v * 10) / 10)
    return r + " " + units[i]
  }

  on: viaPhone
  accentValue: viaPhone
  icon: viaPhone ? (net.now === "bluetooth" ? "\u{F00AF}" : "\u{F0003}") : "\u{F1511}"
  name: strings.t("internet.tile")
  value: !net ? strings.t("internet.off")
    : busy ? (auto ? strings.t("internet.switching") : strings.t("internet.cancel"))
    : net.now === "bluetooth" ? strings.t("internet.slow")
    : net.now === "phone" ? (net.month_bytes > 0
        ? strings.t("internet.on") + " \u00b7 " + amount(net.month_bytes) : strings.t("internet.on"))
    : strings.t("internet.off")
  tooltipText: strings.t("internet.menu")
  enabled: !auto
  onClicked: {
    if (!enabled || !act) return
    var now = Date.now()
    if (now - pressedAt < 700) return
    pressedAt = now
    act(["internet", busy ? "cancel" : viaPhone ? "wifi" : "phone"], "")
  }
}
