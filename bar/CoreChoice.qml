// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick

// One of the eight core switches on the "What may it do?" page: its title, one sentence, and its switch, in the
// menu's row. A switch of the core takes effect at once.
Item {
  id: choice

  required property var panel
  property string name: ""
  property bool on: false

  height: row.height

  MenuRow {
    id: row
    x: -choice.panel.bleed
    width: parent.width + choice.panel.bleed * 2
    pad: choice.panel.bleed
    iconColumn: false
    isSwitch: true
    checked: choice.on
    label: choice.panel.strings.t("switch." + choice.name + ".title")
    detail: choice.panel.strings.t("switch." + choice.name + ".says")
    onClicked: choice.panel.act(["option", choice.name, choice.on ? "off" : "on"])
  }
}
