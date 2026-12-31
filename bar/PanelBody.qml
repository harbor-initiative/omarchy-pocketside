// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import QtQuick.Controls
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe
import "Parts.js" as Parts

// The panel's contents, one page at a time. The main page: at the top the phone (Hero), the card when something needs
// saying (Card), an option's card and the switches (Tiles); under them, scrolling, the options' lines, what the phone
// shared (Asked), the silenced apps (Silenced), the alerts (AlertList, AlertRow), photos (Photos) and a file on its way
// (Transfer). The other pages: "What may it do?" (Choices), the shortcuts (KeyList), an option's own page, and before
// there is a running service the setup page (Setup). This file holds what they share: the state, what is open, the typed replies and the keys. It
// asks for work through `request` and `need`, and runs nothing itself.
PanelKeyCatcher {
  id: root
  objectName: "panelBody"

  property var s: null
  // "setup", "finish", "starting", "stopped", "stale" or "ok" (PhoneState).
  property string status: "setup"
  property bool locked: false
  property string notice: ""
  // "main", "choices", "keys" or "option:<name>"; and what needs the user, in one card ({ text, action, label }), or null.
  property string page: "main"
  property var needShown: null
  property string settingsPath: ""
  property string optionsDir: ""
  // Which options have which place, and their titles.
  property var places: ({})
  property var titles: ({})
  // The alert whose reply field is open, and the alert whose row is open.
  property string replyId: ""
  // A reply is for what the row showed when its field was opened (the row's "seen"), never for what it shows
  // at Enter. When the row has changed since, Enter first only takes note of the new one.
  property string replySeen: ""
  property real checkedAt: 0
  onReplyIdChanged: {
    // a text typed earlier was written for what the row showed then, also if the panel was closed since
    var d = memory.drafts[replyId]
    replySeen = replyId === "" ? ""
      : (d && d.text !== "" && d.seen) || byId(running ? s.alerts : [], replyId, noAlert).seen
    checkedAt = 0
  }
  property string moreId: ""
  // Opened from the menu's "Silenced apps...": the silenced part shows.
  property bool silencedOpen: false
  property bool editing: false
  // Outlives the panel's contents (the bar item hands in its own): replies not yet
  // confirmed, and the last "show this alert" that was acted on.
  property var memory: ({ drafts: {}, shown: 0 })
  // The alert whose reply field is to take the keyboard.
  property string focusId: ""
  // Counts changes to the drafts that the lines about them must follow: a plain object tells nobody.
  property int discarded: 0
  // Whether the panel is on screen: only then does the clock for "5 min" run.
  property bool open: false
  property real now: Date.now() / 1000
  // The tallest the contents may be: the card is at most 640 high.
  property real maxHeight: Style.space(608)

  signal request(var args, string input, var done)
  // What a button asks of the bar item: "setup", "update", "log", "start" or "reconnect".
  signal need(string action)
  signal pageRequested(string name)
  // Escape with nothing left to close.
  signal dismissed()
  // The dots in the head.
  signal menuRequested()
  // A photo is being dragged out: the panel takes the pointer for its card only, until it ends.
  signal photoDrag(bool on)

  readonly property var phone: s ? s.phone : null
  readonly property bool running: status === "ok" && s !== null
  // What works right now: nothing else is offered.
  function has(name) { return running && s.ready.indexOf(name) >= 0 }
  readonly property string whyNot: running && s.phone.reason ? s.phone.reason.text : ""
  readonly property bool onMain: running && page === "main"
  readonly property bool onSub: running && page !== "main"
  // Before there is a running service, the setup page stands in for the rest.
  readonly property bool settingUp: status === "setup" || status === "finish" || status === "starting"
  readonly property string runtimeDir: Quickshell.env("XDG_RUNTIME_DIR") || ""
  readonly property var noAlert: ({ app: "", pkg: "", title: "", text: "", code: false, reply: false, clear: false,
    open: false, status: null, sent: 0, tried: 0, refused: null, seen: "", when: null, icon: "" })
  // How far a row's soft fill reaches past the edges of the words and icons.
  readonly property real bleed: Style.space(8)
  // Text that is not plain text colour: faded, or the accent, each still readable.
  readonly property Ink ink: Ink {}
  // The phone is away: what needs it is shown dimmed.
  readonly property bool away: running && !phone.connected
  readonly property bool connected: running && phone.connected
  // The option whose page this is, while it still has one to show.
  readonly property string pageOption: page.indexOf("option:") === 0 ? page.slice(7) : ""
  readonly property bool pageGone: pageOption !== "" && (!running || locked || (places.Page || []).indexOf(pageOption) < 0)
  onPageGoneChanged: if (pageGone) Qt.callLater(leavePage)
  function leavePage() { if (pageGone) pageRequested("main") }
  readonly property alias strings: catalog
  readonly property alias flickable: flick
  readonly property alias contentColumn: body

  Commons.Translations { id: catalog; directory: Qt.resolvedUrl("i18n") }

  implicitWidth: Style.space(408)
  implicitHeight: Math.min(top.height + (body.implicitHeight > 0 ? Style.spacing.md + body.implicitHeight : 0), maxHeight)
  LayoutMirroring.enabled: Commons.I18n.rightToLeft
  LayoutMirroring.childrenInherit: true
  blocked: root.editing || root.pageTyping

  // Give the keyboard a place: the way back on a sub page, else the panel itself. A field of an option page keeps it.
  function takeKeys() {
    if (!root.open || root.editing || root.partHasKeys) return
    if (root.onSub) back.forceActiveFocus()
    else root.forceActiveFocus()
  }

  function arrangeFocus() {
    root.takeKeys()
    if (root.open) focusSettle.restart()
  }

  Component.onCompleted: if (root.open) Qt.callLater(root.arrangeFocus)
  onOpenChanged: {
    if (open) {
      // content made by this opening, or a page set before it, gets the keys once the popup is mapped
      Qt.callLater(root.arrangeFocus)
      return
    }
    focusSettle.stop()
    root.forceActiveFocus()       // no field holds the keyboard behind a closed panel
    kept = ""
    // the next opening starts short again
    list.showAll = false
    photoRows.all = false
  }
  Timer {
    id: focusSettle
    interval: 80
    repeat: false
    onTriggered: root.takeKeys()
  }

  Timer {
    running: root.open
    interval: 60000
    repeat: true
    triggeredOnStart: true
    onTriggered: root.now = Date.now() / 1000
  }
  onSChanged: now = Date.now() / 1000
  onPageChanged: {
    flick.contentY = 0
    Qt.callLater(root.arrangeFocus)
  }

  // ---------- keys

  onMoveRequested: function(dx, dy) {
    if (dy !== 0) root.step(dy, true); else root.step(dx, false)
  }
  onTabRequested: function(dir) { root.step(dir, false) }
  // Enter or Space on the focused control: a row, a tile or a menu row has click(); the kit's
  // Button only has its clicked() signal.
  onActivateRequested: function(modifiers) {
    var f = root.Window.activeFocusItem
    if (!f) return
    if (typeof f.click === "function") f.click()
    else if (typeof f.clicked === "function") f.clicked()
  }
  onDeleteRequested: {
    var r = root.rowOf(root.Window.activeFocusItem)
    if (r) r.clear()
  }
  onTextKey: function(t, modifiers) {
    var r = root.rowOf(root.Window.activeFocusItem)
    if (!r) return
    var key = t.toLowerCase()
    if (key === "r") r.reply()
    else if (key === "o") r.openOnPhone()
    else if (key === "c") r.copy()
  }
  // Escape leaves another page; on the main page it closes what is open, then the panel. A part with the keyboard
  // may take Escape first, closing its own line.
  onCloseRequested: {
    var slot = root.slotOf(root.Window.activeFocusItem)
    if (slot !== null && slot.call("escapePressed") === true) return
    if (root.onSub) return root.pageRequested("main")
    var r = root.rowOf(root.Window.activeFocusItem)
    if (root.replyId === "" && root.moreId === "") return root.dismissed()
    if (r) r.takeFocus()                // first: the field is closed by choice, not from under the keyboard
    if (root.replyId !== "") { root.replyId = ""; root.editing = false }
    else root.moreId = ""
  }

  // A page that says `typing` gets every key, for as long as it is the page on show.
  readonly property bool pageTyping: pageOption !== "" && !pageGone && optionPage.slot !== null
    && optionPage.slot.part !== null && optionPage.slot.part.typing === true

  // A field of an option may keep every key it is given, so Escape is taken before the part gets it. While a page is
  // typing it is taken wherever the keyboard is: the key catcher hears nothing then.
  readonly property bool partHasKeys: {
    for (var i = keysOn; i && i !== root; i = i.parent) if (i.isOptionSlot === true) return true
    return false
  }
  Shortcut {
    sequences: ["Escape"]
    enabled: root.partHasKeys || root.pageTyping
    onActivated: root.closeRequested()
  }
  // A field with the keys keeps "/" as its own text.
  readonly property bool fieldFocused: {
    for (var f = root.Window.activeFocusItem; f && f !== root; f = f.parent)
      if (f.cursorPosition !== undefined && f.text !== undefined) return true
    return false
  }
  readonly property bool slashReady: root.open && root.onMain && !root.pageTyping && !root.editing && !root.fieldFocused && !root.parked
  // "/" on the main page opens the photos search line of the option part that has one.
  Shortcut {
    sequences: ["/"]
    autoRepeat: false
    enabled: root.slashReady
    onActivated: root.openPhotos()
  }
  function slotOf(item) {
    for (var i = item; i && i !== root; i = i.parent) if (i.isOptionSlot === true) return i
    return null
  }
  function slotWith(place, fn) {
    function walk(item, depth) {
      if (!item || depth > 20) return null
      if (item.isOptionSlot === true) {
        return (place === "" || item.place === place) && item.part !== null && typeof item.part[fn] === "function"
          ? item : null
      }
      var kids = item.children || []
      for (var i = 0; i < kids.length; i++) {
        var found = walk(kids[i], depth + 1)
        if (found !== null) return found
      }
      if (item.contentItem) return walk(item.contentItem, depth + 1)
      return null
    }
    return walk(root, 0)
  }
  function openPhotos() {
    var slot = slotWith("PhotosHead", "open")
    if (slot === null) return false
    slot.call("open")
    return true
  }
  function look(word) {
    var slot = slotWith("", "look")
    if (slot !== null) slot.call("look", word)
  }
  function toPictures() {
    if (!photoRows.shown) return
    var tile = photoRows.firstTile()
    root.scrollTo(photoRows)
    if (tile !== null) {
      tile.forceActiveFocus()
      root.ensureVisible(tile)
    }
  }

  // A held key acts once: its repeats stop here, before the key catcher turns them into presses. Arrows and
  // Tab still walk.
  function once(event) {
    var k = event.key
    event.accepted = event.isAutoRepeat && (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space
      || k === Qt.Key_Delete || /^[xroc]$/i.test(event.text))
  }

  // ---------- a reply field that goes from under the typing

  // The alert whose reply field (or its Send or Cancel, or its kept text) has the keyboard. It stays set when
  // that goes away by itself: that is how the loss is known.
  property string typingId: ""
  // What the card says after such a loss.
  property string kept: ""
  readonly property bool parked: parking.activeFocus
  readonly property Item keysOn: root.Window.activeFocusItem
  onKeysOnChanged: {
    var id = ""
    for (var i = keysOn; i && i !== root; i = i.parent)
      if (i.replyOf !== undefined) { id = i.replyOf; break }
    if (!i) return                      // nowhere in the panel: it fell out, it did not move on
    typingId = id
    if (id !== "") kept = ""
  }

  // What is typed on must press nothing, and reach no other field: the keyboard waits where no key does anything.
  function park(id) {
    var d = memory.drafts[id]
    // sent already: nobody is typing in it, and its own line says what became of it. Only the keys that were
    // on their way are caught.
    var sent = !!d && !!d.sent && d.text === d.sent
    kept = sent ? "" : d && d.text.trim() !== "" ? "reply.fieldClosedKept" : "reply.fieldClosed"
    parking.next = null
    parking.brief = sent
    parking.forceActiveFocus()
  }

  function parkNext(item) { parking.next = item }

  function leaveParking() {
    kept = ""
    // the alert may be gone: then nothing is open
    if (byId(running ? s.alerts : [], replyId, null) === null) replyId = ""
    if (byId(running ? s.alerts : [], moreId, null) === null) moreId = ""
    root.forceActiveFocus()
  }

  function rowOf(item) {
    for (var i = item; i; i = i.parent) if (i.isAlertRow === true) return i
    return null
  }
  // The alert whose row has the keyboard.
  readonly property string keyRow: {
    var r = rowOf(root.Window.activeFocusItem)
    return r ? r.modelData : ""
  }

  // Arrows and Tab walk the chain of focusable things. Up and down go from row to row, past the small buttons
  // on a row and out of a line of tiles.
  function step(dir, vertical) {
    var f = root.Window.activeFocusItem || root
    var group = f.keyGroup
    var next = f
    for (var tries = 0; tries < 60; tries++) {
      next = next.nextItemInFocusChain(dir >= 0)
      if (!next || next === f) return
      if (!vertical || !(next.sideKey === true || (group !== undefined && next.keyGroup === group))) break
    }
    next.forceActiveFocus()
    ensureVisible(rowOf(next) || next)
  }

  function ensureVisible(item) {
    for (var p = item; p && p !== body; p = p.parent) if (!p.parent) return
    if (!item) return
    var top = item.mapToItem(body, 0, 0).y
    var bottom = top + item.height
    if (top < flick.contentY) flick.contentY = Math.max(0, top)
    else if (bottom > flick.contentY + flick.height)
      flick.contentY = Math.max(0, Math.min(top, bottom - flick.height, flick.contentHeight - flick.height))
  }

  // The row a pop-up asked for, at the top of the list.
  function scrollTo(item) {
    var top = item.mapToItem(body, 0, 0).y
    flick.contentY = Math.max(0, Math.min(top, flick.contentHeight - flick.height))
  }

  // ---------- what is open

  // One row at a time. What was typed for it and not sent is shown again with it.
  function toggleRow(id) {
    if (moreId === id || replyId === id) {
      moreId = ""
      if (replyId === id) { replyId = ""; editing = false }
      return
    }
    var d = memory.drafts[id]
    replyId = d && d.text !== "" ? id : ""
    editing = false
    moreId = id
  }

  // ---------- shared

  function clock(sec) {
    if (sec === null || sec === undefined) return ""
    var locale = Qt.locale(Commons.I18n.formatLocale)
    return locale.toString(new Date(sec * 1000), locale.timeFormat(Locale.ShortFormat))
  }

  // The time at the end of a row: now, 5 min, 14:05, then the day.
  function ago(sec) {
    var a = Safe.age(sec, now)
    if (a === null) return ""
    if (a.kind === "now") return catalog.t("time.now")
    if (a.kind === "min") return catalog.t("time.minutes").arg(Commons.I18n.formatNumber(a.value, 0))
    if (a.kind === "time") return clock(sec)
    var locale = Qt.locale(Commons.I18n.formatLocale)
    return locale.toString(new Date(sec * 1000), a.kind === "day" ? "ddd" : "d MMM")
  }

  function byId(list, id, none) {
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i]
    return none
  }

  // Every alert the panel holds with its "seen", for "Clear all".
  function shownRows() {
    var out = []
    for (var i = 0; i < s.alerts.length; i++) out.push(s.alerts[i].id, s.alerts[i].seen || "-")
    return out
  }

  function act(args, input, done) {
    root.request(args, input === undefined ? "" : input, done)
  }

  // Typed for an alert that has gone since: the text stays, in a place of its own, never under another alert.
  readonly property var lost: {
    var again = root.discarded, out = []
    if (!running || locked || !has("alerts")) return out
    for (var id in root.memory.drafts)
      if (byId(s.alerts, id, null) === null && root.memory.drafts[id].text.trim() !== "") out.push(id)
    return out
  }

  function alertStatus(a) {
    if (a.status === "sending") return catalog.t("reply.sending")
    if (a.status === "sent") return catalog.t("reply.sent")
    if (a.status === "unconfirmed") return catalog.t("reply.unconfirmed")
    return ""
  }

  // The reply field keeps its text until the phone has confirmed it: a reply that
  // fails, or is never confirmed, can be read and sent again.
  function keepDraft(id, text) {
    var d = root.memory.drafts[id]
    if (text === "" && (!d || !d.sent)) delete root.memory.drafts[id]
    else if (d) d.text = text
    else root.memory.drafts[id] = { text: text, sent: "", base: 0, seen: root.replySeen }
  }

  // A pop-up's Reply: open that alert's field. Asked once for each press.
  readonly property var ask: running && s.show ? s.show : null
  function reveal() {
    if (!ask || locked || root.memory.shown === ask.seq) return
    var a = byId(s.alerts, ask.id, null)
    if (a === null) return
    root.memory.shown = ask.seq
    // someone is typing another reply: this field opens, and waits to be clicked or reached with Tab
    if (root.open && root.typingId !== "" && root.typingId !== ask.id) root.park(root.typingId)
    root.moreId = ask.id
    root.replyId = a.reply && root.has("replies") ? ask.id : ""
    root.focusId = ask.id
  }
  onAskChanged: reveal()
  onMemoryChanged: reveal()
  onLockedChanged: reveal()

  // The button's words when the service gives none.
  function needsLabel(action) {
    if (action === "setup") return catalog.t("needs.setup")
    if (action === "update") return catalog.t("needs.update")
    if (action === "reconnect") return catalog.t("needs.reconnect")
    return catalog.t("needs.start")
  }

  // ---------- the parts

  Column {
    id: top
    Keys.onPressed: function(event) { root.once(event) }
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: parent.top
    spacing: Style.spacing.panelGap

    // another page's head is the way back
    MenuRow {
      id: back
      visible: root.onSub
      x: -root.bleed
      width: parent.width + root.bleed * 2
      pad: root.bleed
      icon: Commons.I18n.rightToLeft ? "\u{F0054}" : "\u{F004D}"
      label: root.pageOption === "" ? catalog.t(root.page === "keys" ? "keys.title" : "choices.title")
        : optionPage.title
      onClicked: root.pageRequested("main")
    }
    Hero {
      visible: !root.onSub && !root.settingUp
      panel: root
      width: parent.width
      quiet: card.leads || root.replyId !== "" || root.away
    }
    Card { id: card; panel: root; width: parent.width }
    // at most one option's card: the highest rank
    Column {
      id: cards
      property int tick: 0
      readonly property var winner: { tick; return Parts.highest(cardSlots) }
      visible: root.onMain && winner !== null
      width: parent.width
      Repeater {
        id: cardSlots
        model: ScriptModel { values: root.places.Card || [] }
        onItemAdded: cards.tick++
        onItemRemoved: Qt.callLater(function() { cards.tick++ })
        delegate: PanelPart {
          panel: root
          place: "Card"
          slotWidth: cards.width
          tallest: Style.space(240)
          id: cardPart
          chosen: cards.winner === cardPart
        }
      }
    }
    Tiles { visible: root.onMain && count > 0; panel: root; width: parent.width }
    PanelSeparator { visible: body.implicitHeight > 0 && root.onMain; foreground: Commons.Color.popups.text }
  }

  // The list takes the rest of the height. It is as wide as the rows' soft fill.
  Flickable {
    id: flick
    Keys.onPressed: function(event) { root.once(event) }
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.leftMargin: -root.bleed
    anchors.rightMargin: -root.bleed
    anchors.top: top.bottom
    anchors.topMargin: Style.spacing.md
    height: Math.max(0, (root.height > 0 ? root.height : root.implicitHeight) - y)
    contentWidth: width
    contentHeight: body.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    interactive: contentHeight > height + 1
    // with animations off the bar does not fade in and out: it just stays
    ScrollBar.vertical: ScrollBar {
      policy: !Style.reduceMotion ? ScrollBar.AsNeeded : flick.interactive ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
    }

    Column {
      id: body
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.leftMargin: root.bleed
      anchors.rightMargin: root.bleed
      anchors.top: parent.top
      spacing: Style.spacing.md

      Setup { visible: root.settingUp; panel: root; width: parent.width }

      // an option's own page, in the panel's place
      Column {
        id: optionPage
        property int tick: 0
        readonly property var slot: { tick; return pageSlots.count > 0 ? pageSlots.itemAt(0) : null }
        // the part's own words for its head, else the option's title
        readonly property string title: slot !== null && slot.part !== null && typeof slot.part.title === "string"
          && slot.part.title !== "" ? Safe.str(slot.part.title, 80) : (root.titles[root.pageOption] || root.pageOption)
        visible: root.pageOption !== "" && !root.pageGone
        width: parent.width
        Repeater {
          id: pageSlots
          model: root.pageOption !== "" && !root.pageGone ? [root.pageOption] : []
          onItemAdded: optionPage.tick++
          delegate: PanelPart {
            panel: root
            place: "Page"
            slotWidth: optionPage.width
            // a page that is taken out leaves the way it came, once what led to it has settled
            onOutChanged: if (out) Qt.callLater(root.pageRequested, "main")
            Component.onCompleted: if (out) Qt.callLater(root.pageRequested, "main")
          }
        }
      }

      Column {
        id: lines
        property int shown: 0
        function recount() {
          var n = 0
          for (var i = 0; i < slots.count; i++) if (slots.itemAt(i) && slots.itemAt(i).drawn) n++
          shown = n
        }
        visible: root.onMain && shown > 0
        width: parent.width
        spacing: Style.spacing.md
        Repeater {
          id: slots
          model: ScriptModel { values: root.places.Line || [] }
          onItemRemoved: Qt.callLater(lines.recount)
          delegate: PanelPart {
            panel: root
            place: "Line"
            slotWidth: lines.width
            tallest: Style.space(120)
            onDrawnChanged: Qt.callLater(lines.recount)
          }
        }
      }

      // a thin line above each section that has another one above it
      readonly property bool overAsked: root.onMain && lines.shown > 0
      readonly property bool overQuiet: overAsked || asked.shown
      readonly property bool overList: overQuiet || quiet.shown
      readonly property bool overPhotos: overList || list.shown

      PanelSeparator { visible: asked.shown && body.overAsked; foreground: Commons.Color.popups.text }
      Asked { id: asked; panel: root; width: parent.width }
      PanelSeparator { visible: quiet.shown && body.overQuiet; foreground: Commons.Color.popups.text }
      Silenced { id: quiet; panel: root; width: parent.width }
      PanelSeparator { visible: list.shown && body.overList; foreground: Commons.Color.popups.text }
      AlertList { id: list; panel: root; width: parent.width }
      PanelSeparator { visible: photoRows.shown && body.overPhotos; foreground: Commons.Color.popups.text }
      Photos { id: photoRows; panel: root; width: parent.width }
      Transfer { panel: root; width: parent.width }

      Loader {
        active: root.running && root.page === "choices"
        visible: active
        width: parent.width
        sourceComponent: Choices { panel: root }
      }
      KeyList { visible: root.running && root.page === "keys"; panel: root; width: parent.width }
    }
  }

  // Where the keyboard waits after a field has gone. Escape or Tab leaves it, and so does a click anywhere.
  Item {
    id: parking
    property Item next: null             // the field a pop-up opened meanwhile
    property bool brief: false           // by itself again, a second after the last key
    Timer {
      id: briefly
      running: parking.activeFocus && parking.brief
      interval: 1000
      onTriggered: {
        if (parking.next && parking.next.visible) parking.next.forceActiveFocus()
        else root.leaveParking()
      }
    }
    Keys.onPressed: function(event) {
      event.accepted = true
      if (parking.brief) briefly.restart()
      if (event.isAutoRepeat) return
      if (event.key === Qt.Key_Escape) root.leaveParking()
      else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
        if (next && next.visible) next.forceActiveFocus()
        else root.step(event.key === Qt.Key_Tab ? 1 : -1, false)
      }
    }
  }
  MouseArea {
    anchors.fill: parent
    visible: root.parked
    // the press goes on to what is under it
    onPressed: function(mouse) { root.forceActiveFocus(); mouse.accepted = false }
  }
}
