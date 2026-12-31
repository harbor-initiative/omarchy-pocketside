// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Safe.js" as Safe

// The panel's colours for text that is not the plain text colour, worked out from the theme so that each can be
// read (at least 4.5 to 1) on the strongest fill it stands on: a pointed-at row, a card, a tile that is on.
QtObject {
  id: ink

  readonly property real least: 4.6      // a little over 4.5, for rounding on screen
  readonly property color base: Commons.Color.popups.background
  readonly property color text: Commons.Color.popups.text

  // What a see-through fill looks like on the popup.
  function over(fill) { return Safe.mix(fill, ink.base, fill.a) }
  function solid(c) { return Qt.rgba(c.r, c.g, c.b, 1) }

  // under rows, cards and plain tiles
  readonly property var ground: over(Style.hoverFillFor(ink.text, Commons.Color.accent))
  // under a tile that is on, pointed at
  readonly property var lit: over(Util.alpha(Commons.Color.accent, 0.30))

  readonly property color dim: solid(Safe.faded(ink.text, ink.ground, ink.least))
  readonly property color litDim: solid(Safe.faded(ink.text, ink.lit, ink.least))
  readonly property color accent: solid(Safe.readable(Commons.Color.accent, ink.ground, ink.least))
  readonly property color litAccent: solid(Safe.readable(Commons.Color.accent, ink.lit, ink.least))
  readonly property color urgent: solid(Safe.readable(Commons.Color.urgent, ink.ground, ink.least))
  // the one filled button: the accent, moved until the popup's colour can be read on it
  readonly property color filled: solid(Safe.readable(Commons.Color.accent, ink.base, ink.least))
  // the kit's head: the title's colour, and its small capitals darkened from it
  readonly property color head: solid(Safe.headColor(ink.text, ink.over(Qt.rgba(0, 0, 0, 0)), ink.least))
}
