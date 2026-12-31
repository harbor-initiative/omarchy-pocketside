// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick

// One option's part in the panel, as the delegate of a Repeater over the options that have this place. While this
// computer is locked the panel's places are empty.
OptionSlot {
  required property var panel
  required property string modelData

  name: modelData
  optionsDir: panel.optionsDir
  wanted: panel.running && !panel.locked
  s: panel.s
  locked: panel.locked
  connected: panel.connected
  act: panel.act
  onToPictures: panel.toPictures()
}
