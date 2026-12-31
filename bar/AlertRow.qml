// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe

// One alert: the app's icon, who it is from, when, and what it says. A click, a tap or Enter opens it, one row
// at a time, with what can be done: reply, open on the phone, silence the app, clear. A login code has its
// button on the row at all times. The reply's rules live here, with the row they belong to.
Item {
  id: alertItem

  required property string modelData
  required property var panel

  readonly property var note: panel.byId(panel.running ? panel.s.alerts : [], modelData, panel.noAlert)
  // a login code: the state says only that it is one, and the service's "alert code" puts it on the clipboard
  readonly property bool hasCode: note.code === true && panel.has("alerts") && panel.s.on.codes === true
  readonly property bool opened: panel.moreId === modelData || panel.replyId === modelData
  readonly property bool canReply: note.reply && panel.has("replies")
  readonly property bool replying: panel.replyId === modelData && (canReply || unsure)
  readonly property bool isAlertRow: true
  readonly property bool hot: panel.keyRow === modelData || (hover.hovered && panel.keyRow === "")
  readonly property color dim: panel.ink.dim
  readonly property real textX: Style.space(42)
  // half of what stands between one row and the next
  readonly property real edge: Style.space(4)

  implicitHeight: ground.height
  height: implicitHeight

  // Options may add a mark before the title and a button to the row's line of buttons (AlertItem.qml).
  readonly property var extras: panel.places.AlertItem || []
  property var marks: []
  function setMark(option, slot) {
    var part = slot.part, rest = marks.filter(function(m) { return m.option !== option })
    if (part !== null && part.mark) rest.push({ option: option, slot: slot })
    rest.sort(function(a, b) { return extras.indexOf(a.option) - extras.indexOf(b.option) })
    marks = rest
  }
  // Read live so that a part's markWord follows its item's mark without a part change.
  readonly property string markWords: {
    var out = []
    for (var i = 0; i < marks.length; i++) {
      var slot = marks[i].slot, part = slot ? slot.part : null
      if (part === null || !part.mark) continue
      var word = typeof part.markWord === "string" ? Safe.str(part.markWord, 80) : ""
      if (word !== "") out.push(word)
    }
    return out.join(", ")
  }

  // what the row does, for its buttons and the panel's keys
  function click() { panel.toggleRow(modelData) }
  function takeFocus() { head.forceActiveFocus() }
  function clear() { if (note.clear) panel.act(["alert", "clear", modelData, note.seen || "-"]) }
  function copy() {
    if (!hasCode) return
    copied = true
    panel.act(["alert", "code", modelData])
  }
  function reply() {
    if (!canReply) return
    if (panel.replyId !== modelData) toggleReply()
    else replyField.forceActiveFocus()
  }

  property bool copied: false
  Timer {
    running: alertItem.copied
    interval: 2000
    onTriggered: alertItem.copied = false
  }

  // A double press is one. The bar item closes the panel once the service has taken it, so that the
  // keyboard is the phone window's.
  property real openedAt: 0
  function openOnPhone() {
    if (!note.open) return
    if (Date.now() - openedAt < 2000) return
    openedAt = Date.now()
    panel.moreId = ""
    panel.act(["alert", "open", modelData, note.seen || "-"])
  }

  function toggleReply() {
    panel.replyId = panel.replyId === modelData ? "" : modelData
    if (panel.replyId !== "") {
      panel.moreId = modelData
      replyField.forceActiveFocus()
    }
  }

  // Locked from the press until the state answers, so that a second Enter sends nothing twice.
  property bool asked: false
  readonly property bool busy: asked || note.status === "sending"
  readonly property int tried: note.tried       // the state has seen our reply: its status says the rest
  onTriedChanged: asked = false
  readonly property bool offPhone: note.refused === "gone"
  // more than the service takes: nothing is cut, and nothing is sent
  readonly property bool tooLong: panel.replyId === modelData && replyField.text.length > 2000
  // The chat is no longer certain while its field holds text: the text stays, and cannot be sent.
  readonly property bool unsure: !canReply && panel.replyId === modelData && replyField.text !== ""
  readonly property bool stale: panel.replyId === modelData && canReply && panel.replySeen !== note.seen
  readonly property bool checked: panel.replyId === modelData && panel.checkedAt > 0
  // sent to a service that has restarted since: whether it went, nothing here can say
  readonly property bool unknown: {
    panel.discarded
    var d = panel.memory.drafts[modelData]
    return !!d && !!d.sent && d.run !== panel.s.run
  }
  onUnknownChanged: if (unknown) asked = false     // no answer is coming
  Timer {                                 // no answer at all does not lock for good
    running: alertItem.asked
    interval: 8000
    onTriggered: alertItem.asked = false
  }
  Connections {                           // the command itself failed: its sentence is at the top
    target: alertItem.panel
    function onNoticeChanged() {
      if (alertItem.panel.notice !== "") { alertItem.asked = false; alertItem.openedAt = 0; alertItem.copied = false }
    }
  }

  // Confirmed: the text has done its work.
  readonly property int confirmed: note.sent || 0
  function settle() {
    var d = panel.memory.drafts[modelData]
    if (!d || !d.sent || confirmed <= d.base) return
    var same = d.text === d.sent
    d.sent = ""
    if (!same) return                   // something new was typed meanwhile
    delete panel.memory.drafts[modelData]
    panel.discarded++
    // the row takes the keyboard: a field that has closed must not go on taking what is typed
    if (panel.typingId === modelData) takeFocus()
    replyField.text = ""
    if (panel.replyId === modelData) { panel.replyId = ""; panel.editing = false }
  }
  onConfirmedChanged: settle()
  Component.onCompleted: {                // the panel was closed and opened while a reply was on its way
    var d = panel.memory.drafts[modelData]
    asked = !!d && d.at !== undefined && d.run === panel.s.run && Date.now() - d.at < 8000 && confirmed <= d.base
    settle()
  }
  // The field goes by itself (the alert left, the state is old, the computer locked, Reply was withdrawn)
  // while it, or its Send or Cancel, has the keyboard.
  onReplyingChanged: if (!replying && panel.typingId === modelData) panel.park(modelData)
  Component.onDestruction: {
    if (!panel) return
    if (panel.typingId === modelData) panel.park(modelData)
    else if (panel.keyRow === modelData) panel.forceActiveFocus()
  }

  // Wait for the panel to have taken the keyboard for itself first.
  Timer {
    running: alertItem.panel.focusId === alertItem.modelData
    interval: 150
    onTriggered: {
      alertItem.panel.scrollTo(alertItem)
      var field = alertItem.panel.replyId === alertItem.modelData
      if (alertItem.panel.parked) alertItem.panel.parkNext(field ? replyField : head)
      else if (field) replyField.forceActiveFocus()
      else alertItem.takeFocus()
      alertItem.panel.focusId = ""
    }
  }
  // The x takes no press for a moment after a tap or an opening brought it: a second tap meant for the row
  // would clear the alert.
  property real xCame: 0
  // Opened by hand: what it opened must be in sight.
  onOpenedChanged: {
    if (!opened) return
    xCame = Date.now()
    if (panel.keyRow === modelData) intoView.restart()
  }
  Timer {
    id: intoView
    interval: 200
    onTriggered: alertItem.panel.ensureVisible(alertItem)
  }

  HoverHandler { id: hover }

  // The soft fill reaches past the text's edges; the words and icons stay on them.
  CursorSurface {
    id: ground
    x: -alertItem.panel.bleed
    width: parent.width + alertItem.panel.bleed * 2
    height: stack.implicitHeight
    foreground: Commons.Color.popups.text
    hasCursor: alertItem.hot
    current: alertItem.opened
    currentFill: Style.normalFill

    Column {
      id: stack
      x: alertItem.panel.bleed
      width: alertItem.width

      Item {
        id: head
        width: parent.width
        height: Math.max(Math.max(40, Style.space(40)), Math.max(appIcon.height, words.implicitHeight)
                         + alertItem.edge * 2)
        readonly property bool isRowHead: true
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: [alertItem.markWords, titleText.text]
          .filter(function(w) { return w !== "" }).join(", ")
        function click() { alertItem.click() }

        MouseArea {
          id: headMouse
          anchors.fill: parent
          anchors.leftMargin: -alertItem.panel.bleed
          anchors.rightMargin: -alertItem.panel.bleed
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          // the pointer moves the keyboard's place, as in the panels beside it
          onPositionChanged: function(mouse) {
            if (gate.moved(headMouse, mouse) && !alertItem.panel.editing && !alertItem.panel.parked)
              head.forceActiveFocus()
          }
          property bool bringsX: false
          onPressed: bringsX = !clearButton.visible
          onClicked: {
            if (bringsX) alertItem.xCame = Date.now()
            head.forceActiveFocus()
            alertItem.click()
          }
        }
        PointerMoveGate { id: gate; referenceItem: alertItem.panel }

        Rectangle {
          id: appIcon
          readonly property bool own: Safe.iconOk(alertItem.note.icon, alertItem.panel.runtimeDir)
          anchors.left: parent.left
          anchors.top: parent.top
          anchors.topMargin: alertItem.edge
          width: Style.space(28)
          height: width
          radius: Style.space(6)
          color: own && ownIcon.status === Image.Ready ? "transparent" : Util.alpha(Commons.Color.popups.text, 0.12)

          Text {
            anchors.centerIn: parent
            visible: !appIcon.own || ownIcon.status !== Image.Ready
            textFormat: Text.PlainText
            text: Safe.initial(alertItem.note.app !== "" ? alertItem.note.app
              : alertItem.panel.strings.t("alerts.unknownApp"))
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.subtitle
            font.bold: true
          }
          Image {
            id: ownIcon
            anchors.fill: parent
            visible: appIcon.own && status === Image.Ready
            source: appIcon.own ? Util.fileUrl(alertItem.note.icon) : ""
            sourceSize: Qt.size(width * 2, height * 2)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            smooth: true
          }
        }

        Column {
          id: words
          anchors.left: parent.left
          anchors.leftMargin: alertItem.textX
          anchors.right: codeButton.visible ? codeButton.left : parent.right
          anchors.rightMargin: codeButton.visible ? Style.spacing.controlGap : 0
          anchors.top: parent.top
          anchors.topMargin: alertItem.edge + Math.max(0, (appIcon.height - implicitHeight) / 2)
          spacing: Style.spacing.xxs

          Item {
            id: titleLine
            width: parent.width
            height: titleText.implicitHeight    // "3:13 PM" brings a taller font, and no taller row

            Row {
              id: marksRow
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.spacing.xs

              Repeater {
                model: ScriptModel { values: alertItem.marks; objectProp: "option" }
                delegate: Item {
                  id: markBox
                  required property var modelData
                  readonly property var part: modelData.slot ? modelData.slot.part : null
                  width: mark.item ? Math.min(mark.item.implicitWidth, Style.space(16)) : 0
                  height: titleText.implicitHeight
                  visible: mark.item !== null
                  clip: true
                  Loader {
                    id: mark
                    anchors.verticalCenter: parent.verticalCenter
                    sourceComponent: markBox.part !== null ? markBox.part.mark : null
                    onLoaded: if (item.implicitHeight > Style.space(16))
                      Qt.callLater(markBox.modelData.slot.take, "its mark is higher than " + Math.round(Style.space(16)))
                  }
                }
              }
            }

            Text {
              id: titleText
              anchors.left: marksRow.right
              anchors.leftMargin: marksRow.width > 0 ? Style.spacing.xs : 0
              anchors.right: timeText.left
              anchors.rightMargin: Style.spacing.controlGap
              anchors.verticalCenter: parent.verticalCenter
              horizontalAlignment: Text.AlignLeft
              elide: Text.ElideRight
              textFormat: Text.PlainText
              text: (alertItem.note.title || alertItem.note.app || alertItem.panel.strings.t("alerts.unknownApp"))
                .replace(/\s+/g, " ")
              color: Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              font.bold: true
            }
            // gives way to the clear button while the row is pointed at or has the keyboard
            Text {
              id: timeText
              anchors.right: parent.right
              // the digits' ink ends on the edge, not the box they stand in
              anchors.rightMargin: -timeEnds.right
              anchors.verticalCenter: parent.verticalCenter
              opacity: clearButton.visible ? 0 : 1
              textFormat: Text.PlainText
              text: alertItem.panel.ago(alertItem.note.when)
              color: alertItem.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }

          Text {
            width: parent.width
            visible: text !== ""
            horizontalAlignment: Text.AlignLeft
            wrapMode: Text.Wrap
            maximumLineCount: alertItem.opened ? 6 : 2     // opened to be read
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: {
              var status = alertItem.panel.alertStatus(alertItem.note)
              if (status !== "") return status
              var app = alertItem.note.app, title = alertItem.note.title
              // the app's name, only where the line above does not say it
              return app !== "" && title !== "" && title.toLowerCase().indexOf(app.toLowerCase()) < 0
                ? app + " \u00b7 " + alertItem.note.text : alertItem.note.text
            }
            color: alertItem.dim
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }
        }

        Act {
          id: codeButton
          readonly property bool sideKey: true
          visible: alertItem.hasCode
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          kind: "soft"
          tone: alertItem.panel.ink.litAccent
          background: Util.alpha(Commons.Color.accent, 0.16)
          text: !visible ? "" : alertItem.copied ? alertItem.panel.strings.t("alerts.copied")
            : alertItem.panel.strings.t("alerts.copy")
          onClicked: alertItem.copy()
        }

        Bearing { id: timeEnds; family: timeText.font.family; size: timeText.font.pixelSize; of: timeText.text }
        Bearing { id: crossEnds; family: clearButton.fontFamily; size: clearButton.fontSize; of: clearButton.iconText }

        // In the time's place, its glyph ending where the time ends.
        PanelActionButton {
          id: clearButton
          readonly property bool sideKey: true
          visible: alertItem.note.clear && alertItem.hot
          size: Math.max(40, Style.space(40))
          // (anchors, so that right-to-left mirrors it)
          anchors.right: words.right
          // (the glyph stands in the middle of the button)
          anchors.rightMargin: -((size - crossEnds.advanceWidth / 8) / 2 + crossEnds.right)
          anchors.verticalCenter: words.top
          anchors.verticalCenterOffset: titleLine.height / 2
          iconText: "\u{F0156}"
          foreground: Commons.Color.popups.text
          tooltipText: alertItem.panel.strings.t("alerts.clear")
          focusable: true
          Keys.forwardTo: [repeats]
          onClicked: if (Date.now() - alertItem.xCame >= 400) alertItem.clear()

          Item {
            id: repeats
            Keys.onPressed: function(event) { alertItem.panel.once(event) }
          }
        }
      }

      // What can be done with it, under the words.
      Item {
        id: more
        readonly property bool open: alertItem.opened && !alertItem.replying
        width: parent.width
        height: open && actions.item ? actions.item.implicitHeight + Style.spacing.md : 0
        visible: open || height > 0
        clip: true
        Behavior on height {
          NumberAnimation {
            duration: Style.duration(more.open ? 180 : 120)
            easing.type: Easing.Bezier
            easing.bezierCurve: Style.easeOut
          }
        }

        Loader {
          id: actions
          // an option's part must be there while the row is shut too, for its mark
          active: more.open || more.height > 0 || alertItem.extras.length > 0
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.leftMargin: alertItem.textX
          sourceComponent: Item {
            implicitHeight: Math.max(first.implicitHeight, clearText.visible ? clearText.height : 0)

            Flow {
              id: first
              anchors.left: parent.left
              anchors.right: clearText.visible ? clearText.left : parent.right
              anchors.rightMargin: clearText.visible ? Style.spacing.controlGap : 0
              spacing: Style.spacing.controlGap

              Act {
                visible: alertItem.canReply
                kind: "soft"
                text: alertItem.panel.strings.t("alerts.reply")
                onClicked: alertItem.toggleReply()
              }
              Act {
                visible: alertItem.note.open
                kind: "soft"
                text: alertItem.panel.strings.t("alerts.openPhone")
                onClicked: alertItem.openOnPhone()
              }
              Act {
                visible: alertItem.note.pkg !== ""
                kind: "soft"
                text: alertItem.panel.strings.t("alerts.silence")
                onClicked: { alertItem.panel.moreId = ""; alertItem.panel.act(["silence", alertItem.note.pkg, "on"]) }
              }
              Repeater {
                model: ScriptModel { values: alertItem.extras }
                delegate: PanelPart {
                  id: extra
                  panel: alertItem.panel
                  place: "AlertItem"
                  subject: alertItem.note
                  widest: Style.space(160)
                  tallest: Style.space(44)
                  onPartChanged: alertItem.setMark(extra.name, extra)
                  Connections {
                    target: extra.part
                    ignoreUnknownSignals: true
                    function onMarkChanged() { alertItem.setMark(extra.name, extra) }
                    function onMarkWordChanged() { alertItem.setMark(extra.name, extra) }
                  }
                }
              }
            }
            Act {
              id: clearText
              visible: alertItem.note.clear
              anchors.right: parent.right
              kind: "soft"
              text: alertItem.panel.strings.t("alerts.clear")
              onClicked: alertItem.clear()
            }
          }
        }
      }

      Item {
        width: parent.width
        height: visible ? statusText.implicitHeight + Style.spacing.md : 0
        visible: alertItem.note.refused !== null || alertItem.unsure || alertItem.stale || alertItem.checked
          || alertItem.unknown || alertItem.tooLong

        Text {
          id: statusText
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.leftMargin: alertItem.textX
          horizontalAlignment: Text.AlignLeft
          wrapMode: Text.Wrap
          textFormat: Text.PlainText
          text: alertItem.offPhone ? alertItem.panel.strings.t("reply.gone")
            : alertItem.tooLong ? alertItem.panel.strings.t("reply.long")
            : alertItem.unknown && !alertItem.checked ? alertItem.panel.strings.t("reply.unconfirmed")
            : alertItem.stale ? alertItem.panel.strings.t("reply.changed")
            : alertItem.checked ? alertItem.panel.strings.t("reply.checked")
            : alertItem.panel.strings.t(alertItem.note.refused !== null ? "reply.refused" : "reply.closed")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
        }
      }

      Item {
        readonly property string replyOf: alertItem.modelData
        width: parent.width
        height: visible ? replyRow.implicitHeight + Style.spacing.md : 0
        visible: alertItem.replying

        Row {
          id: replyRow
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.leftMargin: alertItem.textX
          // "Cancel" is quiet words: its box reaches past the edge, so that the word ends on it
          anchors.rightMargin: -cancelReply.inkRight
          spacing: Style.spacing.sm

          TextField {
            id: replyField
            width: replyRow.width - sendReply.width - cancelReply.width - replyRow.spacing * 2
            anchors.verticalCenter: parent.verticalCenter
            height: Math.max(implicitHeight, Math.max(40, Style.space(40)))
            foreground: Commons.Color.popups.text
            placeholderText: alertItem.panel.strings.t("reply.placeholder")
            readOnly: alertItem.busy || alertItem.offPhone || alertItem.unsure
            Component.onCompleted: {
              var d = alertItem.panel.memory.drafts[alertItem.modelData]
              if (d) text = d.text
            }
            onTextChanged: {
              // what is shown is what is sent: a pasted line break is a space at once
              var breaks = /[\r\n\u2028\u2029]+/g, one = text.replace(breaks, " ")
              if (one === text) return alertItem.panel.keepDraft(alertItem.modelData, text)
              var at = text.slice(0, cursorPosition).replace(breaks, " ").length
              text = one
              cursorPosition = at
            }
            // A key held since before the field had the keyboard (the "r" that opened it) types nothing into it.
            property bool pressed: false
            Keys.onPressed: function(event) {
              if (!event.isAutoRepeat) pressed = true
              else if (!pressed) event.accepted = true
            }
            onActiveFocusChanged: {
              if (!activeFocus) pressed = false
              alertItem.panel.editing = activeFocus
            }
            Component.onDestruction: if (activeFocus) alertItem.panel.editing = false
            // a key held down is one press
            Keys.onReturnPressed: function(event) { if (!event.isAutoRepeat) sendReply.click() }
            Keys.onEnterPressed: function(event) { if (!event.isAutoRepeat) sendReply.click() }
            Keys.onEscapePressed: {
              alertItem.takeFocus()
              alertItem.panel.replyId = ""; alertItem.panel.editing = false
            }
          }
          Act {
            id: sendReply
            anchors.verticalCenter: parent.verticalCenter
            kind: "filled"
            text: alertItem.panel.strings.t("reply.send")
            enabled: !alertItem.busy && !alertItem.offPhone && !alertItem.unsure && !alertItem.tooLong
            function click() {
              var panel = alertItem.panel
              if (!enabled || replyField.text.trim() === "") return
              // this press sends nothing: a new message is to be read, or the phone looked at
              if (alertItem.stale || (alertItem.unknown && !alertItem.checked)) {
                panel.replySeen = alertItem.note.seen
                panel.checkedAt = Date.now()
                return
              }
              if (Date.now() - panel.checkedAt < 700) return       // a double press is one press
              panel.checkedAt = 0
              panel.memory.drafts[alertItem.modelData] = { text: replyField.text, sent: replyField.text,
                seen: panel.replySeen, base: alertItem.confirmed, at: Date.now(), run: panel.s.run }
              panel.discarded++
              alertItem.asked = true
              panel.act(["alert", "reply", alertItem.modelData, panel.replySeen || "-"], replyField.text)
            }
            onClicked: click()
          }
          Act {
            id: cancelReply
            anchors.verticalCenter: parent.verticalCenter
            text: alertItem.panel.strings.t("reply.cancel")
            onClicked: {
              replyField.text = ""
              delete alertItem.panel.memory.drafts[alertItem.modelData]
              alertItem.panel.discarded++
              alertItem.takeFocus()
              alertItem.panel.replyId = ""; alertItem.panel.editing = false
            }
          }
        }
      }
    }
  }
}
