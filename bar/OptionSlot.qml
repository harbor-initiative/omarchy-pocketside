// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import "Safe.js" as Safe
import "Parts.js" as Parts

// One place of one option: options/<name>/<place>.qml, loaded only while `wanted`. The loaded part gets the properties
// OPTIONS.md names, and nothing else is set on it. A part that can't be loaded, throws from start() or from a function
// the bar calls, or is higher than its place allows, is taken out and named in the log; the rest stays. A window is
// not shown while this computer is locked.
Item {
  id: slot

  property string name: ""
  property string place: ""
  property string optionsDir: ""
  property bool wanted: false
  property var s: null
  property bool locked: false
  property bool connected: false
  property var act: null
  // The alert or the photo, for the places that get one.
  property var subject: null
  // The width the caller gives the part (0: the part's own), the widest its own may be, and the tallest (0: any).
  property real slotWidth: 0
  property real widest: 0
  property real tallest: 0
  // False where another option's part has the place.
  property bool chosen: true
  readonly property bool isOptionSlot: true

  property bool out: Parts.isTaken(name, place)
  readonly property var part: !out && loader.status === Loader.Ready ? loader.item : null
  readonly property string glyph: place === "Glyph" && part !== null && typeof part.glyph === "string" ? part.glyph : ""
  // a part with nothing to show says `shown: false`; a Glyph with no glyph has nothing either
  readonly property bool shown: part !== null && part.shown !== false && (place !== "Glyph" || glyph !== "")
  readonly property int rank: part !== null && typeof part.rank === "number" ? part.rank : 0
  // a Glyph is words for the bar item to draw, and a Window has a window of its own
  readonly property bool inPlace: place !== "Glyph" && place !== "Window"
  readonly property bool drawn: inPlace && shown && chosen && part instanceof Item

  visible: drawn
  width: !drawn ? 0 : slotWidth > 0 ? slotWidth : widest > 0 ? Math.min(part.implicitWidth, widest) : part.implicitWidth
  height: drawn ? loader.height : 0
  implicitWidth: width
  implicitHeight: height
  clip: widest > 0

  function take(why) {
    if (out) return
    Parts.take(name, place, why)
    out = true
  }

  // A function of the part, called so that a throw in it is seen. Its answer is given back.
  function call(fn, arg) {
    if (part === null || typeof part[fn] !== "function") return undefined
    try { return part[fn](arg) } catch (e) { take(fn + "() threw " + e); return undefined }
  }

  // A Window part may ask for its panel actions; a Line or PhotosHead part may ask for the keyboard on the photos.
  signal toPanel(string what, var args, string input)
  signal toPictures()

  readonly property real tall: inPlace && part instanceof Item ? Math.max(part.implicitHeight, part.height) : 0
  onTallChanged: Qt.callLater(measure)
  function measure() {
    if (tallest > 0 && tall > tallest + 0.5)
      take("it is " + Math.round(tall) + " high, and its place allows " + Math.round(tallest))
  }

  // the bar item has room for one short line
  onGlyphChanged: if (/[\r\n]/.test(glyph) || glyph.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, "_").length > 8)
    Qt.callLater(take, "its glyph is longer than 8 characters or has a second line")

  readonly property var window: place === "Window" && part !== null && typeof part.visible === "boolean" ? part : null
  Binding { target: slot.window; property: "visible"; value: false; when: slot.locked && slot.window !== null }
  Connections {
    target: slot.window
    ignoreUnknownSignals: true
    function onVisibleChanged() { if (slot.locked && slot.window.visible) slot.window.visible = false }
  }

  function fill(it) {
    if (inPlace && !(it instanceof Item)) return take("it is not an Item")
    if (place === "Window" && typeof it.visible !== "boolean") return take("it is no window")
    // Properties a part does not declare are not set: a part may be simpler than the interface.
    if ("s" in it) it.s = Qt.binding(function() { return slot.s })
    if ("locked" in it) it.locked = Qt.binding(function() { return slot.locked })
    if ("connected" in it) it.connected = Qt.binding(function() { return slot.connected })
    if ("act" in it) it.act = Qt.binding(function() { return slot.act })
    if ("item" in it) it.item = Qt.binding(function() { return slot.subject })
    // Connected before start(), so a signal sent from start() is heard too.
    if (it.toPanel !== undefined && typeof it.toPanel.connect === "function")
      it.toPanel.connect(function(what, args, input) {
        if (slot.place === "Window") slot.toPanel(what, args, input === undefined ? "" : String(input))
      })
    if (it.toPictures !== undefined && typeof it.toPictures.connect === "function")
      it.toPictures.connect(function() {
        if (slot.place === "PhotosHead" || slot.place === "Line") slot.toPictures()
      })
    call("start")
  }

  Loader {
    id: loader
    active: slot.wanted && !slot.out && Safe.nameOk(slot.name) && Safe.PLACES.indexOf(slot.place) >= 0
    source: active ? Util.fileUrl(slot.optionsDir + "/" + slot.name + "/" + slot.place + ".qml") : ""
    width: slot.slotWidth > 0 ? slot.slotWidth : slot.width
    onStatusChanged: if (status === Loader.Error) slot.take("it can't be loaded")
    onLoaded: slot.fill(item)
  }
}
