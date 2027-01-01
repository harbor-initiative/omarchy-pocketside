// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe

// The setup wizard's card: the welcome and step list, structured questions, pairing/install QR codes, refusals and the
// finished sentence. It talks to the onboarding session over newline-delimited JSON on standard input and output.
// Backend text is plain text, cut and cleaned; the QR matrix is validated before it is drawn; the pairing URI, link and
// six digits stay in memory only while their screen is up, and nothing from the protocol is ever logged.
Item {
  id: root
  objectName: "onboardCard"

  property string servicePath: ""
  property string initialStep: ""
  property bool sessionActive: false
  property bool closing: false
  property bool working: false
  property bool done: false
  property var steps: []
  property string link: ""
  property bool phonePaired: false
  property string stepId: ""
  property string stepState: ""
  property string statusText: ""
  property var activeAsk: null
  property var activeQr: null
  property var refusal: null
  property string outcome: ""
  property string outcomeKind: ""
  property string codeDigits: ""
  property string askText: ""
  property var multiSelected: []
  property string copyNote: ""
  property string lastCommand: ""
  property int droppedStderr: 0

  signal closeRequested()
  signal terminalRequested()

  readonly property string askKind: activeAsk !== null ? activeAsk.kind : ""
  readonly property string askConfirmLabel: activeAsk !== null && activeAsk.confirm !== "" ? activeAsk.confirm : strings.t("onboard.continue")
  readonly property string askCancelLabel: activeAsk !== null && activeAsk.cancel !== "" ? activeAsk.cancel : strings.t("onboard.cancel")
  readonly property string waitLabel: activeAsk !== null && activeAsk.button !== "" ? activeAsk.button : strings.t("onboard.waitButton")
  readonly property int askDigits: activeAsk !== null && activeAsk.kind === "code" ? activeAsk.digits : 6
  readonly property bool codeReady: activeAsk !== null && activeAsk.kind === "code" && codeDigits.length === askDigits
  readonly property bool textReady: activeAsk !== null
    && ((activeAsk.kind === "text" && askText !== "")
      || (activeAsk.kind === "password" && textInput.text !== ""))
  readonly property string askDefaultText: activeAsk !== null && typeof activeAsk.default === "string" ? activeAsk.default : ""

  readonly property var pendingStep: {
    for (var i = 0; i < steps.length; i++) {
      var st = steps[i].state
      if (st !== "done" && st !== "complete" && st !== "skipped") return steps[i]
    }
    return null
  }
  readonly property bool stepBusy: {
    if (working || pendingStep === null) return false
    var st = pendingStep.state
    return st === "waiting_for_phone" || st === "running" || st === "checking" || st === "waiting"
  }
  readonly property string currentId: {
    if (activeAsk !== null && stepId !== "") return stepId
    if (stepId !== "") return stepId
    if (pendingStep !== null) return pendingStep.id
    return ""
  }
  readonly property string currentLabel: currentId !== "" ? stepLabel(currentId) : ""
  readonly property bool primaryVisible: !working && !stepBusy && (pendingStep !== null || steps.length === 0)
  readonly property string primaryLabel: pendingStep === null ? strings.t("onboard.waitButton")
    : pendingStep.id === "welcome" ? strings.t("onboard.start") : strings.t("onboard.continue")
  readonly property bool showDefault: activeAsk === null && activeQr === null && refusal === null && outcomeKind === ""
  readonly property string qrInstruction: {
    if (activeQr === null) return ""
    if (activeQr.kind === "adb") return strings.t("onboard.qr.adb")
    if (activeQr.kind === "install") return strings.t("onboard.qr.install")
    return strings.t("onboard.qr.pair")
  }
  readonly property bool qrCanRenew: activeQr !== null && (activeQr.kind === "pair" || activeQr.kind === "adb")
  readonly property string qrLinkText: activeQr !== null && activeQr.kind !== "adb" ? activeQr.text : ""
  property alias qrCode: qrView

  implicitWidth: Style.space(560)
  implicitHeight: frame.height
  LayoutMirroring.enabled: Commons.I18n.rightToLeft
  LayoutMirroring.childrenInherit: true

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function stepLabel(id) {
    var value = strings.t("onboard.step." + id, "")
    return value !== "" ? value : Safe.str(id, 40)
  }

  function idOk(v) {
    return typeof v === "string" && /^[A-Za-z0-9_-]{1,40}$/.test(v)
  }

  function textOf(v, max) {
    if (typeof v === "string") return Safe.str(v, max)
    if (typeof v === "number" && isFinite(v)) return String(v)
    return ""
  }

  function stateName(v) {
    return Safe.oneOf(v, ["todo", "done", "complete", "skipped", "active", "running", "waiting", "waiting_for_phone",
      "checking", "refused", "error"], "todo")
  }

  function cleanOptions(v) {
    var out = []
    if (!Array.isArray(v)) return out
    for (var i = 0; i < v.length && out.length < 24; i++) {
      var o = v[i]
      if (!o || typeof o !== "object") continue
      var rawValue = typeof o.value === "string" ? o.value : typeof o.value === "number" && isFinite(o.value)
        ? String(o.value) : ""
      var value = Safe.str(rawValue, 200)
      var label = textOf(o.label, 200)
      var detail = textOf(o.detail, 400)
      if (label === "") label = value
      out.push({ value: value, label: label, detail: detail })
    }
    return out
  }

  function cleanRows(rows, size) {
    if (!(size > 0) || size > 177 || !Array.isArray(rows) || rows.length !== size) return []
    var out = []
    for (var i = 0; i < size; i++) {
      var row = rows[i]
      if (typeof row !== "string" || row.length !== size || !/^[01]+$/.test(row)) return []
      out.push(row)
    }
    return out
  }

  function clearSecrets() {
    qrExpiry.stop()
    activeAsk = null
    activeQr = null
    codeDigits = ""
    askText = ""
    multiSelected = []
    copyNote = ""
    lastCommand = ""
    copyProc.payload = ""
    codeInput.text = ""
    textInput.text = ""
  }

  function resetState() {
    steps = []
    link = ""
    phonePaired = false
    done = false
    working = false
    stepId = ""
    stepState = ""
    statusText = ""
    activeAsk = null
    refusal = null
    outcome = ""
    outcomeKind = ""
    clearSecrets()
  }

  // ---------- the backend process

  Process {
    id: backend
    command: ["python3", "-B", "-I", root.servicePath, "onboard", "session"]
    stdinEnabled: true
    stdout: SplitParser {
      onRead: function(line) { root.onEvent(line) }
    }
    // Never shown and never logged: a trace can hold paths, and stderr is not part of the protocol.
    stderr: SplitParser {
      onRead: function(line) { root.droppedStderr = Math.min(root.droppedStderr + 1, 1000) }
    }
    onStarted: {
      root.writeCommand({ cmd: "inspect" })
    }
    onExited: function(code) { root.onBackendExit(code) }
  }

  Timer {
    id: grace
    interval: 400
    repeat: false
    onTriggered: if (backend.running) backend.signal(15)
  }
  Timer {
    id: hardStop
    interval: 1600
    repeat: false
    onTriggered: if (backend.running) backend.signal(9)
  }
  Timer {
    id: qrExpiry
    repeat: false
    onTriggered: {
      if (root.activeQr === null) return
      if (root.activeQr.kind === "pair" || root.activeQr.kind === "adb") root.requestNewCode()
      else root.clearSecrets()
    }
  }

  // Copying the link: the text goes on wl-copy's standard input, never its arguments.
  Process {
    id: copyProc
    property string payload: ""
    onStarted: {
      if (stdinEnabled && payload !== "") {
        write(payload)
        payload = ""
        stdinEnabled = false
      }
    }
    onExited: function(code) {
      root.copyNote = strings.t(code === 0 ? "onboard.copied" : "onboard.copyFailed")
    }
  }

  function writeCommand(obj) {
    var line = JSON.stringify(obj)
    root.lastCommand = ""
    if (backend.running) backend.write(line + "\n")
  }

  function sendCommand(obj) {
    if (!root.sessionActive || !backend.running) return
    root.working = true
    root.writeCommand(obj)
  }

  function startSession(step) {
    if (root.sessionActive || backend.running) root.stopSession(true)
    root.initialStep = idOk(step) ? step : ""
    root.resetState()
    root.closing = false
    root.sessionActive = true
    root.working = true
    backend.command = ["python3", "-B", "-I", root.servicePath, "onboard", "session"]
    backend.stdinEnabled = true
    backend.running = true
    Qt.callLater(function() { if (root.sessionActive) root.takeFocus() })
  }

  function stopSession(force) {
    if (!root.sessionActive && !backend.running) {
      root.resetState()
      return
    }
    root.closing = true
    root.sessionActive = false
    root.working = false
    if (backend.running) {
      root.writeCommand({ cmd: "cancel" })
      root.writeCommand({ cmd: "quit" })
      if (force) {
        backend.signal(15)
      } else {
        grace.restart()
        hardStop.restart()
      }
    }
    root.resetState()
  }

  function onBackendExit(code) {
    grace.stop()
    hardStop.stop()
    if (root.closing) {
      root.closing = false
      root.clearSecrets()
      return
    }
    if (!root.sessionActive) return
    root.sessionActive = false
    root.working = false
    root.clearSecrets()
    if (root.outcomeKind !== "" || root.refusal !== null) return
    root.outcomeKind = "error"
    root.outcome = strings.t("onboard.backendStopped")
  }

  // ---------- protocol events

  function onEvent(line) {
    if (!root.sessionActive || root.closing) return
    if (typeof line !== "string" || line.length > 200000) return
    var ev = null
    try { ev = JSON.parse(line) } catch (e) { return }
    if (!ev || typeof ev !== "object" || Array.isArray(ev)) return
    var kind = typeof ev.event === "string" ? ev.event : ""
    if (kind === "state") onState(ev)
    else if (kind === "step") onStep(ev)
    else if (kind === "ask") onAsk(ev)
    else if (kind === "qr") onQr(ev)
    else if (kind === "refused") onRefused(ev)
    else if (kind === "cancelled") onCancelled(ev)
    else if (kind === "done") onDone(ev)
  }

  function onState(ev) {
    root.working = false
    var list = []
    if (Array.isArray(ev.steps)) {
      for (var i = 0; i < ev.steps.length && list.length < 40; i++) {
        var item = ev.steps[i]
        if (!item || typeof item !== "object" || !idOk(item.id)) continue
        list.push({ id: item.id, state: stateName(item.state) })
      }
    }
    root.steps = list
    root.link = Safe.oneOf(ev.link, ["lan", "tailscale"], "")
    root.phonePaired = !!(ev.phone && typeof ev.phone === "object" && ev.phone.paired === true)
    root.done = ev.done === true
    root.stepId = ""
    root.stepState = ""
    root.statusText = ""
    if (root.done) {
      root.activeAsk = null
      root.refusal = null
      root.clearSecrets()
      if (root.outcomeKind !== "done") {
        root.outcomeKind = "done"
        root.outcome = strings.t("onboard.done")
      }
    }
  }

  function onStep(ev) {
    root.working = false
    if (!idOk(ev.id)) return
    var state = stateName(ev.state)
    var text = textOf(ev.text, 2000)
    var list = root.steps.slice()
    var found = false
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === ev.id) {
        list[i] = { id: ev.id, state: state }
        found = true
        break
      }
    }
    if (!found && list.length < 40) list.push({ id: ev.id, state: state })
    root.steps = list
    root.stepId = ev.id
    root.stepState = state
    root.statusText = text
    if (state === "done" && root.activeQr !== null) {
      qrExpiry.stop()
      root.activeQr = null
      root.codeDigits = ""
      root.lastCommand = ""
      copyProc.payload = ""
    }
    if (root.outcomeKind === "error") { root.outcomeKind = ""; root.outcome = "" }
  }

  function onAsk(ev) {
    root.working = false
    if (!idOk(ev.id)) return
    var kind = Safe.oneOf(ev.kind, ["choice", "confirm", "code", "multi", "wait", "text", "password"], "")
    if (kind === "") return
    root.clearSecrets()
    root.refusal = null
    root.outcome = ""
    root.outcomeKind = ""
    var digits = ev.digits
    if (typeof digits !== "number" || !isFinite(digits)) digits = 6
    digits = Math.max(1, Math.min(12, Math.floor(digits)))
    var options = cleanOptions(ev.options)
    var def = ""
    if (kind === "multi") {
      var picked = []
      if (Array.isArray(ev.default)) {
        for (var i = 0; i < ev.default.length && picked.length < 24; i++) {
          var v = textOf(ev.default[i], 200)
          if (v !== "" || typeof ev.default[i] === "string") picked.push(v)
        }
      }
      root.multiSelected = picked
    } else if (typeof ev.default === "string" || typeof ev.default === "number") {
      def = textOf(ev.default, 200)
    }
    root.activeAsk = {
      id: ev.id, kind: kind, text: textOf(ev.text, 1000), options: options, default: def,
      digits: digits, confirm: textOf(ev.confirm, 80), cancel: textOf(ev.cancel, 80),
      button: textOf(ev.button, 80)
    }
    Qt.callLater(root.takeFocus)
  }

  function scheduleQrExpiry() {
    qrExpiry.stop()
    if (root.activeQr === null || root.activeQr.expires <= 0) return
    if (root.activeQr.kind !== "pair" && root.activeQr.kind !== "adb") return
    var left = root.activeQr.expires * 1000 - Date.now()
    qrExpiry.interval = Math.max(0, Math.min(left, 2147483647))
    qrExpiry.start()
  }

  function onQr(ev) {
    root.working = false
    var kind = Safe.oneOf(ev.kind, ["pair", "adb", "install"], "")
    if (kind === "") return
    var text = textOf(ev.text, 2000)
    var size = typeof ev.size === "number" && isFinite(ev.size) ? Math.floor(ev.size) : 0
    var rows = cleanRows(ev.rows, size)
    if (rows.length !== size) size = 0
    var expires = typeof ev.expires === "number" && isFinite(ev.expires) && ev.expires > 0 ? ev.expires : 0
    root.clearSecrets()
    root.refusal = null
    root.outcome = ""
    root.outcomeKind = ""
    root.activeQr = { kind: kind, text: text, rows: rows, size: size, expires: expires }
    root.scheduleQrExpiry()
  }

  function onRefused(ev) {
    root.working = false
    var step = idOk(ev.step) ? ev.step : ""
    var remedy = Safe.oneOf(ev.remedy, ["fallback", "retry", "terminal"], "")
    var text = textOf(ev.text, 2000)
    if (text === "") text = strings.t("onboard.backendStopped")
    root.clearSecrets()
    root.outcome = ""
    root.outcomeKind = ""
    root.refusal = { step: step, code: textOf(ev.code, 60), text: text, remedy: remedy }
    root.statusText = text
  }

  function onCancelled(ev) {
    root.working = false
    root.clearSecrets()
    root.refusal = null
    root.outcomeKind = "cancelled"
    root.outcome = textOf(ev.text, 2000) || strings.t("onboard.cancelled")
  }

  function onDone(ev) {
    root.working = false
    root.clearSecrets()
    root.refusal = null
    root.done = true
    root.outcomeKind = "done"
    root.outcome = textOf(ev.text, 4000) || strings.t("onboard.done")
  }

  // ---------- actions

  function takeFocus() {
    if (!root.visible) return
    if (root.activeAsk !== null && root.activeAsk.kind === "code") {
      codeInput.forceActiveFocus()
      return
    }
    if (root.activeAsk !== null && (root.activeAsk.kind === "text" || root.activeAsk.kind === "password")) {
      textInput.forceActiveFocus()
      return
    }
    if (root.primaryVisible) {
      primaryButton.forceActiveFocus()
      return
    }
    root.forceActiveFocus()
  }

  function handleEscape() {
    if (root.activeAsk !== null && root.activeAsk.kind === "confirm") {
      root.answer("")
      return true
    }
    return false
  }

  function answer(value) {
    if (root.activeAsk === null) return
    var ask = root.activeAsk
    root.activeAsk = null
    root.codeDigits = ""
    root.askText = ""
    codeInput.text = ""
    textInput.text = ""
    root.multiSelected = []
    root.lastCommand = ""
    root.working = true
    root.writeCommand({ cmd: "answer", id: ask.id, value: value })
  }

  function setCodeDigits(text) {
    var clean = textOf(text, 40).replace(/[^0-9]/g, "").slice(0, root.askDigits)
    if (root.codeDigits !== clean) root.codeDigits = clean
    if (codeInput.text !== clean) codeInput.text = clean
  }

  function submitCode() {
    if (!root.codeReady) return
    var digits = root.codeDigits
    root.answer(digits)
  }

  function submitText() {
    if (root.activeAsk === null) return
    var kind = root.activeAsk.kind
    if (kind !== "text" && kind !== "password") return
    var value = kind === "password" ? Safe.str(textInput.text, 200) : root.askText
    if (value === "") return
    root.answer(value)
  }

  function toggleMulti(value) {
    var next = root.multiSelected.slice()
    var at = next.indexOf(value)
    if (at >= 0) next.splice(at, 1)
    else next.push(value)
    root.multiSelected = next
  }

  function submitMulti() {
    root.answer(root.multiSelected.join(" "))
  }

  function runPending() {
    if (root.pendingStep !== null) root.sendCommand({ cmd: "run", step: root.pendingStep.id })
    else root.sendCommand({ cmd: "inspect" })
  }

  function retryRefusal() {
    if (root.refusal === null) return
    var step = root.refusal.step
    root.refusal = null
    if (step !== "") root.sendCommand({ cmd: "retry", step: step })
    else root.sendCommand({ cmd: "retry" })
  }

  function fallbackRefusal() {
    if (root.refusal === null) return
    var step = root.refusal.step !== "" ? root.refusal.step : "pair"
    root.refusal = null
    root.sendCommand({ cmd: "run", step: step, mode: "code" })
  }

  function requestNewCode() {
    if (root.activeQr === null) return
    root.clearSecrets()
    root.sendCommand({ cmd: "new_qr" })
  }

  function copyLink() {
    var text = root.qrLinkText
    if (text === "") return
    root.copyNote = ""
    copyProc.payload = text
    copyProc.stdinEnabled = true
    copyProc.command = ["wl-copy", "--sensitive"]
    copyProc.running = true
  }

  Component.onDestruction: {
    if (backend.running) {
      backend.signal(15)
    }
  }

  // ---------- the card

  Rectangle {
    id: frame
    width: parent.width
    height: column.implicitHeight + Style.space(36)
    radius: Style.cornerRadius
    color: Commons.Color.popups.background
    border.width: Math.max(1, Style.normalBorderWidth)
    border.color: Commons.Color.popups.border

    Column {
      id: column
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.leftMargin: Style.space(18)
      anchors.rightMargin: Style.space(18)
      anchors.topMargin: Style.space(18)
      spacing: Style.spacing.md

      Row {
        id: header
        width: parent.width
        spacing: Style.spacing.sm

        Column {
          width: Math.max(0, header.width - headerClose.width - Style.spacing.sm)
          spacing: Style.space(2)

          Text {
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.title")
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.title
            font.bold: true
            wrapMode: Text.Wrap
          }
          Text {
            visible: root.currentLabel !== ""
            width: parent.width
            textFormat: Text.PlainText
            text: root.currentLabel
            color: Commons.Color.popups.text
            opacity: 0.72
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.bold: true
            wrapMode: Text.Wrap
          }
        }

        Act {
          id: headerClose
          kind: "quiet"
          text: strings.t("onboard.close")
          Accessible.role: Accessible.Button
          Accessible.name: strings.t("onboard.close")
          onClicked: root.closeRequested()
        }
      }

      // ---------- the outcome

      Column {
        visible: root.outcomeKind !== ""
        width: parent.width
        spacing: Style.spacing.md

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: root.outcome
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Act {
          kind: "filled"
          text: strings.t("onboard.close")
          Accessible.role: Accessible.Button
          Accessible.name: strings.t("onboard.close")
          onClicked: root.closeRequested()
        }
      }

      // ---------- a refusal

      Column {
        visible: root.refusal !== null
        width: parent.width
        spacing: Style.spacing.md

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: root.refusal !== null ? root.refusal.text : ""
          color: Commons.Color.urgent
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Flow {
          width: parent.width
          spacing: Style.spacing.controlGap

          Act {
            visible: root.refusal !== null && root.refusal.remedy === "retry"
            kind: "filled"
            text: strings.t("onboard.refused.retry")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.refused.retry")
            onClicked: root.retryRefusal()
          }
          Act {
            visible: root.refusal !== null && root.refusal.remedy === "fallback"
            kind: "filled"
            text: strings.t("onboard.refused.fallback")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.refused.fallback")
            onClicked: root.fallbackRefusal()
          }
          Act {
            visible: root.refusal !== null && root.refusal.remedy === "terminal"
            kind: "filled"
            text: strings.t("onboard.refused.terminal")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.refused.terminal")
            onClicked: root.terminalRequested()
          }
          Act {
            kind: "soft"
            text: strings.t("onboard.close")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.close")
            onClicked: root.closeRequested()
          }
        }
      }

      // ---------- a question from the backend

      Column {
        visible: root.activeAsk !== null
        width: parent.width
        spacing: Style.spacing.md

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: root.activeAsk !== null ? root.activeAsk.text : ""
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Column {
          visible: root.askKind === "choice"
          width: parent.width
          spacing: Style.spacing.sm

          Text {
            visible: root.activeAsk !== null && root.activeAsk.options.length > 0
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.chooseHint")
            color: Commons.Color.popups.text
            opacity: 0.72
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            wrapMode: Text.Wrap
          }

          Repeater {
            model: root.askKind === "choice" && root.activeAsk !== null ? root.activeAsk.options : []

            delegate: Column {
              id: choiceRow
              required property var modelData
              width: parent.width
              spacing: Style.space(2)

              Act {
                kind: root.askDefaultText === choiceRow.modelData.value ? "filled" : "soft"
                enabled: !root.working
                text: choiceRow.modelData.label
                Accessible.role: Accessible.Button
                Accessible.name: choiceRow.modelData.label
                onClicked: root.answer(choiceRow.modelData.value)
              }
              Text {
                visible: choiceRow.modelData.detail !== ""
                x: Style.space(10)
                width: Math.max(0, choiceRow.width - Style.space(10))
                textFormat: Text.PlainText
                text: choiceRow.modelData.detail
                color: Commons.Color.popups.text
                opacity: 0.72
                font.family: Style.font.family
                font.pixelSize: Style.font.caption
                wrapMode: Text.Wrap
              }
            }
          }
        }

        Row {
          visible: root.askKind === "confirm"
          spacing: Style.spacing.controlGap

          Act {
            kind: "filled"
            enabled: !root.working
            text: root.askConfirmLabel
            Accessible.role: Accessible.Button
            Accessible.name: root.askConfirmLabel
            onClicked: root.answer("y")
          }
          Act {
            kind: "soft"
            enabled: !root.working
            text: root.askCancelLabel
            Accessible.role: Accessible.Button
            Accessible.name: root.askCancelLabel
            onClicked: root.answer("")
          }
        }

        Column {
          visible: root.askKind === "code"
          width: parent.width
          spacing: Style.spacing.sm

          Text {
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.codeLabel")
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.bold: true
            wrapMode: Text.Wrap
          }
          Text {
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.codeHint")
            color: Commons.Color.popups.text
            opacity: 0.72
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            wrapMode: Text.Wrap
          }
          TextField {
            id: codeInput
            objectName: "codeInput"
            width: Math.min(parent.width, Style.space(240))
            maximumLength: root.askDigits
            inputMethodHints: Qt.ImhDigitsOnly
            validator: RegularExpressionValidator { regularExpression: /[0-9]*/ }
            Accessible.name: strings.t("onboard.codeLabel")
            onTextChanged: root.setCodeDigits(text)
            onAccepted: if (root.codeReady) root.submitCode()
          }
          Row {
            spacing: Style.spacing.controlGap

            Act {
              kind: "filled"
              enabled: root.codeReady && !root.working
              text: strings.t("onboard.submit")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.submit")
              onClicked: root.submitCode()
            }
            Act {
              kind: "soft"
              text: strings.t("onboard.cancel")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.cancel")
              onClicked: root.closeRequested()
            }
          }
        }

        Column {
          visible: root.askKind === "multi"
          width: parent.width
          spacing: Style.spacing.sm

          Text {
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.multiHint")
            color: Commons.Color.popups.text
            opacity: 0.72
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            wrapMode: Text.Wrap
          }

          Repeater {
            model: root.askKind === "multi" && root.activeAsk !== null ? root.activeAsk.options : []

            delegate: Column {
              id: multiRow
              required property var modelData
              width: parent.width
              spacing: Style.space(2)

              Act {
                kind: root.multiSelected.indexOf(multiRow.modelData.value) >= 0 ? "filled" : "soft"
                enabled: !root.working
                text: multiRow.modelData.label
                Accessible.role: Accessible.Button
                Accessible.name: multiRow.modelData.label
                onClicked: root.toggleMulti(multiRow.modelData.value)
              }
              Text {
                visible: multiRow.modelData.detail !== ""
                x: Style.space(10)
                width: Math.max(0, multiRow.width - Style.space(10))
                textFormat: Text.PlainText
                text: multiRow.modelData.detail
                color: Commons.Color.popups.text
                opacity: 0.72
                font.family: Style.font.family
                font.pixelSize: Style.font.caption
                wrapMode: Text.Wrap
              }
            }
          }

          Row {
            spacing: Style.spacing.controlGap

            Act {
              kind: "filled"
              enabled: !root.working
              text: strings.t("onboard.continue")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.continue")
              onClicked: root.submitMulti()
            }
            Act {
              kind: "soft"
              text: strings.t("onboard.cancel")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.cancel")
              onClicked: root.closeRequested()
            }
          }
        }

        Column {
          visible: root.askKind === "text" || root.askKind === "password"
          width: parent.width
          spacing: Style.spacing.sm

          TextField {
            id: textInput
            objectName: "textInput"
            width: Math.min(parent.width, Style.space(360))
            maximumLength: 200
            echoMode: root.askKind === "password" ? TextInput.Password : TextInput.Normal
            inputMethodHints: root.askKind === "password"
              ? (Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase) : Qt.ImhNone
            Accessible.name: root.activeAsk !== null ? root.activeAsk.text : ""
            onTextChanged: root.askText = root.askKind === "password" ? "" : Safe.str(text, 200)
            onAccepted: if (root.textReady) root.submitText()
          }
          Row {
            spacing: Style.spacing.controlGap

            Act {
              kind: "filled"
              enabled: root.textReady && !root.working
              text: strings.t("onboard.submit")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.submit")
              onClicked: root.submitText()
            }
            Act {
              kind: "soft"
              text: strings.t("onboard.cancel")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.cancel")
              onClicked: root.closeRequested()
            }
          }
        }

        Row {
          visible: root.askKind === "wait"
          spacing: Style.spacing.controlGap

          Act {
            kind: "filled"
            enabled: !root.working
            text: root.waitLabel
            Accessible.role: Accessible.Button
            Accessible.name: root.waitLabel
            onClicked: root.answer("")
          }
          Act {
            kind: "soft"
            text: strings.t("onboard.cancel")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.cancel")
            onClicked: root.closeRequested()
          }
        }
      }

      // ---------- a QR code

      Column {
        visible: root.activeQr !== null
        width: parent.width
        spacing: Style.spacing.md

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: root.qrInstruction
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        QrCode {
          id: qrView
          objectName: "qrCode"
          anchors.horizontalCenter: parent.horizontalCenter
          rows: root.activeQr !== null ? root.activeQr.rows : []
          size: root.activeQr !== null ? root.activeQr.size : 0
          maxExtent: Style.space(320)
          accessibleName: root.qrInstruction
        }

        Text {
          visible: root.activeQr !== null && !qrView.valid
          width: parent.width
          textFormat: Text.PlainText
          text: strings.t("onboard.qrUnavailable")
          color: Commons.Color.urgent
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Column {
          visible: root.qrLinkText !== ""
          width: parent.width
          spacing: Style.spacing.sm

          Text {
            width: parent.width
            textFormat: Text.PlainText
            text: strings.t("onboard.link")
            color: Commons.Color.popups.text
            opacity: 0.72
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.bold: true
            wrapMode: Text.Wrap
          }

          Rectangle {
            width: parent.width
            height: linkText.contentHeight + Style.space(16)
            radius: Style.cornerRadius
            color: Style.normalFill

            TextEdit {
              id: linkText
              objectName: "qrLink"
              anchors.left: parent.left
              anchors.right: parent.right
              anchors.top: parent.top
              anchors.margins: Style.space(8)
              readOnly: true
              selectByMouse: true
              activeFocusOnTab: true
              textFormat: TextEdit.PlainText
              wrapMode: TextEdit.WrapAnywhere
              text: root.qrLinkText
              color: Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              Accessible.name: strings.t("onboard.link")
            }
          }

          Row {
            spacing: Style.spacing.controlGap

            Act {
              kind: "soft"
              text: strings.t("onboard.copy")
              Accessible.role: Accessible.Button
              Accessible.name: strings.t("onboard.copy")
              onClicked: root.copyLink()
            }
            Text {
              visible: root.copyNote !== ""
              anchors.verticalCenter: parent.verticalCenter
              textFormat: Text.PlainText
              text: root.copyNote
              color: Commons.Color.popups.text
              opacity: 0.72
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }
        }

        Flow {
          width: parent.width
          spacing: Style.spacing.controlGap

          Act {
            visible: root.qrCanRenew
            kind: "soft"
            text: strings.t("onboard.newCode")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.newCode")
            onClicked: root.requestNewCode()
          }
          Act {
            kind: "soft"
            text: strings.t("onboard.cancel")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.cancel")
            onClicked: root.closeRequested()
          }
        }
      }

      // ---------- the welcome and the steps

      Column {
        visible: root.showDefault
        width: parent.width
        spacing: Style.spacing.md

        Text {
          visible: root.steps.length === 0
          width: parent.width
          textFormat: Text.PlainText
          text: strings.t("onboard.welcome")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Text {
          visible: root.statusText !== ""
          width: parent.width
          textFormat: Text.PlainText
          text: root.statusText
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Text {
          visible: root.working
          width: parent.width
          textFormat: Text.PlainText
          text: strings.t("onboard.working")
          color: Commons.Color.popups.text
          opacity: 0.72
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        Flow {
          visible: root.primaryVisible || root.stepBusy
          width: parent.width
          spacing: Style.spacing.controlGap

          Act {
            id: primaryButton
            objectName: "primaryAction"
            visible: root.primaryVisible
            kind: "filled"
            enabled: !root.working
            text: root.primaryLabel
            Accessible.role: Accessible.Button
            Accessible.name: root.primaryLabel
            onClicked: root.runPending()
          }
          Act {
            visible: root.stepBusy
            kind: "soft"
            text: strings.t("onboard.cancel")
            Accessible.role: Accessible.Button
            Accessible.name: strings.t("onboard.cancel")
            onClicked: root.closeRequested()
          }
        }
      }

      // ---------- the terminal setup stays one action away

      Rectangle {
        width: parent.width
        height: Math.max(1, Style.normalBorderWidth)
        color: Commons.Color.popups.border
        opacity: 0.4
      }

      Act {
        kind: "quiet"
        text: strings.t("setup.terminal")
        Accessible.role: Accessible.Button
        Accessible.name: strings.t("setup.terminal")
        onClicked: root.terminalRequested()
      }
    }
  }
}
