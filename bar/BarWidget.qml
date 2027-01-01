// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe
import "Lead.js" as Lead
import "Parts.js" as Parts

// The top bar item. Click opens the panel; right-click, or press and hold for 0.5 s, opens the options menu. It reads
// state.json and placed.json and never polls them; the only processes it starts are pocketside commands, and the
// terminal for setup, update and the log.
BarWidget {
  id: root
  moduleName: "harbor-initiative.pocketside"
  readonly property bool vertical: bar ? bar.vertical : false
  implicitWidth: vertical ? barSize : Math.max(Style.space(48), buttonRow.implicitWidth)
  implicitHeight: vertical ? Math.max(Style.space(48), buttonRow.implicitHeight) : barSize

  // The places the bar reads. Tests point them at a sandbox; the defaults are the real files and command.
  property string statePath: (Quickshell.env("XDG_RUNTIME_DIR") || "") + "/pocketside/state.json"
  property string placedPath: stateHome() + "/pocketside/placed.json"
  property string settingsPath: configHome() + "/pocketside/settings.json"
  property string phoneLinkCommand: "pocketside"

  function home() { return Quickshell.env("HOME") || "" }
  function stateHome() { return Quickshell.env("XDG_STATE_HOME") || home() + "/.local/state" }
  function configHome() { return Quickshell.env("XDG_CONFIG_HOME") || home() + "/.config" }

  // This plugin's folder, as a local path: the bar's own folder is inside it.
  readonly property string pluginDir: decodeURIComponent(Qt.resolvedUrl("../").toString().replace(/^file:\/\//, "")).replace(/\/+$/, "")
  property string optionsDir: pluginDir + "/options"
  readonly property string servicePath: pluginDir + "/service/pocketside"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // ---------- what the service says

  PhoneState {
    id: phone
    objectName: "phoneState"
    statePath: root.statePath
    placedPath: root.placedPath
  }

  readonly property string status: phone.status
  readonly property var s: phone.data
  readonly property bool running: status === "ok" && s !== null
  // While this computer is locked: no words of anything the phone sent.
  readonly property bool locked: bar ? !!bar.sessionLocked : false
  readonly property bool hideText: locked || (running && s.locked)
  readonly property bool connected: running && s.phone.connected
  function has(name) { return running && s.ready.indexOf(name) >= 0 }

  // This plugin's own version, from its manifest; the service's version comes in the state.
  property WatchedFile manifest: WatchedFile {
    path: root.pluginDir + "/manifest.json"
  }
  readonly property string ownVersion: {
    try { return String(JSON.parse(manifest.text).version || "") } catch (e) { return "" }
  }
  readonly property bool versioned: running && s.version !== "" && ownVersion !== ""
  readonly property int versionOrder: versioned ? Safe.compareVersions(s.version, ownVersion) : 0

  // What needs the user, one at a time: the service's own need when it has one, else the bar's: a service that is
  // older than the plugin has its update to be finished, a newer one means the plugin is to be updated.
  readonly property var pluginOld: ({ action: null, label: "",
    text: strings.t("need.pluginOld").arg("omarchy plugin update harbor-initiative.pocketside") })
  readonly property var needShown: status === "newer" ? pluginOld : !running ? null : s.needs !== null ? s.needs
    : versionOrder < 0 ? { text: strings.t("need.serviceOld"), action: "update", label: strings.t("need.serviceOldButton") }
    : versionOrder > 0 ? pluginOld
    : null

  // The options that are ready, by name (the core's names are not options), and which places each of them fills. As
  // text first, so that nothing is built anew while the names stay the same.
  readonly property string optionNamesText: JSON.stringify(
    running ? s.ready.filter(function(n) { return Safe.CORE_READY.indexOf(n) < 0 }) : [])
  readonly property var optionNames: JSON.parse(optionNamesText)
  property OptionList options: OptionList {
    optionsDir: root.optionsDir
    names: root.optionNames
  }

  // An option's glyph stands in place of the phone's: of those that have one, the highest rank.
  property int glyphTick: 0
  readonly property var glyphSlot: { glyphTick; return Parts.highest(glyphs) }
  // on a locked computer only the sign itself, never words beside it
  readonly property string partGlyph: {
    if (glyphSlot === null) return ""
    var glyph = Safe.str(glyphSlot.glyph, 40)
    return hideText ? glyph.slice(0, /^[\uD800-\uDBFF]/.test(glyph) ? 2 : 1) : glyph
  }
  // the word for screen readers and the tooltip
  readonly property var glyphPart: glyphSlot !== null ? glyphSlot.part : null
  readonly property string partWord: glyphPart !== null && !hideText && typeof glyphPart.word === "string"
    ? Safe.str(glyphPart.word, 80) : ""

  // ---------- the bar item

  // A phone that is away is the glyph of a phone that is off, and no number of its battery.
  readonly property string glyphPhone: "\u{F011C}"
  readonly property string glyphAway: "\u{F0950}"

  // On a vertical bar the item is one glyph; the words and the battery are in the tooltip.
  readonly property string label: {
    if (status === "setup") return vertical ? glyphPhone : strings.t("bar.setup")
    if (status === "finish") return vertical ? glyphPhone : strings.t("bar.finish")
    if (status === "starting") return vertical ? glyphPhone : strings.t("bar.starting")
    if (status === "stopped") return vertical ? glyphAway : glyphAway + " " + strings.t("bar.stopped")
    if (status === "stale" || status === "newer") return glyphPhone
    const parts = [partGlyph !== "" ? partGlyph : connected ? glyphPhone : glyphAway]
    if (!vertical && connected && s.phone.battery !== null)
      parts.push(strings.t("battery").arg(Commons.I18n.formatNumber(Math.round(s.phone.battery), 0)))
    return parts.join(" ")
  }

  // Alerts waiting: their own button, in the accent colour, and only while the words may show. It is not urgent.
  readonly property bool alertsWaiting: has("alerts") && !hideText && s.unread > 0
  readonly property string alertCountText: alertsWaiting ? Commons.I18n.formatNumber(Math.min(s.unread, 999), 0) : ""

  // Urgent only when the user must do something.
  readonly property bool urgent: status === "stopped" || status === "stale" || needShown !== null

  // On a locked computer the tooltip gives no name, no reason and no sentence of the service.
  readonly property string tooltip: {
    if (status === "setup") return strings.t("tip.setup")
    if (status === "finish") return strings.t("tip.finish")
    if (status === "starting") return strings.t("tip.starting")
    if (status === "stopped") return strings.t("tip.stopped")
    if (status === "stale") return strings.t("stale.title")
    if (needShown !== null) return hideText ? strings.t("tip.needsNoWords") : strings.t("tip.needs").arg(needShown.text)
    if (partWord !== "") return partWord
    if (!connected) {
      if (hideText) return strings.t("tip.notConnectedNoName")
      const why = s.phone.reason ? s.phone.reason.text : strings.t("tip.noReason")
      const since = clock(s.phone.since)
      // the reason goes in last: what it holds is then never read as a place for something else
      return since !== "" ? strings.t("tip.notConnectedSince").arg(since).arg(why)
        : strings.t("tip.notConnected").arg(why)
    }
    if (hideText) return strings.t("tip.connectedNoName")
    return strings.t("tip.connected").arg(s.phone.name !== "" ? s.phone.name : strings.t("name"))
  }

  function clock(sec) {
    if (sec === null || sec === undefined) return ""
    const locale = Qt.locale(Commons.I18n.formatLocale)
    return locale.toString(new Date(sec * 1000), locale.timeFormat(Locale.ShortFormat))
  }

  // ---------- commands

  property string notice: ""
  property bool panelOpen: false
  property bool menuOpen: false
  property bool longPressed: false
  // The panel's page: "main", "choices" (What may it do?) or "keys" (keyboard shortcuts).
  property string page: "main"
  // The panel was opened from the menu's "Silenced apps...".
  property bool silencedOpen: false
  // Replies being typed or not yet confirmed: they outlive the panel. Memory only.
  property var memory: ({ drafts: {}, shown: 0 })

  PhoneRunner {
    id: runner
    objectName: "runner"
    command: root.phoneLinkCommand
    fallbackFailure: strings.t("error.generic")
    notRunningText: strings.t("error.notRunning")
    onFailed: function(text) {
      root.notice = ""                  // the same sentence twice is two answers: who waits for one hears both
      root.notice = text
      noticeTimer.restart()
    }
  }

  Timer {
    id: noticeTimer
    interval: 6000
    onTriggered: root.notice = ""
  }

  // While this computer is locked nothing acts from the bar except closing the phone's window.
  function mayAct(args) {
    return !hideText || (args !== null && args !== undefined && args[0] === "screen" && args[1] === "close")
  }

  // A command: its words as arguments, what the user typed on standard input, and an optional done(code, sentence).
  function request(args, input, done) {
    if (!mayAct(args)) return
    // "Open on phone" was taken: the panel goes, or the keyboard would stay here and not go to the phone window
    var opens = args[0] === "alert" && args[1] === "open"
    var after = typeof done === "function" ? done : null
    var callback = opens || after !== null ? function(code, sentence) {
      if (opens && code === 0) root.close()
      if (after !== null) after(code, sentence)
    } : null
    runner.run(args, input === undefined ? "" : input, callback, false)
  }

  // Update and the log ask questions on a terminal; setup also keeps that one action away.
  function openTerminal(subcommand) {
    if (hideText) return
    const quoted = "'" + servicePath.replace(/'/g, "'\\''") + "'"
    Quickshell.execDetached(["omarchy-launch-floating-terminal-with-presentation",
      "python3 -B -I " + quoted + " " + subcommand])     // -B: nothing is ever written into the plugin's folder
  }

  // Setup opens the graphical onboarding wizard through the service itself, so it works before the pocketside
  // command is installed. Its launcher falls back to the standalone window, then to the terminal sentence.
  function openOnboard() {
    if (hideText) return
    Quickshell.execDetached([root.servicePath, "onboard"])
  }

  // What a need's button or a menu row asks: the wizard, a terminal, or a command for start and reconnect.
  function doNeed(action) {
    if (hideText) return
    if (action === "setup") openOnboard()
    else if (action === "setup-terminal") openTerminal("setup")
    else if (action === "update" || action === "log") openTerminal(action)
    else if (action === "start" || action === "reconnect") request([action])
  }

  // Omarchy's own lock state, sent by the leading bar alone: once when it starts, and at each change.
  function sendLocked() {
    if (!bar || !lead) return
    runner.run(["locked", root.locked ? "yes" : "no"], "", null, true)
  }
  // The service counts "unknown" as locked, and a lock may come while it is down: for as long as it holds
  // something else than the bar does, it is told again.
  Timer {
    interval: 2000
    repeat: true
    running: root.lead && root.running && root.s.locked !== root.locked
    onTriggered: root.sendLocked()
  }
  onLockedChanged: {
    sendLocked()
    if (locked) longPressed = false
    if (!locked && !running) windows = windowsNow
  }
  onRunningChanged: if (running) sendLocked()

  // The newest photos are asked for when the panel opens, and again when the phone comes while it is open.
  readonly property bool wantsPhotos: panelOpen && page === "main" && has("photos") && connected && !hideText
  onWantsPhotosChanged: if (wantsPhotos) runner.run(["photos", "refresh"], "", null, true)

  // With more than one screen there is one bar on each. Only the leading one tells the lock state and loads the
  // floating windows of options.
  property bool lead: false
  onLeadChanged: if (lead) atStart.restart()
  // a timer of its own, so that nothing is left to run when the item goes
  Timer {
    id: atStart
    interval: 0
    onTriggered: root.sendLocked()
  }
  Component.onCompleted: Lead.join(root)
  Component.onDestruction: Lead.leave(root)

  // ---------- the panel and the menu

  function togglePanel() {
    if (hideText) return
    menuOpen = false
    silencedOpen = false
    panelOpen = !panelOpen
  }

  function pressedWith(mouseButton) {
    if (hideText) {
      longPressed = false
      return
    }
    if (mouseButton === Qt.RightButton) {
      toggleMenu()
    } else if (mouseButton === Qt.LeftButton) {
      if (longPressed) {
        longPressed = false
        return
      }
      togglePanel()
    }
  }

  // What the shell's `summon` calls: a pop-up's Reply button opens the panel so.
  readonly property bool opened: panelOpen || menuOpen
  function open() {
    if (hideText) return
    page = "main"
    openPanel(false)
  }

  function toggleMenu() {
    if (hideText) return
    panelOpen = false
    menuOpen = !menuOpen
  }

  function openMenu() {
    if (hideText) return
    panelOpen = false
    menuOpen = true
  }

  function openPanel(silenced) {
    menuOpen = false
    silencedOpen = silenced === true
    panelOpen = true
  }

  function close() {
    panelOpen = false
    menuOpen = false
    silencedOpen = false
  }

  // the next opening starts on the main page
  onPanelOpenChanged: if (!panelOpen) page = "main"

  Grid {
    id: buttonRow
    anchors.verticalCenter: parent.verticalCenter
    anchors.horizontalCenter: parent.horizontalCenter
    columns: root.vertical ? 1 : 2

    WidgetButton {
      id: button
      bar: root.bar
      text: root.label
      active: root.urgent || (root.glyphPart !== null && root.glyphPart.urgent === true)
      Accessible.role: Accessible.Button
      Accessible.name: root.tooltip
      activeColor: root.bar ? root.bar.urgent : Commons.Color.urgent
      dimmed: root.running && !root.connected
      tooltipText: root.tooltip
      onPressed: function(mouseButton) { root.pressedWith(mouseButton) }
    }

    WidgetButton {
      id: countButton
      bar: root.bar
      visible: root.alertCountText !== ""
      text: root.alertCountText
      fontSize: Style.font.caption
      active: true
      activeColor: Commons.Color.bar.background
      tooltipText: root.tooltip
      onPressed: function(mouseButton) { root.pressedWith(mouseButton) }

      // the number sits in a small badge in the accent
      Rectangle {
        z: -1
        anchors.centerIn: parent
        height: Style.space(16)
        width: Math.max(height, countButton.labelWidth + Style.space(8))
        radius: height / 2
        color: Commons.Color.accent
      }
    }
  }

  // Press and hold: the touch way to the menu. Omarchy's bar lays its own mouse area over every widget and takes
  // the press; it says so in the button's heldButtons, and takes that back when the button is let go or the pointer
  // drags the widget. An open panel, which catches the press for the bar, says it the same way.
  readonly property bool heldDown: ((button.heldButtons | countButton.heldButtons) & Qt.LeftButton) !== 0
  onHeldDownChanged: {
    if (heldDown) longPressed = false      // no click has to have ended the last hold
    holdTimer.running = heldDown
  }
  Timer {
    id: holdTimer
    interval: 500
    running: root.heldDown && !root.hideText
    onTriggered: {
      if (root.hideText) return
      root.longPressed = true      // the click that ends this hold opens nothing
      root.openMenu()
    }
  }

  PhonePanel {
    id: panel
    anchorItem: button
    bar: root.bar
    owner: root
    open: root.panelOpen
    s: root.s
    status: root.status
    locked: root.hideText
    notice: root.notice
    silencedOpen: root.silencedOpen
    memory: root.memory
    page: root.page
    needShown: root.needShown
    settingsPath: root.settingsPath
    optionsDir: root.optionsDir
    places: root.options.places
    titles: root.options.titles
    onRequest: function(args, input, done) { root.request(args, input, done) }
    onNeed: function(action) { root.doNeed(action) }
    onPageRequested: function(name) {
      if (root.hideText && name !== "main") return
      root.page = name
    }
    onMenuRequested: root.openMenu()
  }

  OptionsMenu {
    id: menu
    anchorItem: button
    bar: root.bar
    owner: root
    open: root.menuOpen
    s: root.s
    status: root.status
    locked: root.hideText
    needShown: root.needShown
    places: root.options.places
    optionsDir: root.optionsDir
    onRequest: function(args, input, done) { root.request(args, input, done) }
    onNeed: function(action) { root.doNeed(action) }
    onPageRequested: function(name) {
      if (root.hideText) return
      root.openPanel(false)
      root.page = name
    }
    onOpenPanel: if (!root.hideText) root.openPanel(true)
  }

  // What an option's part in the bar asks the service for.
  function act(args, input, done) { request(args, input, done) }

  // A window's ask to the panel and the runner. "panel": run in the panel; "photos": hand the word to the search
  // line; "first": run after the window has gone; "close": run now.
  function toPanel(what, args, input) {
    if (what === "panel") {
      if (hideText) return
      open()
      request(args, input)
    } else if (what === "photos") {
      if (hideText) return
      open()
      var contents = panel.loadedContent
      if (contents && typeof contents.look === "function") contents.look(input)
    } else if (what === "first") {
      firstRun.args = args
      firstRun.input = input === undefined ? "" : String(input)
      firstRun.restart()
    } else if (what === "close") {
      request(args, input)
    }
  }
  Timer {
    id: firstRun
    interval: 150
    property var args: null
    property string input: ""
    onTriggered: {
      var a = args, text = input
      args = null
      input = ""
      root.request(a, text)
    }
  }

  // The options' glyphs and floating windows. Neither is drawn here: the glyph goes into the button above.
  component BarPart: OptionSlot {
    required property string modelData
    name: modelData
    optionsDir: root.optionsDir
    wanted: root.running
    s: root.s
    locked: root.hideText
    connected: root.connected
    act: root.act
  }
  Repeater {
    id: glyphs
    model: ScriptModel { values: root.options.places.Glyph || [] }
    onItemAdded: root.glyphTick++
    onItemRemoved: Qt.callLater(function() { root.glyphTick++ })
    delegate: BarPart { place: "Glyph" }
  }
  // Only the leading bar makes the windows. While this computer is locked a window gets no state and is not shown, and
  // it stays loaded, also when the service stops answering for a while, so that nothing typed in it is lost.
  readonly property var windowsNow: lead ? options.places.Window || [] : []
  property var windows: []
  onWindowsNowChanged: if (running || !locked || !lead) windows = windowsNow
  Repeater {
    model: ScriptModel { values: root.windows }
    delegate: BarPart {
      place: "Window"
      wanted: root.running || root.locked
      s: root.hideText ? null : root.s
      onToPanel: function(what, args, input) { root.toPanel(what, args, input) }
    }
  }
}
