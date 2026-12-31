// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import "../../bar/Safe.js" as Safe

// The lock card: what the user sees when the phone is locked, drawn in the phone window's place. The bar loads it
// as the option's window; it shows only while the state's `lock.card` is set, so nothing of it is on screen at rest.
// It asks for work through `act`: the PIN goes in the input (standard input of pocketside), never in the arguments.
//
// The PIN is in one property, `secret`. It is emptied on Enter, on close, when the card goes, when the phone
// counts another wrong try, when this computer locks, and after 60 s without a key. Nothing here logs it.
FloatingWindow {
  id: card

  property var s: null
  property bool locked: false
  property var act: null
  readonly property var lock: s && s.lock ? s.lock : null
  readonly property string phoneName: s && s.phone && typeof s.phone.name === "string" ? s.phone.name : ""

  property string secret: ""
  // Enter was sent: typing waits until the state changes.
  property bool sent: false
  // Set when the card goes because the state changed: then nothing is asked (no "screen close").
  property bool gone: false
  property real now: Date.now() / 1000
  property int saidN: 0

  // The drawn part of the card (what a picture is taken of).
  readonly property Item keyboardView: keyboard

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // The keyboard belongs to the card while it is the active window: digits go here, not to the window below.
  // Deferred, as the shell does for its floating windows: the content must be there first.
  Component.onCompleted: Qt.callLater(function() { keyboard.forceActiveFocus() })

  readonly property string cardState: lock && lock.card ? lock.card : ""
  readonly property string kind: lock && lock.kind ? lock.kind : ""
  // Not known yet, a moment after the link came up: the number keys, by far the usual case.
  readonly property bool pinKeys: kind === "pin" || kind === ""
  readonly property bool textField: kind === "password"
  readonly property int n: lock && lock.n ? lock.n : 0
  readonly property int step: lock && lock.step ? lock.step : 0
  readonly property int secondsLeft: lock && lock.until ? Math.max(0, Math.ceil(lock.until - now)) : 0

  // What is drawn. A pattern asks on the phone, as a call or an unknown screen does.
  readonly property string shown: (cardState === "ask" || cardState === "wrong") && !(pinKeys || textField)
    ? "phone_only" : cardState
  readonly property bool typable: (shown === "ask" || shown === "wrong") && (pinKeys || textField) && !sent
  readonly property bool keysShown: pinKeys && (shown === "ask" || shown === "wrong" || shown === "wait" || shown === "opening")

  // Colours from the theme, moved only as far as needed to read at 4.5 to 1 (4.6 for rounding).
  readonly property color paper: Commons.Color.popups.background
  function rgb(c) { return Qt.rgba(c.r, c.g, c.b, 1) }
  readonly property color ink: rgb(Safe.readable(Commons.Color.popups.text, paper, 4.6))
  readonly property color dim: rgb(Safe.faded(Commons.Color.popups.text, paper, 4.6))
  readonly property color accent: rgb(Safe.readable(Commons.Color.accent, paper, 4.6))
  readonly property color urgent: rgb(Safe.readable(Commons.Color.urgent, paper, 4.6))
  readonly property color keyFill: rgb(Safe.mix(Commons.Color.popups.text, paper, 0.08))
  readonly property color keyPressed: rgb(Safe.mix(Commons.Color.popups.text, paper, 0.22))
  readonly property color keyInk: rgb(Safe.readable(Commons.Color.popups.text, keyFill, 4.6))
  readonly property color keyInkPressed: rgb(Safe.readable(Commons.Color.popups.text, keyPressed, 4.6))
  // The keys while typing is off: a paler fill, the words still read at 4.5 to 1 on it.
  readonly property color keyFillOff: rgb(Safe.mix(Commons.Color.popups.text, paper, 0.04))
  readonly property color keyInkOff: rgb(Safe.readable(Commons.Color.popups.text, keyFillOff, 4.6))
  readonly property color goFill: accent
  readonly property color goInk: rgb(Safe.pole(accent))

  readonly property string askText: {
    if (shown === "ask" && lock && lock.failed) return strings.t("lock.failed")
    if (shown === "ask") return textField ? strings.t("lock.askPassword") : strings.t("lock.ask")
    if (shown === "wrong") return strings.t("lock.wrong")
    if (shown === "wait") return strings.t("lock.wait")
    if (shown === "opening") return strings.t("lock.opening")
    if (shown === "phone_only") return strings.t("lock.phone_only")
    if (shown === "asleep") return strings.t("lock.asleep")
    return ""
  }

  readonly property string help: {
    if (shown === "ask" || shown === "wrong") {
      if (lock && lock.for === "alert") return strings.t("lock.alert")
      if (lock && lock.why === "restart") return strings.t("lock.restart")
      if (lock && lock.why === "days") return strings.t("lock.days")
      return strings.t("lock.help")
    }
    if (shown === "wait") return strings.t("lock.waitHelp").arg(secondsLeft)
    return ""
  }

  // The window title is the fixed name the desktop's window rules match: only a card the user asked for takes the
  // keyboard; one that came by itself says " is back" and stays behind.
  readonly property bool alone: lock !== null && lock.alone === true
  title: alone ? "Pocketside lock is back" : "Pocketside lock"
  visible: !locked && !gone && s !== null && lock !== null && cardState !== ""
  implicitWidth: 414
  implicitHeight: 896
  color: paper

  // A state change ends a wrong try and a send: typing is ready again, and the field is empty.
  // The keyboard is taken again with each change: typing is ready for it.
  onCardStateChanged: {
    secret = ""
    sent = false
    note = ""
    waking = false
    gone = false
    keyboard.forceActiveFocus()
  }
  // An answer that came so fast that "Opening..." was never seen here: the state looks the same, but typing is ready.
  onStepChanged: { sent = false; waking = false }
  // Another wrong try: the dots go and the card says so again.
  onNChanged: { secret = ""; sent = false; keyboard.forceActiveFocus() }
  // A locked computer shows nothing and keeps nothing typed in the field.
  onLockedChanged: if (locked) { secret = ""; sent = false; note = ""; waking = false }

  // What was sent was not taken (no such card any more, the service away): typing is ready again, and the
  // sentence stands in the help line until the next key or state. A taken PIN changes the state instead.
  property string note: ""
  function refused(sentence) {
    sent = false
    waking = false
    note = sentence || ""
  }
  readonly property var said: lock ? lock.said : null
  onSaidChanged: {
    if (!locked && said && said.n !== saidN) {
      saidN = said.n
      refused(said.text)
    }
  }

  // Once, until the card changes: a double click is one click.
  property bool waking: false
  function wake() {
    if (waking) return
    waking = true
    if (card.act) card.act(["unlock", "wake"], "")
  }

  // Closed by the user (Esc): "screen close" is asked once, then the window is hidden. The bar takes the card away
  // when the phone's state says so; `gone` keeps a second close from asking again.
  function dismiss() {
    if (gone) return
    gone = true
    secret = ""
    if (card.act) card.act(["screen", "close"], "")
  }

  // The colour of the key "1" as drawn: the test checks that typing on the keyboard does not light a key up.
  readonly property string keyOneColor: {
    for (var i = 0; i < keys.children.length; i++)
      if (keys.children[i].modelData === "1") return String(keys.children[i].color)
    return ""
  }

  // How the request line is drawn, for the test: full again after "Opening...".
  readonly property real askOpacity: requestText.opacity

  // How tall the drawn content is: the test checks that it fits the window at every text size.
  readonly property real stackHeight: stack.height * stack.scale
  readonly property real stackWidth: stack.width * stack.scale

  // Enter: the PIN goes on standard input; the field is emptied at once and typing waits for the state.
  function send() {
    if (!typable) return
    var pin = secret
    secret = ""
    sent = true
    keyTimer.stop()
    if (card.act) card.act(["unlock"], pin)
    pin = ""
  }

  function add(ch) {
    if (!typable || secret.length >= 32) return
    if (pinKeys && !/^[0-9]$/.test(ch)) {
      if (alone && ch >= " ") unsettle()     // words: still not meant for this card, and the digits before them neither
      return
    }
    if (!pinKeys && (ch < " " || ch > "~")) return
    note = ""
    secret = secret + ch
  }

  // A card that came by itself, over a phone window with the keyboard: what is still being typed was meant for the
  // phone's window. The keyboard counts after a pause; keys drawn on the card count at once.
  property bool settled: false
  property bool swallowed: false          // said on the card, or somebody quick would miss their digits
  function unsettle() {
    settled = false
    settle.restart()
    if (shown !== "ask" && shown !== "wrong") return
    swallowed = true
    secret = ""
    note = strings.t("lock.pause")
  }
  Timer {
    id: settle
    interval: card.swallowed ? 1000 : 700
    running: true
    onTriggered: { card.settled = true; card.swallowed = false }
  }

  // One key from the keyboard: digits, Backspace, Enter, Esc. A sleeping phone takes Enter and Space.
  function keyPress(key, text) {
    if (alone && !settled && key !== Qt.Key_Escape) { unsettle(); return }
    keyTimer.restart()
    if (key === Qt.Key_Escape) { dismiss(); return }
    // Only what means "go on": half of a shortcut (Super alone) must not wake the phone, which may then open by itself.
    if (shown === "asleep" || shown === "phone_only") {
      if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space) wake()
      return
    }
    if (!typable) return
    if (key === Qt.Key_Backspace) { secret = secret.slice(0, -1); return }
    if (key === Qt.Key_Return || key === Qt.Key_Enter) { send(); return }
    if (text && text.length === 1) add(text)
  }

  function press(key) {
    keyTimer.restart()
    if (key === "go") send()
    else if (key === "back") secret = secret.slice(0, -1)
    else add(key)
  }

  // The PIN is forgotten after 60 s without a key (a test may shorten it).
  property int forgetMs: 60000

  Timer {
    id: keyTimer
    interval: card.forgetMs
    running: card.secret !== ""
    repeat: false
    onTriggered: card.secret = ""
  }

  // The count down: it runs only while the wait shows.
  Timer {
    interval: 1000
    running: card.shown === "wait"
    repeat: true
    triggeredOnStart: true
    onTriggered: card.now = Date.now() / 1000
  }

  // Closing by the user (Super + W, Esc) asks for "screen close"; the card going because the state changed does not.
  onClosed: if (!gone) { gone = true; secret = ""; if (card.act) card.act(["screen", "close"], "") }
  Component.onDestruction: { gone = true; secret = "" }

  // Keyboard: digits, Backspace, Enter, Esc. Keys the card does not take are not passed on.
  Item {
    id: keyboard
    anchors.fill: parent
    focus: true

    // The card's paper, under everything: also what a picture of the card is taken from.
    Rectangle { anchors.fill: parent; color: card.paper }

    Keys.onPressed: function(e) {
      e.accepted = true
      if (e.isAutoRepeat && e.key !== Qt.Key_Backspace) return     // a key held a little long is one digit
      card.keyPress(e.key, e.text)
    }

    // A sleeping phone: a click anywhere asks for it to wake. "Unlock it on the phone": it looks again, a call may be over.
    MouseArea {
      anchors.fill: parent
      enabled: card.shown === "asleep" || card.shown === "phone_only"
      onPressed: card.wake()
    }

    Column {
      id: stack
      anchors.horizontalCenter: parent.horizontalCenter
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(14)
      width: Math.max(300, Math.min(360, parent.width - Style.space(40)))
      // In a phone window that the user made small everything gets smaller, nothing is cut off.
      scale: Math.min(1, (parent.width - 16) / width, (parent.height - 16) / Math.max(1, height))

      Text {
        anchors.horizontalCenter: parent.horizontalCenter
        text: "\u{F033E}"
        textFormat: Text.PlainText
        font.family: Style.font.family
        font.pixelSize: Style.font.displayLarge * 1.5
        color: card.shown === "wrong" || card.shown === "wait" ? card.urgent
          : card.shown === "asleep" ? card.dim : card.accent
      }

      Text {
        anchors.horizontalCenter: parent.horizontalCenter
        // asleep need not be locked
        text: (card.shown === "asleep" ? strings.t("lock.name") : strings.t("lock.title")).arg(card.phoneName)
        textFormat: Text.PlainText
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
        color: card.dim
      }

      Text {
        id: requestText
        width: stack.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: card.askText
        textFormat: Text.PlainText
        font.family: Style.font.family
        font.pixelSize: Style.font.heading
        font.bold: true
        color: card.ink
        // The opening's words move a little, the only motion here; none when the user's animations are off.
        // Not on `opacity` itself: a stopped animation leaves its last value, and the next words would stay pale.
        property real pulse: 1
        opacity: moving ? pulse : 1
        readonly property bool moving: card.shown === "opening" && Style.duration(900) > 0
        SequentialAnimation on pulse {
          running: requestText.moving
          loops: Animation.Infinite
          NumberAnimation { to: 0.4; duration: Style.duration(450) }
          NumberAnimation { to: 1; duration: Style.duration(450) }
        }
      }

      Text {
        width: stack.width
        visible: text !== ""
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        // While the keys show, the line keeps its place, empty or not: the keys must not move under a finger.
        text: card.note || card.help || (card.keysShown ? " " : "")
        textFormat: Text.PlainText
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        color: card.dim
      }

      // The digits, as dots only: the PIN itself is never drawn. A password gets a field around its dots.
      Item {
        id: field
        width: stack.width
        visible: card.pinKeys || card.textField
        height: Math.max(Style.space(20), dots.height + (card.textField ? Style.space(16) : 0))

        Rectangle {
          anchors.fill: parent
          visible: card.textField
          radius: Style.space(8)
          color: "transparent"
          border.width: Math.max(1, Style.space(1))
          border.color: card.shown === "wrong" ? card.urgent : card.accent
        }

        Flow {
          id: dots
          anchors.horizontalCenter: parent.horizontalCenter
          anchors.verticalCenter: parent.verticalCenter
          // As wide as its dots, so that they stand in the middle; a second row after twelve.
          readonly property int fit: Math.floor((field.width - Style.space(24) + spacing) / (Style.space(12) + spacing))
          readonly property int inRow: Math.max(1, Math.min(12, fit, card.secret.length))
          width: Style.space(12) * inRow + Style.space(10) * (inRow - 1)
          spacing: Style.space(10)
          Repeater {
            model: card.secret.length
            Rectangle {
              width: Style.space(12)
              height: Style.space(12)
              radius: height / 2
              color: card.ink
            }
          }
        }
      }

      // The drawn keys. They light up only when a finger or the mouse presses them, never for the keyboard.
      Grid {
        id: keys
        anchors.horizontalCenter: parent.horizontalCenter
        visible: card.keysShown
        columns: 3
        spacing: 14
        Repeater {
          model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "back", "0", "go"]
          Rectangle {
            id: key
            required property string modelData
            readonly property bool go: modelData === "go"
            readonly property bool back: modelData === "back"
            readonly property string value: go ? "go" : back ? "back" : modelData
            width: 78
            height: 78
            radius: 39
            color: !card.typable || card.swallowed ? card.keyFillOff
              : go ? card.goFill : tap.pressed ? card.keyPressed : card.keyFill

            Text {
              anchors.centerIn: parent
              text: key.go ? "\u{F0054}" : key.back ? "\u{F006E}" : key.modelData
              textFormat: Text.PlainText
              font.family: Style.font.family
              font.pixelSize: key.go || key.back ? Style.font.heading : Style.font.display
              color: !card.typable || card.swallowed ? card.keyInkOff
                : key.go ? card.goInk : tap.pressed ? card.keyInkPressed : card.keyInk
            }

            // Not a MouseArea: that one takes one finger at a time, and quick thumbs overlap. A finger that slides
            // off before it lifts types nothing.
            TapHandler {
              id: tap
              enabled: card.typable
              gesturePolicy: TapHandler.WithinBounds
              onTapped: card.press(key.value)
            }
          }
        }
      }
    }
  }
}
