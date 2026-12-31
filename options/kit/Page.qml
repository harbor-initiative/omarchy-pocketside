// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "../../bar"

// The page "Testing..." of the options menu, in the panel's place. Three blocks: the phone's doors (what is open
// here, and a field for another port), how the phone looks (Dark, Big text in apps, Back to how it was) and the
// apps installed this way with their logs. A command goes out as `act`; the state changes while the page is open,
// and a door's sentence stands for six seconds or until the next key on the page.
Column {
  id: page
  property var s: null
  property var act: null
  property bool connected: false
  property bool locked: false
  readonly property string title: strings.t("kit.title")
  // The field has the keys: the panel gives every key to the page (PanelKeyCatcher.blocked).
  readonly property bool typing: field.activeFocus

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  function tr(key) { return strings.t(key) }

  readonly property bool hasKit: s !== null && s.kit !== null && s.ready.indexOf("kit") >= 0
  readonly property bool hasDoors: hasKit
  readonly property var kit: hasKit ? s.kit : null
  readonly property var look: hasKit ? s.kit.look : null
  readonly property bool hasLook: look !== null

  // The rows are rebuilt only when a port or an app comes or goes, so a row keeps the keyboard while the rest change.
  readonly property string portsText: JSON.stringify(hasKit && s.kit.doors ? s.kit.doors.map(function(d) { return d.port }) : [])
  readonly property var ports: JSON.parse(portsText)
  readonly property string appsText: JSON.stringify(hasKit && s.kit.apps ? s.kit.apps.map(function(a) { return a.package }) : [])
  readonly property var packages: JSON.parse(appsText)
  readonly property bool installing: hasKit && s.kit.busy === "installing"

  function nameOf(pkg) {
    if (hasKit && s.kit.apps) for (var i = 0; i < s.kit.apps.length; i++)
      if (s.kit.apps[i].package === pkg) return s.kit.apps[i].name
    return pkg
  }

  // Dark, or Light when the phone was dark before we changed it: the switch names the state it turns to, and is on
  // while that state holds. `darkArg` is the command's word for a new position of the switch.
  readonly property bool lightNamed: look !== null && look.base === "dark"
  readonly property bool darkOn: look !== null && (lightNamed ? !look.dark : look.dark)
  function darkArg(on) { return on !== lightNamed ? "on" : "off" }

  function clock(sec) {
    var locale = Qt.locale(Commons.I18n.formatLocale)
    return locale.toString(new Date(sec * 1000), locale.timeFormat(Locale.ShortFormat))
  }
  readonly property string heldUntil: look !== null && look.until !== null ? strings.t("kit.until").arg(clock(look.until)) : ""

  // The sentence a door gave: shown for six seconds when its number is new since the page opened, and gone at the next
  // key. The timer exists only while the page does, and runs only while a sentence is up.
  property var said: null
  property bool rangeNote: false
  property bool loaded: false
  property int openedN: 0
  property int shownN: 0
  readonly property var sayNow: kit !== null ? kit.said : null
  onSayNowChanged: {
    if (!loaded || sayNow === null || sayNow.n === openedN || sayNow.n === shownN) return
    shownN = sayNow.n
    said = sayNow
    hideTimer.restart()
  }
  Timer { id: hideTimer; interval: 6000; repeat: false; onTriggered: page.said = null }

  // Any key on the page: the sentence and the range note go.
  function keyed() { said = null; rangeNote = false; hideTimer.stop() }
  Keys.onPressed: function(event) { page.keyed(); event.accepted = false }

  // Enter in the field: a port from 1024 to 65535 is opened here and the field clears; any other number says so.
  function addPort() {
    if (field.text === "") return
    var n = parseInt(field.text, 10)
    if (n < 1024 || n > 65535) { rangeNote = true; return }
    field.text = ""
    if (page.act) page.act(["door", String(n)], "")
  }

  function run(args) { if (page.act) page.act(args, "") }

  // The keyboard's place. Each row says which it is (focusKey); lastAt is its place among the rows on show.
  property string lastKey: ""
  property int lastAt: 0
  property bool inside: false
  function shown(item) {
    for (var p = item; p; p = p.parent) if (p.visible === false) return false
    return true
  }
  function owns(item) {
    for (var p = item; p; p = p.parent) if (p === page) return true
    return false
  }
  function rowsInOrder() {
    var all = []
    for (var i = 0; i < doorRep.count; i++) all.push(doorRep.itemAt(i))
    all.push(field, darkRow, textRow, backRow)
    for (var j = 0; j < appRep.count; j++) all.push(appRep.itemAt(j))
    all.push(frontRow)
    return all.filter(function(r) { return r !== null && shown(r) })
  }
  function noteFocus(key) {
    var all = rowsInOrder()
    lastKey = key
    inside = true
    for (var i = 0; i < all.length; i++) if (all[i].focusKey === key) lastAt = i
  }
  // Up, Down, Tab and Shift+Tab from the field: to the row before or after it on the page, never off the page.
  function stepFrom(item, forward) {
    var next = item.nextItemInFocusChain(forward)
    if (next === null || !owns(next)) return false
    next.forceActiveFocus()
    return true
  }
  // The rows changed under the keyboard. When the keyboard is still on the page it stays; when not, it goes to the same
  // row, else to the row that stands where it stood. Run later, so that the new rows exist.
  function keepPlace() { placeTimer.restart() }
  onPortsTextChanged: keepPlace()
  onAppsTextChanged: keepPlace()
  function placeKeyboard() {
    if (owns(page.Window.activeFocusItem)) return
    if (!inside) return
    var all = rowsInOrder()
    if (all.length === 0) return
    var target = all[Math.min(lastAt, all.length - 1)]
    for (var i = 0; i < all.length; i++) if (all[i].focusKey === lastKey) target = all[i]
    target.forceActiveFocus()
  }
  Timer { id: placeTimer; interval: 0; repeat: false; onTriggered: page.placeKeyboard() }

  // Opening the page asks the phone how it looks now, once.
  function start() {
    openedN = sayNow !== null ? sayNow.n : 0
    loaded = true
    if (hasKit) run(["look"])
  }

  width: parent ? parent.width : 0

  Ink { id: ink }

  component Head: Text {
    width: page.width
    leftPadding: Style.space(10)
    rightPadding: Style.space(10)
    topPadding: Style.spacing.xs
    bottomPadding: Style.spacing.xxs
    textFormat: Text.PlainText
    color: ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
    font.bold: true
  }

  component Hint: Text {
    width: page.width
    leftPadding: Style.space(10)
    rightPadding: Style.space(10)
    topPadding: Style.spacing.xxs
    bottomPadding: Style.spacing.xxs
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    color: ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
  }

  // A hairline between the blocks, the way the menu's groups are apart; it is a rule, not text.
  component Rule: Item {
    width: page.width
    height: Style.spacing.sm
    Rectangle {
      x: Style.space(10)
      y: Math.round((parent.height - height) / 2)
      width: parent.width - Style.space(20)
      height: 1
      color: Qt.rgba(ink.dim.r, ink.dim.g, ink.dim.b, 0.35)
    }
  }

  component Sentence: Text {
    width: page.width
    leftPadding: Style.space(10)
    rightPadding: Style.space(10)
    topPadding: Style.spacing.xxs
    bottomPadding: Style.spacing.xxs
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  // 1. On your phone: one row a door, Stop at its right; a field for another port under them.
  Head { visible: page.hasDoors; text: page.tr("kit.phone") }
  Repeater {
    id: doorRep
    model: page.hasDoors ? page.ports : []
    delegate: MenuRow {
      id: doorRow
      required property var modelData
      property string focusKey: "door:" + modelData
      width: page.width
      icon: "\u{F081C}"
      label: page.tr("kit.doorRow").arg(modelData)
      onClicked: page.run(["door", "stop", String(doorRow.modelData)])
      onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
      Text {
        textFormat: Text.PlainText
        text: page.tr("kit.stop")
        color: ink.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }
  }
  Item {
    visible: page.hasDoors
    width: page.width
    height: field.height + Style.space(6)
    TextField {
      id: field
      property string focusKey: "field"
      activeFocusOnTab: true
      x: Style.space(10)
      y: Style.space(3)
      width: parent.width - Style.space(20)
      height: Math.max(implicitHeight, Math.max(40, Style.space(40)))
      foreground: Commons.Color.popups.text
      placeholderText: page.tr("kit.add")
      maximumLength: 5
      inputMethodHints: Qt.ImhDigitsOnly
      // digits only: anything else that is typed or pasted is taken out, the place of the cursor kept
      onTextChanged: {
        var digits = text.replace(/[^0-9]/g, "")
        if (digits !== text) {
          var at = Math.min(cursorPosition, digits.length)
          text = digits
          cursorPosition = at
        }
        page.keyed()
      }
      onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
      Keys.onReturnPressed: function(event) { if (!event.isAutoRepeat) page.addPort() }
      Keys.onEnterPressed: function(event) { if (!event.isAutoRepeat) page.addPort() }
      Keys.onPressed: function(event) { page.keyed() }
      Keys.onDownPressed: function(event) { event.accepted = page.stepFrom(field, true) }
      Keys.onUpPressed: function(event) { event.accepted = page.stepFrom(field, false) }
      Keys.onTabPressed: function(event) { event.accepted = page.stepFrom(field, true) }
      Keys.onBacktabPressed: function(event) { event.accepted = page.stepFrom(field, false) }
    }
  }
  Sentence { visible: page.said !== null; text: page.said !== null ? page.said.text : "" }
  Sentence { visible: page.rangeNote; text: page.tr("kit.range") }
  Hint { visible: page.hasDoors; text: page.tr("kit.doorWarning") }
  Hint { visible: page.hasDoors; text: page.tr("kit.broken") }
  Hint { visible: page.hasDoors; text: page.tr("kit.old") }

  // 2. How it looks: the switches as the phone has them now, and the way back while the phone is held.
  Rule { visible: page.hasDoors && page.hasLook }
  Head { visible: page.hasLook; text: page.tr("kit.look") }
  MenuRow {
    id: darkRow
    property string focusKey: "look:dark"
    visible: page.hasLook
    width: page.width
    icon: "\u{F0594}"
    label: page.tr(page.lightNamed ? "kit.light" : "kit.dark")
    isSwitch: true
    checked: page.darkOn
    onClicked: page.run(["look", "dark", page.darkArg(!checked)])
    onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
    onVisibleChanged: page.keepPlace()
  }
  MenuRow {
    id: textRow
    property string focusKey: "look:text"
    visible: page.hasLook
    width: page.width
    icon: "\u{F027F}"
    label: page.tr("kit.big")
    isSwitch: true
    checked: page.look !== null && page.look.text
    onClicked: page.run(["look", "text", checked ? "off" : "on"])
    onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
    onVisibleChanged: page.keepPlace()
  }
  MenuRow {
    id: backRow
    property string focusKey: "look:back"
    visible: page.hasLook && page.look.held
    width: page.width
    icon: "\u{F054C}"
    label: page.tr("kit.back")
    onClicked: page.run(["look", "back"])
    onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
    onVisibleChanged: page.keepPlace()
    Text {
      visible: page.heldUntil !== ""
      textFormat: Text.PlainText
      text: page.heldUntil
      color: ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
  }

  // 3. Your apps: the log of each one installed this way, "Take off the list" at its right; then the app in front.
  Rule { visible: (page.hasDoors || page.hasLook) && page.hasKit }
  Head { visible: page.hasKit; text: page.tr("kit.apps") }
  Repeater {
    id: appRep
    model: page.hasKit ? page.packages : []
    delegate: MenuRow {
      id: appRow
      required property var modelData
      property string focusKey: "log:" + modelData
      width: page.width
      icon: "\u{F0032}"
      label: page.tr("kit.log").arg(page.nameOf(appRow.modelData))
      onClicked: page.run(["applog", "open", appRow.modelData])
      onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
      Act {
        text: page.tr("kit.forget")
        onClicked: page.run(["apk", "forget", appRow.modelData])
      }
    }
  }
  MenuRow {
    id: frontRow
    property string focusKey: "front"
    visible: page.hasKit
    width: page.width
    icon: "\u{F021A}"
    label: page.tr("kit.front")
    onClicked: page.run(["applog", "open"])
    onActiveFocusChanged: if (activeFocus) page.noteFocus(focusKey)
  }
  Hint { visible: page.hasKit && page.packages.length === 0; text: page.tr("kit.noApps") }
  Hint { visible: page.installing; text: page.tr("kit.installing") }

  Item { width: 1; height: Style.spacing.sm }
}
