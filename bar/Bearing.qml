// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick

// How far the ink of a word's last letter (or glyph) stops short of the room the word takes, so that the ink,
// not the box, can be put on an edge. Measured eight times larger: at its own size the figure comes rounded to
// whole pixels.
TextMetrics {
  property string of: ""
  property string family: ""
  property real size: 12
  readonly property real right: Math.max(0, advanceWidth - tightBoundingRect.x - tightBoundingRect.width) / 8

  font.family: family
  font.pixelSize: Math.round(size * 8)
  text: {
    var n = of.length
    var pair = n > 1 && of.charCodeAt(n - 2) >= 0xd800 && of.charCodeAt(n - 2) <= 0xdbff
    return of.slice(pair ? -2 : -1)
  }
}
