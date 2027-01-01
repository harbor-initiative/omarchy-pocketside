// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The options menu's rows, in groups with a thin line between them:
//   phone window, sound, shared clipboard, send, page | pause, silenced apps | one row for each option that has one
//   (its Row.qml; none on a locked computer) | shortcuts, what may it do, set up, start, reconnect, log
// The glyphs stand in one column, so every word starts at the same place. What is on or off has a switch at the
// end; pausing is one row with its two lengths beside it. Choosing asks for the command and closes the menu.
PanelKeyCatcher {
  id: root
  objectName: "menuRows"

  property var s: null
  property string status: "setup"
  property bool locked: false
  property var needShown: null
  property var places: ({})
  property string optionsDir: ""
  property bool open: true

  signal chosen(var args, string input, var done)
  signal need(string action)
  signal pageRequested(string name)
  // Opens the panel's silenced list.
  signal openPanel()

  readonly property bool running: status === "ok" && s !== null
  function has(name) { return running && s.ready.indexOf(name) >= 0 }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // A row is { icon, label, args }. args is a command's words, or "silenced", "keys", "choices", or "need:<action>".
  // kind "switch" has `on`, kind "pause" has two buttons of its own.
  function row(icon, label, args, more) {
    var out = { icon: icon, label: label, args: args, kind: "plain", on: false, off: false }
    for (var k in more) out[k] = more[k]
    return out
  }

  // Above the options' rows: what works with the phone, then the alerts. Nothing else is offered.
  function build() {
    var phone = []
    if (has("screen")) {
      var shown = s.screen.state === "open" || s.screen.state === "opening"
      // nothing is opened from a locked computer; an open window can still be closed
      phone.push(row("\u{F011C}", strings.t(shown ? "menu.closePhone" : "menu.openPhone"),
                     ["screen", shown ? "close" : "open"], { off: root.locked && !shown }))
    }
    if (has("sound"))
      phone.push(row(s.sound ? "\u{F057E}" : "\u{F0581}", strings.t("menu.sound"),
                     ["sound", s.sound ? "off" : "on"], { kind: "switch", on: s.sound, off: root.locked }))
    if (running && s.on.clipboard !== undefined)
      phone.push(row(s.on.clipboard ? "\u{F014D}" : "\u{F014C}", strings.t("menu.clipboard"),
                     ["option", "clipboard", s.on.clipboard ? "off" : "on"],
                     { kind: "switch", on: s.on.clipboard, off: root.locked }))
    if (has("send")) phone.push(row("\u{F0552}", strings.t("menu.sendFiles"), ["send"], { off: root.locked }))
    if (has("page")) phone.push(row("\u{F059F}", strings.t("menu.page"), ["page"], { off: root.locked }))
    var alerts = []
    if (has("pause")) {
      if (s.paused_until !== null)
        alerts.push(row("\u{F040A}", strings.t("pause.resume"), ["alerts", "resume"], { off: root.locked }))
      else
        alerts.push(row("\u{F03E4}", strings.t("menu.pause"), ["alerts", "pause"], { kind: "pause", off: root.locked }))
    }
    if (has("alerts") && !locked) alerts.push(row("\u{F009B}", strings.t("menu.silenced"), "silenced"))
    return [phone, alerts].filter(function(g) { return g.length > 0 })
  }

  // The wizard row, and the terminal setup beside it: either is one click away while setup is open.
  function setupRows(end) {
    end.push(row("\u{F0493}", strings.t(status === "finish" ? "menu.finish" : "menu.setup"), "need:setup",
                 { off: root.locked }))
    end.push(row("\u{F021A}", strings.t("menu.terminalSetup"), "need:setup-terminal", { off: root.locked }))
  }

  // Under the options' rows: the pages and the service.
  function buildEnd() {
    var end = []
    if (running) {
      end.push(row("\u{F030C}", strings.t("menu.keys"), "keys", { off: root.locked }))
      end.push(row("\u{F0498}", strings.t("menu.choices"), "choices", { off: root.locked }))
      if (needShown !== null && needShown.action === "setup") setupRows(end)
    }
    if (status === "setup") setupRows(end)
    if (status === "finish") setupRows(end)
    if (status === "stopped" || status === "stale")
      end.push(row("\u{F040A}", strings.t("menu.start"), ["start"], { off: root.locked }))
    if (running) end.push(row("\u{F0450}", strings.t("menu.reconnect"), ["reconnect"], { off: root.locked }))
    if (status !== "setup") end.push(row("\u{F021A}", strings.t("menu.log"), "need:log", { off: root.locked }))
    return [end].filter(function(g) { return g.length > 0 })
  }

  // As text first: the rows, and the keyboard's place in them, are only rebuilt when they differ.
  readonly property string groupsText: JSON.stringify(build())
  readonly property var groups: JSON.parse(groupsText)
  readonly property string endText: JSON.stringify(buildEnd())
  readonly property var endGroups: JSON.parse(endText)

  // The widest words, with what stands beside them, set the width.
  readonly property string widestLabel: {
    var best = ""
    var all = groups.concat(endGroups)
    for (var g = 0; g < all.length; g++)
      for (var r = 0; r < all[g].length; r++) if (all[g][r].label.length > best.length) best = all[g][r].label
    return best
  }

  implicitWidth: Math.max(Style.space(260), measure.implicitWidth + Style.space(42 + 70),
    has("pause") ? pauseMeasure.implicitWidth + Style.space(42 + 70) : 0)
  implicitHeight: menuColumn.implicitHeight
  LayoutMirroring.enabled: Commons.I18n.rightToLeft
  LayoutMirroring.childrenInherit: true

  onMoveRequested: function(dx, dy) { root.step(dy !== 0 ? dy : dx) }
  onTabRequested: function(dir) { root.step(dir) }
  onActivateRequested: function(modifiers) {
    var f = root.Window.activeFocusItem
    if (!f) return
    if (typeof f.click === "function") f.click()
    else if (typeof f.clicked === "function") f.clicked()
  }

  function step(dir) {
    var f = root.Window.activeFocusItem
    var next = f ? f.nextItemInFocusChain(dir >= 0) : null
    if (next) next.forceActiveFocus()
  }

  function run(args) {
    if (root.locked && !(args !== null && args !== undefined && args[0] === "screen" && args[1] === "close")) return
    if (args === "silenced") root.openPanel()
    else if (args === "keys" || args === "choices") root.pageRequested(args)
    else if (typeof args === "string") root.need(args.slice(5))
    else root.chosen(args, "", null)
  }

  // Measure the widest words in the menu's own font.
  Text {
    id: measure
    visible: false
    textFormat: Text.PlainText
    text: root.widestLabel
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
  Text {
    id: pauseMeasure
    visible: false
    textFormat: Text.PlainText
    text: strings.t("menu.pause") + strings.t("menu.pauseShortHour") + strings.t("menu.pauseShortTomorrow")
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  // A thin line between groups.
  component Line: Item {
    width: menuColumn.width
    height: Style.space(9)
    PanelSeparator { anchors.verticalCenter: parent.verticalCenter; foreground: Commons.Color.popups.text }
  }

  component Group: Column {
    id: group
    required property var modelData
    required property int index
    property bool lineAbove: index > 0
    width: menuColumn.width

    Line { visible: group.lineAbove }

    Repeater {
      model: group.modelData

      delegate: MenuRow {
        id: entry
        required property var modelData
        width: menuColumn.width
        icon: entry.modelData.icon
        label: entry.modelData.label
        isSwitch: entry.modelData.kind === "switch"
        checked: entry.modelData.on
        pressable: entry.modelData.kind !== "pause" && !entry.modelData.off
        opacity: entry.modelData.off ? 0.55 : 1
        onClicked: root.run(entry.modelData.args)

        Act {
          visible: entry.modelData.kind === "pause"
          kind: "soft"
          enabled: !root.locked
          text: strings.t("menu.pauseShortHour")
          onClicked: if (!root.locked) root.chosen(["alerts", "pause", "1h"], "", null)
        }
        Item { visible: entry.modelData.kind === "pause"; width: Style.spacing.sm; height: 1 }
        Act {
          visible: entry.modelData.kind === "pause"
          kind: "soft"
          enabled: !root.locked
          text: strings.t("menu.pauseShortTomorrow")
          onClicked: if (!root.locked) root.chosen(["alerts", "pause", "tomorrow"], "", null)
        }
      }
    }
  }

  Column {
    id: menuColumn
    width: parent.width
    spacing: 0

    Repeater {
      id: upper
      model: root.groups
      delegate: Group {}
    }

    Column {
      id: options
      property int shown: 0
      function recount() {
        var n = 0
        for (var i = 0; i < slots.count; i++) if (slots.itemAt(i) && slots.itemAt(i).drawn) n++
        shown = n
      }
      visible: shown > 0
      width: parent.width

      Line { visible: root.groups.length > 0 }
      Repeater {
        id: slots
        model: ScriptModel { values: root.places.Row || [] }
        onItemRemoved: Qt.callLater(options.recount)
        delegate: OptionSlot {
          id: optionRow
          required property string modelData
          name: modelData
          place: "Row"
          optionsDir: root.optionsDir
          wanted: root.running && !root.locked
          s: root.s
          locked: root.locked
          connected: root.running && root.s.phone.connected
          slotWidth: menuColumn.width
          tallest: Style.space(56)
          act: function(args, input, done) { root.chosen(args, input === undefined ? "" : input, done) }
          onDrawnChanged: Qt.callLater(options.recount)

          // a row that says `openPage()` opens its option's Page.qml in the panel
          Connections {
            target: optionRow.part
            ignoreUnknownSignals: true
            function onOpenPage() { if (!root.locked) root.pageRequested("option:" + optionRow.name) }
          }
        }
      }
    }

    Repeater {
      model: root.endGroups
      delegate: Group { lineAbove: index > 0 || root.groups.length > 0 || options.shown > 0 }
    }
  }
}
