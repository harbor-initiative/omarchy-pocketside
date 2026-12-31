// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import "../../bar"

// The smallest option row: one line in the options menu, made of the menu's own row so that it looks like the others.
// The bar sets the width and the properties below (bar/OPTIONS.md); the option sends its commands through `act`
// and nothing else.
MenuRow {
  id: row

  // The state's data, or null when there is none; whether the phone is connected and this computer locked.
  property var s: null
  property bool connected: false
  property bool locked: false
  // act(args, input): runs one pocketside command; `input` is text for its standard input, or "".
  property var act: null

  icon: "\u{F0415}"
  label: "Example"
  pressable: connected
  opacity: connected ? 1 : 0.55
  // its own verb: the first word is one that the option's own part takes
  onClicked: if (row.act) row.act(["template", "hello"], "")
}
