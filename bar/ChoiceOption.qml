// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons

// One option on the "What may it do?" page: its title and one sentence from its option.json, its switch, and the
// reason it cannot be used here (this phone or computer, or it failed to load), greyed. A switch that is on can
// always be turned off.
Column {
  id: choice

  required property var panel
  property string name: ""
  property bool on: false
  property bool broken: false
  property bool impossible: false

  readonly property var info: {
    try {
      var o = JSON.parse(probe.text)
      return o !== null && typeof o === "object" ? o : null
    } catch (e) {
      return null
    }
  }
  readonly property string reason: impossible ? panel.strings.t("option.impossible")
    : broken ? panel.strings.t("option.broken") : ""
  readonly property bool greyed: reason !== ""

  WatchedFile {
    id: probe
    path: choice.panel.optionsDir + "/" + choice.name + "/option.json"
  }

  visible: info !== null

  Item {
    width: parent.width
    height: row.height

    MenuRow {
      id: row
      x: -choice.panel.bleed
      width: parent.width + choice.panel.bleed * 2
      pad: choice.panel.bleed
      iconColumn: false
      isSwitch: true
      checked: choice.on
      pressable: !choice.greyed || choice.on
      opacity: pressable ? 1 : 0.55
      label: choice.info !== null ? String(choice.info.title || choice.name) : choice.name
      detail: choice.info !== null ? String(choice.info.says || "") : ""
      onClicked: choice.panel.act(["option", choice.name, choice.on ? "off" : "on"])
    }
  }

  Text {
    visible: choice.greyed
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    bottomPadding: Style.spacing.sm
    textFormat: Text.PlainText
    text: choice.reason
    color: choice.panel.ink.urgent
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
  }
}
