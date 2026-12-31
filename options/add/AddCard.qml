// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "../../bar/Safe.js" as Safe
import "Add.js" as Add
import "Say.js" as Say
import "Do.js" as Do

// Quick add: one line to type in, and under it in full what will be made on the phone. Enter makes exactly that.
// Do.js takes a doing (a closed list of things the phone does at once); else Say.js writes a spoken line as a typed one
// and Add.js reads it. The service sends it. The words are only here and on their way: never in a program's
// arguments, a file or a log. The bar loads it as the option's window, only while the option is ready.
PanelWindow {
  id: card

  // The state and what the bar gives a window part. `add` is the state's own key, present only while ready.
  property var s: null
  property bool locked: false
  property var act: null
  readonly property var add: s && s.add ? s.add : null
  // The computer's clock; a test sets its own.
  property var clock: function() { return new Date() }
  readonly property string away: s && s.phone && s.phone.connected ? strings.t("add.old") : strings.t("add.away")
  // A window part asks the panel for its actions after the card goes.
  signal toPanel(string what, var args, string input)
  // Open until closed or the option is no longer ready; hidden while this computer is locked.
  property bool wanted: false
  property int lastOpen: 0

  // A press that is on its way: its number, or 0. A doing on its way: doingNow.
  property int waiting: 0
  property int unsure: 0                // the last press that ended with a sentence: its number
  property bool doingNow: false
  // A sentence over the line: Enter only takes it away, so that nothing is made which was not seen.
  property string note: ""
  property bool unread: false          // it came while the card was closed
  property string hand: ""             // a kind picked by hand; "" is the line's own reading (a doing if it is one)
  property var doingWords: null        // the doing the typed words make, whatever kind is picked: its chip stays
  property string named: ""
  property var read: ({ kind: "reminder", ready: false, line: "", order: null, doing: null })
  readonly property var kinds: ["reminder", "timer", "alarm", "event", "note"]
  readonly property var chips: ["reminder", "timer", "alarm", "event", "note", "act"]
  readonly property int shift: add ? add.shift : 0
  readonly property alias text: field.text
  readonly property bool tooLong: Add.bytes(Add.clean(field.text)) > 4000
  readonly property Item cardView: paper
  // the grey example: another one at each opening, six in turn
  property int example: 0
  // Enter is held for a moment after a paste or a burst of typing (see grew())
  property int lastLen: 0
  property var burst: []                // when each of the last 8 letters came
  property bool againShown: false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WlrLayershell.namespace: "pocketside-add"
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
  anchors { top: true; bottom: true; left: true; right: true }
  color: "transparent"
  exclusionMode: ExclusionMode.Ignore
  visible: wanted && !locked && s !== null

  function open() {
    if (!unread) note = ""
    unread = false
    if (!wanted && !waiting && !doingNow) { hand = ""; named = "" }
    example = (example + 1) % 6
    if (!waiting && !doingNow) look()
    if (!add && !waiting && note === "" && !read.doing) note = away
    wanted = true
    Qt.callLater(function() { field.forceActiveFocus(); field.selectAll() })
  }

  function keyPress(key, text, modifiers, autoRepeat) {
    if (key === Qt.Key_Escape) { close(); return true }
    if (key === Qt.Key_Return || key === Qt.Key_Enter) { if (!autoRepeat) send(); return true }
    if (key === Qt.Key_Tab) { step(modifiers & Qt.ShiftModifier ? -1 : 1); return true }
    if (key === Qt.Key_Backtab) { step(-1); return true }
    return false
  }

  function close() {
    // the answer is still to come: if it is a no, the service says it in a pop-up
    if (wanted && waiting && card.act) card.act(["add", "closed"], "", null)
    wanted = false
    note = ""
    doingNow = false
  }

  // Hidden while this computer is locked; the typed line stays in memory and is there again after unlock.
  onLockedChanged: {
    if (locked) {
      waiting = 0
      doingNow = false
      patience.stop()
      doingPatience.stop()
      hold.stop()
      againShown = false
    } else if (wanted) {
      look()
    }
  }

  // Opens when the state's opening count goes up; closes when the option is no longer ready.
  onAddChanged: {
    if (!add) {
      if (locked) return
      if (waiting) failed(strings.t("add.unsure"))
      else if (wanted) close()
      return
    }
    if (add.open > lastOpen) {
      lastOpen = add.open
      open()
    }
    if (note === strings.t("add.away") || note === strings.t("add.old")) note = ""
    if (!waiting) {
      // "No answer", and then it came after all: nothing is left to do here. A line touched since then is another one.
      if (add.step === "done" && add.n === unsure && note === strings.t("add.unsure")) {
        unsure = 0; note = ""; field.text = ""; close()
      }
      return
    }
    if (add.n < waiting) return
    if (add.step === "failed") failed(add.text)
    else if (add.step === "done") {
      waiting = 0
      patience.stop()
      field.text = ""
      close()
    }
  }

  // The phone's wall time: the world's time and how far the phone's zone is from it, so that the computer's own
  // clock changes have no part in it.
  function now() {
    var d = clock()
    d = new Date(d.getTime() + (add && add.offset !== null ? add.offset : -d.getTimezoneOffset()) * 60000)
    return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, day: d.getUTCDate(),
      hour: d.getUTCHours(), minute: d.getUTCMinutes(), second: d.getUTCSeconds() }
  }

  // What Do.js is told about the phone and this computer's clock; null while the service is not there.
  function here() {
    if (!s) return null
    var d = clock(), p = s.phone || {}
    return { date: d, zoneDiffers: !!add && add.offset !== null && add.offset !== -d.getTimezoneOffset(),
      phone: p.connected === true, battery: p.battery === undefined ? null : p.battery,
      charging: p.charging === true, locked: p.locked !== false,
      paused: s.paused_until === undefined ? null : s.paused_until, ready: s.ready || [] }
  }

  // a key of Do.js with its arguments, as the strings say it; plain text is kept
  function say(x) {
    if (x === null || x === undefined) return ""
    if (typeof x !== "object") return String(x)
    var t = strings.t(x.key)
    for (var i = 0; x.args && i < x.args.length; i++) t = t.arg(say(x.args[i]))
    return t
  }

  // Reads the line again: at every key, at a new minute, and once more at Enter. A doing comes first, then the line is
  // said as a typed one (Say.js), read by Add.js; a note is made from the text as typed.
  function look() {
    var typed = field.text.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, " "), fact = here()
    var said = Say.plain(typed, now()), plain = said.text
    var d = fact ? Do.order(typed, fact, said.stop ? "" : plain) : null
    doingWords = d
    if (d) { said = null; plain = typed }
    // a kind picked by hand holds until the words name another one
    var word = Add.names(plain)
    if (word !== "" && word !== named) hand = ""
    named = word
    if (d && hand === "") return setRead({ kind: "", ready: d.ready, line: say(d.line), order: null, doing: d })
    setRead(Say.read(typed, now(), hand, Add.understand, said))
  }
  function setRead(r) { r.doing = r.doing || null; read = r }

  function pick(kind) {
    if (waiting || doingNow) return
    hand = kind
    note = ""
    look()
    field.forceActiveFocus()
  }

  // the line's own reading again: the doing, when the words make one
  function pickAct() {
    if (waiting || doingNow) return
    hand = ""
    note = ""
    look()
    field.forceActiveFocus()
  }

  // Tab goes round the five kinds and, while a doing is the line, its own chip last
  function step(by) {
    var list = doingWords ? chips : kinds, cur = read.doing ? list.length - 1 : list.indexOf(read.kind)
    var next = list[(cur + by + list.length) % list.length]
    if (next === "act") pickAct(); else pick(next)
  }

  readonly property string extra: read.doing && read.doing.help ? say(read.doing.help) : ""

  readonly property string line: {
    if (note !== "") return note
    if (doingNow) return strings.t("do.doing")
    if (waiting) return strings.t("add.sending")
    if (field.text.trim() === "") return strings.t("add.help")
    if (tooLong) return strings.t("add.long")
    return read.line + (read.ready && shift !== 0 && !read.doing && read.kind !== "timer" && read.kind !== "note" ? " " + strings.t("add.zone") : "")
  }

  function send() {
    if (note !== "") { note = ""; look(); reading.restart(); return }
    if (reading.running || waiting || doingNow) return
    // a paste or a burst of typing: Enter does nothing but say so
    if (hold.running) { againShown = true; again.restart(); return }
    if (!read.doing && !add) { note = away; return }
    var before = read.line
    look()
    // the time in it has passed, or a new minute has begun: the new line is seen first
    if (!read.ready || read.line !== before || tooLong) return
    if (read.doing) return sendDoing(read.doing)
    if (!read.order) return
    waiting = add.n + 1
    patience.restart()
    if (card.act) card.act(["add"], JSON.stringify({ order: read.order, line: read.line }), function(code, sentence) {
      if (code !== 0) failed(sentence)
    })
  }

  // A doing: "close" waits for the answer with the card up; "photos" and "first" close the card and go on (the bar
  // does them). `status` sends nothing: Enter closes, as Esc does.
  function sendDoing(d) {
    if (d.args === null) return close()
    if (d.after === "close") {
      doingNow = true
      doingPatience.restart()
      if (card.act) card.act(d.args, d.input, doingDone)
      return
    }
    close()
    field.text = ""
    card.toPanel(d.after, d.args, d.input)
  }

  function doingDone(code, sentence) {
    if (!doingNow) return                // the card closed meanwhile: a no is the bar's own notice
    doingNow = false
    doingPatience.stop()
    if (code === 0) { field.text = ""; close(); return }
    note = sentence || strings.t("add.failed")
    unread = !visible
  }

  function failed(sentence) {
    if (!waiting) return
    unsure = waiting
    waiting = 0
    patience.stop()
    note = sentence || strings.t("add.failed")
    unread = !visible
  }

  // the service did not answer in time
  function gaveUp() {
    if (waiting) return failed(strings.t("add.unsure"))
    if (!doingNow) return
    doingNow = false
    doingPatience.stop()
    note = strings.t("do.unsure")
    unread = !visible
  }


  // A double tap at a warning takes it away and does no more.
  Timer { id: reading; interval: 1000 }

  // The service answers within 8 s; if it is gone there is no answer at all. A doing gives up a little sooner than
  // the bar's own 10 s limit, so that its own sentence stands ("No answer.") and not the bar's.
  Timer { id: patience; interval: 10000; onTriggered: card.gaveUp() }
  Timer { id: doingPatience; interval: 9500; onTriggered: card.gaveUp() }

  // Enter waits for 0.7 s after a paste (4 letters or more at once) or 8 letters within 0.3 s; "Enter again" says so.
  Timer { id: hold; interval: 700 }
  Timer { id: again; interval: 1500; onTriggered: card.againShown = false }
  function grew(len) {
    var added = len - lastLen, t = Date.now()
    lastLen = len
    if (added <= 0) return
    var last = burst.slice()
    for (var i = 0; i < Math.min(added, 8); i++) last.push(t)
    burst = last.slice(-8)
    if (added >= 4 || (burst.length === 8 && t - burst[0] <= 300)) { hold.restart(); againShown = false }
  }

  // "in 20 min" is a new time with each minute, and from its half on the next one.
  readonly property bool ticking: visible && !waiting && !doingNow
  onTickingChanged: if (ticking) beat(); else minute.stop()
  function beat() {
    minute.interval = Math.max(200, 30050 - (clock().getTime() % 30000))
    minute.restart()
  }
  Timer { id: minute; onTriggered: { card.look(); card.beat() } }

  readonly property color back: Commons.Color.menu.background
  function rgb(c) { return Qt.rgba(c.r, c.g, c.b, 1) }
  readonly property color ink: rgb(Safe.readable(Commons.Color.menu.text, back, 4.6))
  readonly property color dim: rgb(Safe.faded(Commons.Color.menu.text, back, 4.6))
  readonly property color accent: rgb(Safe.readable(Commons.Color.accent, back, 4.6))
  readonly property color urgent: rgb(Safe.readable(Commons.Color.urgent, back, 4.6))
  readonly property color onAccent: rgb(Safe.pole(accent))
  readonly property color chipFill: rgb(Safe.mix(Commons.Color.menu.text, back, 0.08))

  Rectangle { anchors.fill: parent; color: Commons.Color.menu.scrim }
  MouseArea { anchors.fill: parent; onClicked: card.close() }

  BorderSurface {
    id: paper
    width: Math.min(Style.space(520), card.width - Style.gapsOut * 2)
    height: content.implicitHeight + Style.spacing.panelPadding * 2
    anchors.horizontalCenter: parent.horizontalCenter
    // the top stays where it is when the line below needs a second row
    y: Math.round(Math.max(Style.gapsOut, (card.height - Style.space(140)) / 3))
    radius: Style.cornerRadius
    color: card.back
    borderSpec: Border.surfaceSpec("menu", "border", Commons.Color.menu.border, Math.max(1, Style.space(2)))
    padding: Style.spacing.panelPadding

    MouseArea { anchors.fill: parent }

    Column {
      id: content
      x: Style.spacing.panelPadding
      y: Style.spacing.panelPadding
      width: parent.width - Style.spacing.panelPadding * 2
      spacing: Style.space(12)

      Item {
        width: parent.width
        height: field.implicitHeight + Style.space(4)

        TextInput {
          id: field
          anchors.fill: parent
          verticalAlignment: TextInput.AlignVCenter
          clip: true
          focus: true
          readOnly: card.waiting !== 0 || card.doingNow
          maximumLength: 4001
          color: card.ink
          selectionColor: card.accent
          selectedTextColor: card.onAccent
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.heading
          Accessible.name: strings.t("add.name")
          onTextChanged: { card.note = ""; card.grew(text.length); card.look() }
          Keys.priority: Keys.BeforeItem
          Keys.onPressed: function(e) {
            if (card.keyPress(e.key, e.text, e.modifiers, e.isAutoRepeat)) e.accepted = true
          }
        }
        Text {
          anchors.fill: field
          verticalAlignment: Text.AlignVCenter
          visible: field.text === "" && field.preeditText === ""
          elide: Text.ElideRight
          textFormat: Text.PlainText
          text: strings.t("add.example." + card.example)
          color: card.dim
          font: field.font
        }
      }

      Flow {
        width: parent.width
        spacing: Style.space(6)
        Repeater {
          model: card.chips
          delegate: Rectangle {
            id: chip
            required property string modelData
            readonly property bool isAct: modelData === "act"
            readonly property bool on: isAct ? card.read.doing !== null : card.read.kind === modelData && field.text.trim() !== ""
            visible: !isAct || card.doingWords !== null
            width: name.implicitWidth + Style.space(20)
            height: name.implicitHeight + Style.space(12)
            radius: height / 2
            color: on ? card.accent : card.chipFill
            Text {
              id: name
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: chip.isAct ? (card.doingWords ? strings.t("add.act." + card.doingWords.act) : "") : strings.t("add.kind." + chip.modelData)
              color: chip.on ? card.onAccent : card.ink
              font.family: Style.font.menuFamily
              font.pixelSize: Style.font.body
            }
            TapHandler { onTapped: chip.isAct ? card.pickAct() : card.pick(chip.modelData) }
          }
        }
        Text {
          visible: card.againShown
          textFormat: Text.PlainText
          text: strings.t("add.again")
          color: card.urgent
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.body
        }
      }

      Text {
        id: said
        width: parent.width
        wrapMode: Text.Wrap
        maximumLineCount: 4
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: card.line
        color: card.note !== "" ? card.urgent : card.read.ready && !card.waiting && !card.doingNow && !card.tooLong && field.text.trim() !== "" ? card.ink : card.dim
        font.family: Style.font.menuFamily
        font.pixelSize: Style.font.subtitle
      }
      Text {
        visible: card.extra !== "" && card.note === "" && !card.waiting && !card.doingNow
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: card.extra
        color: card.dim
        font.family: Style.font.menuFamily
        font.pixelSize: Style.font.body
      }
    }
  }
}
