// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

MenuRow {
  id: row

  property var s: null
  property bool locked: false
  property var act: null
  readonly property var net: s && s.internet ? s.internet : null
  readonly property bool busy: !!net && net.busy !== null && net.busy !== undefined
  readonly property bool viaPhone: !!net && (net.now === "phone" || net.now === "bluetooth")

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function amount(n) {
    if (!(n > 0)) return "0 B"
    var units = ["B", "KB", "MB", "GB", "TB"]
    var i = 0, v = n
    while (v >= 1000 && i < units.length - 1) { v /= 1000; i++ }
    var r = i === 0 ? String(Math.round(v)) : String(Math.round(v * 10) / 10)
    return r + " " + units[i]
  }

  icon: viaPhone ? "\u{F0003}" : "\u{F1511}"
  label: strings.t("internet.menu")
  detail: !net ? strings.t("internet.off")
    : busy ? (net.auto === true ? strings.t("internet.auto")
        : net.busy === "returning" ? strings.t("internet.returning") : strings.t("internet.connecting"))
    : net.error ? (net.error.text ? net.error.text : strings.t("internet.error"))
    : net.now === "phone" ? (net.month_bytes > 0 ? strings.t("internet.month").arg(amount(net.month_bytes))
        : strings.t("internet.on"))
    : net.now === "bluetooth" ? strings.t("internet.slow")
    : strings.t("internet.off")
  visible: !locked
  onClicked: if (!locked && act) act(["internet", viaPhone ? "wifi" : "phone"], "")
}
