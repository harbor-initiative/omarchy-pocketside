// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The alerts: their head (number, pause, clear all), replies whose alert has gone, the newest four rows and whatever
// else must stay in sight, and the way to the rest. With the phone's app left out at setup: one line that says so.
Column {
  id: list

  required property var panel
  property bool showAll: false
  readonly property int shortCount: 4
  readonly property var rows: panel.running && !panel.locked ? panel.s.alerts : []
  // Marked rows stand first, in their own order, while nothing is being read or pointed at.
  // The bar closes the panel when its menu opens, so panel.open also means no menu is open.
  readonly property bool maySort: panel.open && panel.replyId === "" && panel.keyRow === ""
    && !overRows.hovered
  readonly property var ordered: {
    if (!maySort) return rows
    var first = [], rest = []
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].mark === true) first.push(rows[i]); else rest.push(rows[i])
    }
    return first.concat(rest)
  }
  readonly property int total: panel.running ? panel.s.alerts.length : 0
  readonly property bool paused: panel.running && panel.s.paused_until !== null
  readonly property color dim: panel.ink.dim

  // The row with the keyboard, taken a turn late: read at once, it would bind the rows to themselves, since
  // that row may be the one the list is just removing.
  property string keyed: ""
  function takeKey() { keyed = panel.keyRow }
  Connections {
    target: list.panel
    function onKeyRowChanged() { Qt.callLater(list.takeKey) }
  }

  // Which rows are in sight: the first four, and every row that is being worked on.
  readonly property var shownSet: {
    panel.discarded
    var out = {}
    for (var i = 0; i < ordered.length; i++)
      if (showAll || i < shortCount || keep(ordered[i])) out[ordered[i].id] = true
    return out
  }
  readonly property int hidden: ordered.length - Object.keys(shownSet).length

  function keep(a) {
    var id = a.id
    if (panel.replyId === id || panel.moreId === id || panel.focusId === id || keyed === id) return true
    if (panel.ask && panel.ask.id === id) return true
    // on its way, or not known to have arrived; a text typed and not sent, or sent and not yet confirmed
    return a.status === "sending" || a.status === "unconfirmed" || !!panel.memory.drafts[id]
  }

  readonly property string pausedNote: !paused ? "" : panel.s.paused_until === "resume" ? panel.strings.t("alerts.paused")
    : panel.strings.t("alerts.pausedUntil").arg(panel.clock(panel.s.paused_until))
  // the phone's app was left out at setup: one calm line in place of an empty part
  readonly property bool leftOut: panel.running && panel.s.alerts_out === true && total === 0
  readonly property bool shown: panel.onMain && (panel.has("alerts") || total > 0 || leftOut)
  visible: shown
  spacing: Style.spacing.xxs

  SectionHead {
    visible: !list.leftOut
    title: list.panel.strings.t("alerts.title")
    count: list.total > 0 ? Commons.I18n.formatNumber(list.total, 0) : ""
    note: list.pausedNote

    // first, so that the list's own buttons keep the end of the head
    Repeater {
      model: ScriptModel { values: list.panel.places.AlertsHead || [] }
      delegate: PanelPart {
        panel: list.panel
        place: "AlertsHead"
        widest: Style.space(120)
        tallest: Style.space(40)
        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
      }
    }
    Act {
      visible: list.panel.has("pause")
      text: list.panel.strings.t(list.paused ? "pause.resumeShort" : "pause.button")
      tone: list.paused ? list.panel.ink.accent : Commons.Color.popups.text
      onClicked: list.panel.act(list.paused ? ["alerts", "resume"] : ["alerts", "pause", "1h"])
    }
    Act {
      visible: list.total > 0 && !list.panel.locked
      text: list.panel.strings.t("alerts.clearAll")
      onClicked: list.panel.act(["alerts", "clear"].concat(list.panel.shownRows()))
    }
  }

  Text {
    visible: list.leftOut || list.panel.locked || list.total === 0
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    topPadding: list.leftOut ? Style.spacing.md : 0
    bottomPadding: Style.spacing.md
    textFormat: Text.PlainText
    text: list.panel.strings.t(list.leftOut ? "alerts.leftOut" : list.panel.locked ? "locked.alerts" : "alerts.empty")
    color: list.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Repeater {
    model: ScriptModel { values: list.panel.lost }

    delegate: LostReply {
      panel: list.panel
      width: list.width
    }
  }

  // The model is the alert ids, not the alerts: a refresh of the state
  // then keeps the rows, and with them a half-typed reply. Only the rows in
  // sight are made: what one has to remember is in the panel's memory.
  Column {
    id: rowsColumn
    width: parent.width
    height: implicitHeight
    HoverHandler { id: overRows }

    Repeater {
      model: ScriptModel {
        values: list.ordered.filter(function(a) { return list.shownSet[a.id] === true }).map(function(a) { return a.id })
      }

      delegate: AlertRow {
        panel: list.panel
        width: list.width
      }
    }
  }

  Item {
    visible: list.hidden > 0 || (list.showAll && list.rows.length > list.shortCount)
    width: parent.width
    height: moreButton.height

    Act {
      id: moreButton
      // its words stand in the rows' text column
      anchors.left: parent.left
      anchors.leftMargin: Style.space(42) - horizontalPadding - Style.space(1)
      tone: list.dim
      text: list.hidden > 0
        ? list.panel.strings.tn("alerts.showMore", list.hidden).arg(Commons.I18n.formatNumber(list.hidden, 0))
        : list.panel.strings.t("alerts.showFewer")
      onClicked: list.showAll = !list.showAll
    }
  }
}
