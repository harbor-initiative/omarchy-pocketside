// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons as Commons
import "../../bar/Safe.js" as Safe

// The bar's call sign and the caller's short name while a call rings or is active. While the computer is locked
// only the sign stands. No timer.
Item {
  id: glyph

  property int rank: 50
  property var s: null
  property bool locked: false
  readonly property var call: s !== null && s !== undefined && s.ready
    && s.ready.indexOf("calls") >= 0 && s.calls !== null && s.calls !== undefined ? s.calls : null
  readonly property string sign: "\u{F03F6}"
  readonly property string caller: call === null ? "" : shortName(call.name)

  // The caller's short name: Safe.short when the bar has it, otherwise the same cut to 6 characters (the place
  // allows 8 characters with the sign and the space).
  function shortName(text) {
    if (typeof Safe.short === "function") return Safe.short(text, 6)
    var t = Safe.str(text)
    if (t.length <= 6) return t
    var cut = t.slice(0, 5)
    var last = cut.charCodeAt(cut.length - 1)
    if (last >= 0xd800 && last <= 0xdbff) cut = cut.slice(0, -1)
    else if (t.charAt(cut.length) !== " " && cut.lastIndexOf(" ") > 3) cut = cut.slice(0, cut.lastIndexOf(" "))
    return cut.replace(/\s+$/, "") + "\u2026"
  }
  property bool shown: call !== null
  property string glyph: call === null ? ""
    : locked ? sign
    : sign + " " + (caller !== "" ? caller : strings.t("calls.short"))
  property string word: call === null ? "" : locked ? strings.t("calls.hidden")
    : (caller !== "" ? caller : strings.t("calls.short"))

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  implicitWidth: 0
  implicitHeight: 0
}
