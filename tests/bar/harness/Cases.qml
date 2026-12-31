// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Walks the bar through the cases a test wrote (PB_CASES, a JSON file), one after another in this one process. Each
// case gets a new bar item reading that case's own files, opens its panel or menu, does its steps, has its texts
// checked, and is drawn when it names a picture.
// Prints CASE, AUDIT (a text cut, too big for its box, outside its part, or over another one), FAIL (a step that did
// not work), SHOT and DONE lines. The commands the bar runs reach stubs; "pk-mark [case.step]" separates them.
ShellRoot {
  id: root

  readonly property var cases: JSON.parse(source.text())
  property int index: -1
  property int step: 0
  property int tries: 0
  property bool pressed: false
  property int seen: -1
  // how often the panel's page has changed since the case began
  property int turns: 0
  Connections {
    target: root.widget
    ignoreUnknownSignals: true
    function onPageChanged() { root.turns += 1 }
    function onPanelOpenChanged() {
      if (root.widget && root.widget.panelOpen) {
        root.holdFocus()
        Qt.callLater(root.holdFocus)
      }
    }
  }
  property var spec: ({})
  property var after: null
  readonly property var widget: loader.item
  // the bar item of a second screen, when a step asked for one
  readonly property var second: other.item
  property var props: ({})

  FileView { id: source; path: Quickshell.env("PB_CASES"); blockLoading: true }
  // Writes a file as the service does, whole and by rename, and goes on when it is there.
  Process {
    id: writer
    property var done: null
    onExited: function(code) {
      if (code !== 0) root.fail("a state could not be written")
      done()
    }
  }
  FileView { id: language; path: Quickshell.env("HOME") + "/.config/omarchy/language"; printErrors: false }

  function later(ms, what) {
    root.after = what
    clock.interval = ms
    clock.restart()
  }
  Timer { id: clock; onTriggered: root.after() }

  // A step's mark, and the wait for a terminal that a step started.
  Process {
    id: marker
    property var done: null
    onExited: done()
  }
  Process {
    id: seer
    property var done: null
    // no line is the check's business, which says so with the step's name
    onExited: done()
  }

  // A mouse press of the hidden desktop itself (pointer.py), which reaches what a press made inside Qt does not.
  Process {
    id: pointer
    property var done: null
    onExited: function(code) {
      if (code !== 0) root.fail("the pointer did not press")
      done()
    }
  }

  // Stands in for the bar the widget sits in: the members the kit and the widget read from it. Popouts and tooltips
  // are not drawn here, so their calls do nothing.
  QtObject {
    id: api
    property bool vertical: false
    property bool sessionLocked: false
    readonly property string position: vertical ? "left" : "top"
    readonly property int barSize: 32
    readonly property int sizeHorizontal: 32
    readonly property int iconSize: 16
    readonly property color foreground: Commons.Color.foreground
    readonly property color barForeground: Commons.Color.foreground
    readonly property color background: Commons.Color.background
    readonly property color urgent: Commons.Color.urgent
    readonly property string fontFamily: Style.font.family
    readonly property string iconFont: Style.font.family
    readonly property bool foregroundAnimationEnabled: false
    readonly property var moduleWidgets: []
    // the buttons on the bar register themselves, as with Omarchy's own bar
    property var clickTargets: []
    function registerClickTarget(target) { clickTargets = clickTargets.concat([target]) }
    function unregisterClickTarget(target) { clickTargets = clickTargets.filter(function(t) { return t !== target }) }
    readonly property var activePopout: null
    readonly property real x: 0
    function hideTooltip() {}
    function showTooltip() {}
    function popoutCardFor() { return null }
    function barSizeFor() { return 32 }
    function requestPopout() {}
    function releasePopout() {}
    function notePopoutCard() {}
    function switchPanelFrom() {}
    function targetBelongsToWindow() { return true }
  }

  // What Omarchy's bar lays over every widget (plugins/bar/Bar.qml, modulePointer): it takes the left press itself,
  // tells the button under it that it is held, takes that back when the button is let go or the pointer drags the
  // widget, and passes a click on. A widget's own handlers never see that press.
  component Cover: MouseArea {
    id: cover
    required property Item under
    property var held: null
    property real fromX: 0
    property real fromY: 0
    property bool dragging: false
    x: under.x
    y: under.y
    width: under.width
    height: under.height
    acceptedButtons: Qt.LeftButton
    function at(px, py) {
      for (var i = api.clickTargets.length - 1; i >= 0; i--) {
        var t = api.clickTargets[i]
        if (t && t.visible && t.opacity !== 0 && Util.itemContainsPoint(t, cover, px, py)) return t
      }
      return null
    }
    function hold(target) {
      if (held) held.heldButtons = Qt.NoButton
      held = target
      if (held) held.heldButtons = Qt.LeftButton
    }
    onPressed: function(mouse) { dragging = false; fromX = mouse.x; fromY = mouse.y; hold(at(mouse.x, mouse.y)) }
    onPositionChanged: function(mouse) {
      if (!pressed || Math.abs(mouse.x - fromX) + Math.abs(mouse.y - fromY) < Style.space(4)) return
      dragging = true
      hold(null)
    }
    onReleased: hold(null)
    onCanceled: hold(null)
    onClicked: function(mouse) {
      var t = at(mouse.x, mouse.y)
      if (!dragging && t) t.triggerPress(mouse.button)
    }
  }

  FloatingWindow {
    visible: true
    implicitWidth: 700
    implicitHeight: 200
    color: Commons.Color.background
    Loader {
      id: loader
      x: 24
      y: 24
    }
    Loader {
      id: other
      x: 400
      y: 24
    }
    Cover { under: loader }
    Cover { under: other }
    Item { id: holder }
  }

  // ---------- the tree

  // Every object under a root, each once, in the order of the tree: children, data, a popup's content and a
  // loader's item.
  function nodesUnder(top) {
    var seen = new Set(), out = [], stack = [top]
    while (stack.length) {
      var n = stack.pop()
      if (n === null || n === undefined || seen.has(n)) continue
      // some owners hand out their contents as a list
      if (n.length !== undefined && typeof n !== "string" && n.objectName === undefined) {
        for (var k = n.length - 1; k >= 0; k--) stack.push(n[k])
        continue
      }
      seen.add(n)
      out.push(n)
      var kids = []
      if (n.children) for (var c = 0; c < n.children.length; c++) kids.push(n.children[c])
      if (n.data) for (var d = 0; d < n.data.length; d++) kids.push(n.data[d])
      if (n.contentItem) kids.push(n.contentItem)
      if (n.loadedContent) kids.push(n.loadedContent)
      if (n.item) kids.push(n.item)
      for (var j = kids.length - 1; j >= 0; j--) stack.push(kids[j])
    }
    return out
  }

  // The items drawn inside one, and nothing that has a window of its own.
  function drawnUnder(top) {
    var out = [top]
    for (var i = 0; i < out.length; i++)
      for (var c = 0; out[i].children && c < out[i].children.length; c++) out.push(out[i].children[c])
    return out
  }

  function find(top, test) { return root.nodesUnder(top).find(test) || null }
  // looked for once in each case: the walk goes over the whole item
  property var known: ({})
  function named(name) {
    if (!root.known[name]) root.known[name] = root.find(root.widget, function(n) { return n.objectName === name })
    return root.known[name]
  }
  function body() { return named("panelBody") }

  // What the steps and checks look at: the open menu's rows, or the panel's contents.
  function scope() {
    if (!root.widget) return null
    return root.widget.menuOpen ? named("menuRows") : root.widget.panelOpen ? body() : root.widget
  }

  function shownWith(word) {
    return root.find(root.scope(), function(n) {
      return n.visible === true && (n.text === word || n.label === word || n.title === word || n.meta === word)
    })
  }

  // Every word an item holds for the eye or for a screen reader, shown or not.
  function wordsOf(n) {
    var out = []
    var keys = ["text", "label", "title", "meta", "value", "name", "note", "detail", "count", "tooltipText", "tooltip",
                "placeholderText", "word", "markWord"]
    for (var i = 0; i < keys.length; i++) if (typeof n[keys[i]] === "string") out.push(n[keys[i]])
    if (n instanceof Item && n.Accessible.name) out.push(n.Accessible.name)
    return out
  }
  function said(word) {
    var tops = [root.widget, root.second].filter(function(t) { return t !== null })
    for (var t = 0; t < tops.length; t++) {
      var found = find(tops[t], function(n) { return wordsOf(n).some(function(w) { return w.indexOf(word) >= 0 }) })
      if (found) return found
    }
    return null
  }

  // The places of options that are there, as "name/Place", in order.
  function slots(withPartOnly) {
    return nodesUnder(root.widget).filter(function(n) {
      return typeof n.place === "string" && n.place !== "" && typeof n.take === "function"
        && (!withPartOnly || n.part !== null)
    }).map(function(n) { return n.name + "/" + n.place }).filter(function(v, i, all) { return all.indexOf(v) === i })
      .sort()
  }

  // The first item with these words (or this tooltip) that is shown and can be pressed.
  function pressable(word) {
    return root.find(root.scope(), function(n) {
      if (n.visible !== true || n.enabled !== true) return false
      if (typeof n.clicked !== "function" && typeof n.click !== "function") return false
      // a row says itself whether it takes a press
      return n.pressable !== false
        && (n.text === word || n.name === word || n.label === word || n.tooltipText === word)
    })
  }

  function photoTiles() {
    return root.nodesUnder(root.scope()).filter(function(n) { return n.keyGroup === "photos" && n.visible === true })
  }

  // A TestEvent sends to the window of its parent, so one is made where it is needed.
  function events(item) {
    return Qt.createQmlObject("import QtTest; TestEvent {}", item, "events")
  }

  // ---------- one case

  function fail(what) { console.log("FAIL " + root.spec.name + ", step " + root.step + ": " + what) }

  function mark(step, then) {
    marker.done = then
    marker.command = ["pk-mark", root.spec.name + "." + step]
    marker.running = true
  }

  function runners() {
    return [root.widget, root.second].filter(function(w) { return w !== null }).map(function(w) {
      return find(w, function(n) { return n.objectName === "runner" })
    }).filter(function(r) { return r !== null })
  }
  function sending() { return runners().some(function(r) { return r.busy || r.queue.length > 0 }) }

  // Goes on when what the step before sends has been written down: the bar's own commands when none is waiting or
  // running, and the terminal lines that the test says the step must produce (spec.terminals: {step: number}). So a
  // step's lines stand before the next step's mark, however busy the computer is.
  function quiet(then, waited) {
    if (sending()) {
      if (waited > 600) { fail("the bar's commands did not end"); return then() }
      return later(25, function() { root.quiet(then, (waited || 0) + 1) })
    }
    var last = root.step - 1, terminals = (root.spec.terminals || {})[last]
    if (!terminals || root.seen === last) return then()
    root.seen = last
    seer.done = function() { root.quiet(then, waited) }
    seer.command = ["pk-seen", root.spec.name + "." + last, String(terminals)]
    seer.running = true
  }

  function begin() {
    // the second screen's goes first: otherwise it takes over from the first as that one goes
    other.source = ""
    loader.source = ""
    root.known = ({})
    root.index += 1
    if (root.index >= root.cases.length) {
      console.log("DONE " + root.index)
      Qt.quit()
      return
    }
    root.spec = root.cases[root.index]
    root.step = 0
    root.seen = -1
    root.pressed = false
    root.turns = 0
    console.log("CASE " + root.spec.name + " " + Date.now())
    // nothing fades or slides: a picture can be taken as soon as the contents are laid out
    Style.reduceMotion = true
    api.vertical = root.spec.vertical === true
    api.sessionLocked = root.spec.sessionLocked === true
    Commons.Color.loadColors(root.spec.colors)
    Commons.Color.loadUserShell(root.spec.shell)
    if (root.spec.language !== language.text().trim()) language.setText(root.spec.language + "\n")
    // what a new bar item sends by itself is not a step's doing
    mark("start", function() { later(root.spec.language === "en" ? 20 : 400, write) })
  }

  // A state is stamped when it is written, `age` seconds back: a run may wait for its turn, and takes a while.
  function writeState(text, age, done) {
    var state = JSON.parse(text)
    state.time = Math.floor(Date.now() / 1000) - age
    writer.done = done
    writer.command = ["sh", "-c", 'printf %s "$1" >"$2.new" && mv "$2.new" "$2"', "sh", JSON.stringify(state),
                      root.spec.statePath]
    writer.running = true
  }

  function write() {
    if (root.spec.state) writeState(root.spec.state, root.spec.age, make)
    else make()
  }

  function make() {
    var props = { bar: api, moduleName: "harbor-initiative.pocketside", optionsDir: root.spec.optionsDir,
      statePath: root.spec.statePath, placedPath: root.spec.placedPath, settingsPath: root.spec.settingsPath }
    if (root.spec.command) props.phoneLinkCommand = root.spec.command
    root.props = props
    loader.setSource(root.spec.bar, props)
    if (!root.widget) {
      fail("the widget did not load")
      return later(1, begin)
    }
    var state = named("phoneState")
    if (root.spec.startLimit !== undefined) {
      state.startLimit = root.spec.startLimit
      state.wait.interval = state.startLimit
      state.wait.restart()
    }
    later(40, open)
  }

  function open() {
    if (root.spec.part === "panel") {
      root.widget.openPanel(false)
      if (root.spec.page) root.widget.page = root.spec.page
      if (root.spec.silencedOpen) root.widget.silencedOpen = true
    }
    if (root.spec.part === "menu") root.widget.openMenu()
    later(root.spec.wait || 90, layOut)
  }

  // The kit gives up the exclusive hold on the keys once the panel has them, and Hyprland leaves them with it;
  // the hidden desktop takes them away then, so here the panel keeps its hold.
  property var held: null
  Connections {
    target: root.held
    function onFocusPrimedChanged() { if (root.held.focusPrimed) root.held.focusPrimed = false }
  }

  // Keep the keyboard on a panel opened by a step, as a case that opens with the panel gets it.
  function holdFocus() {
    if (!root.widget || !root.widget.panelOpen) return
    var card = find(root.widget, function(n) {
      return n.loadedContent !== undefined && n.focusTarget !== undefined && n.mask !== undefined
    })
    if (card) {
      root.held = card
      card.focusPrimed = false
    }
  }

  // The whole contents are drawn and checked, not only what fits on a screen.
  function layOut() {
    var page = body()
    if (page && root.widget.panelOpen) {
      page.maxHeight = 2400
      var card = find(root.widget, function(n) { return n.loadedContent === page })
      if (card) {
        card.contentHeight = Qt.binding(function() { return card.fittedContentHeight(page.implicitHeight) })
        root.held = card
        card.focusPrimed = false
      }
      if (root.spec.moreId) page.moreId = root.spec.moreId
      if (root.spec.replyId) page.replyId = root.spec.replyId
    }
    later(60, next)
  }

  function next() {
    var steps = root.spec.steps || []
    if (root.step >= steps.length) return later(root.pressed ? 150 : 1, function() { root.quiet(root.settle) })
    // a step that only looks needs no mark in the stub log, and no wait
    if (["see", "gone", "is", "none", "somewhere", "nowhere", "loaded", "slots", "looks", "carries", "lines", "shows",
         "fits", "keysin", "speaks", "part", "focused"].indexOf(steps[root.step][0]) >= 0) return later(1, act)
    root.pressed = true
    quiet(function() { root.mark(root.step, function() { root.later(30, root.act) }) })
  }

  // The part of an option in this place, or null.
  function partOf(name, place) {
    var slot = find(root.widget, function(n) { return n.isOptionSlot === true && n.name === name && n.place === place })
    return slot ? slot.part : null
  }

  // held on the bar item by the desktop's own mouse; the item stands at these places of the window
  function holdDown(s) {
    var place = root.widget.mapToItem(null, 12, 12)
    pointer.done = function() { root.tries = 0; root.step += 1; later(300, next) }
    pointer.command = ["python3", "-I", Quickshell.env("PK_POINTER"), String(Math.round(place.x)),
                       String(Math.round(place.y))].concat(s.slice(1).map(String))
    pointer.running = true
  }

  function act() {
    var s = root.spec.steps[root.step], verb = s[0], word = s[1], pause = 60
    var item = null
    if (verb === "press") {
      item = pressable(word)
      if (!item) {
        if (root.tries++ < 5) return later(150, act)
        fail("nothing to press with " + JSON.stringify(word))
      } else if (typeof item.clicked === "function") item.clicked()
      else item.click()
    } else if (verb === "hit") {
      // a control invoked even while disabled: its handler and the bar's gate must still send nothing
      item = root.find(root.scope(), function(n) {
        if (n.visible !== true) return false
        if (typeof n.clicked !== "function" && typeof n.click !== "function") return false
        return n.text === word || n.name === word || n.label === word || n.tooltipText === word
      })
      if (!item) fail("nothing to hit with " + JSON.stringify(word))
      else if (typeof item.clicked === "function") item.clicked()
      else item.click()
    } else if (verb === "see" || verb === "gone") {
      var there = shownWith(word) !== null
      if (there !== (verb === "see")) {
        if (root.tries++ < 8) return later(150, act)
        fail((there ? "still shown: " : "not shown: ") + JSON.stringify(word))
      }
      pause = 10
    } else if (verb === "is") {
      var value = word === "turns" ? root.turns : root.widget[word]
      if (value === undefined && body()) value = body()[word]
      if (String(value) !== s[2]) {
        if (root.tries++ < 8) return later(150, act)
        fail(word + " is " + JSON.stringify(String(value)) + ", not " + JSON.stringify(s[2]))
      }
      pause = 10
    } else if (verb === "type") {
      item = find(scope(), function(n) {
        return n.visible === true && typeof n.cursorPosition === "number" && n.selectByMouse !== undefined
      })
      if (item) { item.forceActiveFocus(); item.text = word }
      else fail("no text field")
    } else if (verb === "key") {
      var target = scope()
      events(target).keyClick(word.length === 1 ? word.toUpperCase().charCodeAt(0) : Qt["Key_" + word],
                              s.length > 2 ? Qt[s[2] + "Modifier"] : Qt.NoModifier, -1)
    } else if (verb === "letter") {
      events(scope()).keyClickChar(word, Qt.NoModifier, -1)
    } else if (verb === "focus") {
      // walk down with the arrow until the row of this alert has the keyboard
      var page = body()
      page.forceActiveFocus()
      for (var i = 0; i < 40 && page.keyRow !== word; i++) events(page).keyClick(Qt.Key_Down, Qt.NoModifier, -1)
      if (page.keyRow !== word) fail("the keyboard did not reach " + word)
    } else if (verb === "state") {
      root.tries = 0
      root.step += 1
      return writeState(root.spec.states[word], 0, function() { later(300, next) })
    } else if (verb === "none") {
      if (pressable(word)) fail("can be pressed: " + JSON.stringify(word))
    } else if (verb === "nowhere") {
      var holds = said(word)
      if (holds) {
        if (root.tries++ < 5) return later(150, act)
        fail("still in the tree: " + JSON.stringify(word) + " in " + holds)
      }
    } else if (verb === "somewhere") {
      if (!said(word)) {
        if (root.tries++ < 8) return later(150, act)
        fail("nowhere in the tree: " + JSON.stringify(word))
      }
    } else if (verb === "tabto") {
      var list = body()
      list.forceActiveFocus()
      var at = function() { var f = list.Window.activeFocusItem; return f ? f.name : undefined }
      for (var t = 0; t < 60 && at() !== word; t++) events(list).keyClick(Qt.Key_Tab, Qt.NoModifier, -1)
      if (at() !== word) fail("Tab did not reach " + word)
    } else if (verb === "hold") {
      // With the panel open, its catcher gets the press and tells the bar's button: it takes a press on the bar for
      // one only once it has the keys for itself.
      if (root.widget.panelOpen && root.held) {
        var card = root.held
        root.held = null
        card.focusPrimed = true
      }
      return holdDown(s)
    } else if (verb === "onphoto") {
      // the keyboard on the photo of this number
      item = photoTiles()[word]
      if (item) item.forceActiveFocus()
      if (!item || !item.activeFocus) fail("the keyboard is on no photo " + word)
    } else if (verb === "holdkey") {
      // held down on the desktop's own keyboard, so that it repeats as a real key does
      pointer.done = function() { root.tries = 0; root.step += 1; later(300, next) }
      pointer.command = ["wtype", "-P", word, "-s", String(s[2]), "-p", word]
      pointer.running = true
      return
    } else if (verb === "focused") {
      // a window active focus item is there to receive Escape and the other keys
      var f = root.scope().Window.activeFocusItem
      var present = f !== null && f !== undefined
      if (String(present) !== word) fail("activeFocusItem present: " + present)
      pause = 10
    } else if (verb === "part") {
      // a property of an option's part: ["part", "name/Place", property, value]
      var at3 = word.split("/")
      item = partOf(at3[0], at3[1])
      var has = item ? String(item[s[2]]) : "not loaded"
      if (has !== s[3]) {
        if (root.tries++ < 8) return later(150, act)
        fail(word + " has " + s[2] + " " + has + ", not " + s[3])
      }
      pause = 10
    } else if (verb === "shows") {
      item = partOf(word, "Window")
      var is = item ? String(item.visible) : "not loaded"
      if (is !== s[2]) {
        if (root.tries++ < 8) return later(150, act)
        fail("the window of " + word + " is visible: " + is + ", not " + s[2])
      }
      pause = 10
    } else if (verb === "write") {
      // what a person types into the field "field" of an option's window
      var window = partOf(word, "Window")
      item = window ? find(window, function(n) { return n.objectName === "field" }) : null
      if (item) item.text = s[2]
      else fail("no field in the window of " + word)
    } else if (verb === "old") {
      // the service stops answering: the state it left is long past
      root.tries = 0
      root.step += 1
      return writeState(root.spec.states[word], 200, function() { later(300, next) })
    } else if (verb === "burst") {
      // presses one right after another, none waiting for the one before
      for (var b = 0; b < word.length; b++) {
        item = pressable(word[b])
        if (!item) fail("nothing to press with " + JSON.stringify(word[b]))
        else if (typeof item.clicked === "function") item.clicked()
        else item.click()
      }
    } else if (verb === "fits") {
      // what an option's part draws stays inside the height the bar gives it
      var bad = []
      root.nodesUnder(scope()).filter(function(n) { return n.isOptionSlot === true && n.drawn === true })
        .forEach(function(slot) {
          drawnUnder(slot).forEach(function(c) {
            if (c !== slot && c.visible === true && c.mapToItem(slot, 0, c.height).y > slot.height + 0.5)
              bad.push(slot.name + "/" + slot.place)
          })
        })
      if (bad.length) fail("drawn below its own height: " + bad.filter(function(v, i) { return bad.indexOf(v) === i }))
      pause = 10
    } else if (verb === "speaks") {
      // something on show is in the case's own language: a whole text of its catalogue
      var own = root.spec.own, spoken = root.find(scope(), function(n) {
        return n.visible === true && [n.text, n.label, n.title].some(function(w) { return own.indexOf(w) >= 0 })
      })
      if (!spoken) {
        if (root.tries++ < 8) return later(150, act)
        fail("nothing on show is in this language")
      }
      pause = 10
    } else if (verb === "keysin") {
      // the keyboard is in this option's part, or ("") in no part
      var at2 = body().Window.activeFocusItem, in_ = ""
      for (; at2 && !in_; at2 = at2.parent) if (at2.isOptionSlot === true) in_ = at2.name + "/" + at2.place
      if (in_ !== word) {
        if (root.tries++ < 8) return later(150, act)
        fail("the keyboard is in " + JSON.stringify(in_) + ", not " + JSON.stringify(word))
      }
      pause = 10
    } else if (verb === "carries") {
      // what a drag of this photo would hand over
      item = photoTiles()[word]
      var carried = item ? decodeURIComponent(String(item.Drag.mimeData["text/uri-list"])) : "no photo tile"
      if (carried !== s[2]) fail("a drag carries " + JSON.stringify(carried) + ", not " + JSON.stringify(s[2]))
    } else if (verb === "lines") {
      item = find(scope(), function(n) {
        return n.visible === true && typeof n.text === "string" && n.text.indexOf(word) === 0 && n.lineCount !== undefined
      })
      if (!item) fail("no text starting " + JSON.stringify(word))
      else if (item.lineCount > s[2]) fail("the text takes " + item.lineCount + " lines, more than " + s[2])
    } else if (verb === "looks") {
      // the timer that looks at an old or a fresh state again
      var old = named("phoneState").old
      if (!old.running || old.interval < 1000 || old.interval > 90000)
        fail("the state is not looked at again within 90 s: running " + old.running + ", " + old.interval)
    } else if (verb === "loaded" || verb === "slots") {
      var have = slots(verb === "loaded").join(" ")
      if (have !== word) {
        if (root.tries++ < 8) return later(150, act)
        fail(verb + ": " + JSON.stringify(have) + ", not " + JSON.stringify(word))
      }
      pause = 10
    } else if (verb === "bare") {
      // a slot made by hand, with this name: it loads nothing
      var made = Qt.createComponent(root.spec.bar.replace(/BarWidget\.qml$/, "OptionSlot.qml"))
        .createObject(holder, { name: word, place: s[2], optionsDir: root.spec.optionsDir, wanted: true })
      if (!made || made.part !== null) fail("a part was loaded for the name " + JSON.stringify(word))
      if (made) made.destroy()
    } else if (verb === "screen") {
      other.setSource(root.spec.bar, root.props)
      pause = 300
    } else if (verb === "lock" || verb === "unlock") {
      api.sessionLocked = verb === "lock"
      pause = 500
    } else if (verb === "wait") {
      pause = word
    } else if (verb === "row") {
      // the row of this alert, opened as a click on it opens it
      if (body().moreId !== word) body().toggleRow(word)
    } else if (verb === "mouse") {
      // the bar item itself: a click with either button
      events(root.widget).mouseClick(root.widget, 12, 12, word === "right" ? Qt.RightButton : Qt.LeftButton,
                                     Qt.NoModifier, -1)
      pause = 200
    } else if (verb === "menu") {
      root.widget.openMenu()
      pause = 150
    } else if (verb === "panel") {
      root.widget.openPanel(false)
      pause = 150
    } else if (verb === "close") {
      root.widget.close()
      pause = 150
    } else if (verb === "tap" || verb === "drag" || verb === "release") {
      item = photoTiles()[word]
      if (!item) fail("no photo tile " + word)
      // in the middle: an option may have a mark in a corner
      else if (verb === "tap")
        events(item).mouseClick(item, item.width / 2, item.height / 2, Qt.LeftButton, Qt.NoModifier, -1)
      else if (verb === "release") events(item).mouseRelease(item, 60, 60, Qt.LeftButton, Qt.NoModifier, -1)
      else {
        events(item).mousePress(item, 20, 20, Qt.LeftButton, Qt.NoModifier, -1)
        events(item).mouseMove(item, 60, 60, -1, Qt.LeftButton, Qt.NoModifier)
      }
    } else {
      fail("unknown step " + verb)
    }
    root.tries = 0
    root.step += 1
    later(pause, next)
  }

  // ---------- the check and the picture

  function scrolls(item, top) {
    for (var p = item.parent; p && p !== top; p = p.parent)
      if (p.contentY !== undefined && p.contentHeight > p.height + 1) return true
    return false
  }

  function audit(target) {
    var boxes = []
    var list = root.drawnUnder(target).filter(function(n) {
      return n.visible === true && typeof n.text === "string" && n.contentWidth !== undefined && n.text !== ""
        && n.opacity > 0
    })
    for (var i = 0; i < list.length; i++) {
      var t = list[i]
      var label = JSON.stringify(t.text.slice(0, 40))
      // An alert's words and a name are cut where they are long; a text field shows the end of what is typed.
      var mayCut = t.elide !== undefined && t.maximumLineCount !== undefined && t.cursorPosition === undefined
      if (t.truncated && !mayCut) console.log("AUDIT " + root.spec.name + " cut " + label)
      if (t.truncated && (root.spec.own || []).indexOf(t.text) >= 0)
        console.log("AUDIT " + root.spec.name + " cut off, the bar's own words " + label)
      if (t.contentWidth > t.width + 0.5 && t.wrapMode === Text.NoWrap && t.elide === Text.ElideNone)
        console.log("AUDIT " + root.spec.name + " wider " + label)
      if (t.contentHeight > t.height + 0.5 && t.cursorPosition === undefined)
        console.log("AUDIT " + root.spec.name + " taller " + label)
      var p = t.mapToItem(target, 0, 0)
      var w = t.width, h = t.height
      // a button's last glyph is laid on the edge, so its box may pass it by the glyph's own side space, which for
      // a full stop is a third of the size
      var side = Math.max(4, t.font.pixelSize / 3)
      // what a list scrolls to is below its edge, not outside the part
      var below = p.y + h > target.height + 0.5 && !scrolls(t, target)
      if (p.x < -side || p.y < -0.5 || p.x + w > target.width + side || below)
        console.log("AUDIT " + root.spec.name + " outside " + label + " at " + p.x + "," + p.y + " size " + w + "x" + h
                    + " in " + target.width + "x" + target.height)
      // a name laid over its picture's lower edge is not shown until pointed at
      if (t.parent && t.parent.opacity === 0) continue
      boxes.push({ x: p.x, y: p.y, w: w, h: h, label: label })
    }
    for (var a = 0; a < boxes.length; a++) {
      for (var b = a + 1; b < boxes.length; b++) {
        var A = boxes[a], B = boxes[b]
        var ix = Math.min(A.x + A.w, B.x + B.w) - Math.max(A.x, B.x)
        var iy = Math.min(A.y + A.h, B.y + B.h) - Math.max(A.y, B.y)
        if (ix > 2 && iy > 2) console.log("AUDIT " + root.spec.name + " overlap " + A.label + " " + B.label)
      }
    }
  }

  // The card around the panel's or the menu's contents: what the user sees, with its frame.
  function cardOf(item) {
    for (var p = item; p; p = p.parent) if (p.borderSpec !== undefined) return p
    return item
  }

  function settle() {
    var target = scope()
    if (!target) {
      fail("nothing to look at")
      return begin()
    }
    audit(target)
    if (!root.spec.out) return begin()
    var shot = target === root.widget ? target : cardOf(target)
    var asked = root.index
    // a window that is not drawn never answers: the run goes on, and says so
    later(3000, function() { root.fail("no answer for the picture"); root.begin() })
    shot.grabToImage(function(result) {
      if (asked !== root.index) return
      clock.stop()
      if (result.saveToFile(root.spec.out)) console.log("SHOT " + root.spec.name)
      else root.fail("the picture was not saved")
      root.begin()
    })
  }

  Component.onCompleted: later(200, begin)
}
