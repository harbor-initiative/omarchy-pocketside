// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "../../bar"

// The line under the head of "Photos and scans" for a search: a field for the word, an x at its end, and under it
// what the search is doing. The word goes to the phone as standard input only and is forgotten when the line goes.
Column {
  id: line

  property var s: null
  property bool locked: false
  property var act: null
  readonly property var found: s && s.search ? s.search : null
  readonly property bool shown: !locked && !!(found && found.open === true)
  readonly property string how: found ? found.state : "idle"
  readonly property bool searching: shown && how === "loading"
  readonly property bool failed: shown && how === "error"
  readonly property bool ready: shown && how === "ready"
  readonly property bool none: ready && line.count === 0
  readonly property int count: found && Array.isArray(found.items) ? found.items.length : 0
  property bool answered: false
  property bool gotFocus: false
  readonly property string fieldText: input.text

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  signal toPictures()

  onShownChanged: {
    if (shown) {
      gotFocus = false
      Qt.callLater(focusField)
    } else {
      forget()
    }
  }
  onHowChanged: if (how === "ready" || how === "error") answered = true

  visible: shown
  width: parent ? parent.width : 0
  spacing: Style.spacing.xs
  // the pictures of an answer start below the field, not against it
  bottomPadding: Style.spacing.sm

  function word() { return input.text.trim() }
  function search() {
    var w = word()
    if (w !== "" && line.act) line.act(["search"], w)
  }
  function closeLine() {
    forget()
    if (line.act) line.act(["search", "close"])
  }
  // The word from the quick add card: it stands in the field in place of any words there, and is searched at once.
  function look(text) {
    if (!s || locked || !found) return
    input.text = text
    if (word() !== "") search()
    else if (line.act) line.act(["search", "open"])
  }
  function forget() { input.text = ""; answered = false }
  function focusField() { input.forceActiveFocus() }
  function escapePressed() {
    if (!shown) return false
    closeLine()
    return true
  }
  function start() {
    if (shown) Qt.callLater(focusField)
  }
  // The first picture, when the answer has any; else the keys go on as they are.
  function pictures() {
    var any = ready && count > 0
    if (any) line.toPictures()
    return any
  }

  Timer {
    interval: 40
    repeat: true
    running: line.shown && !line.gotFocus && !input.activeFocus
    onTriggered: input.forceActiveFocus()
  }

  Row {
    id: fieldRow
    anchors.left: parent.left
    anchors.right: parent.right
    // "x" is quiet glyph: its box reaches past the edge, so that the glyph's ink ends on it
    anchors.rightMargin: -closeButton.inkRight
    spacing: Style.spacing.sm

    TextField {
      id: input
      width: fieldRow.width - closeButton.width - fieldRow.spacing
      anchors.verticalCenter: parent.verticalCenter
      height: Math.max(implicitHeight, Style.space(40))
      foreground: Commons.Color.popups.text
      placeholderText: strings.t("search.placeholder")
      maximumLength: 60
      // A pasted line break, tab or direction mark is a space: what is shown is what is searched for.
      onTextChanged: {
        var breaks = /[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]+/g, one = text.replace(breaks, " ")
        if (one === text) return
        var at = cursorPosition
        text = one
        cursorPosition = at
      }
      // The "/" that opened the line, still held, types nothing into it.
      property bool pressed: false
      Keys.priority: Keys.BeforeItem
      Keys.onPressed: function(event) {
        if (!event.isAutoRepeat) pressed = true
        else if (!pressed) event.accepted = true
      }
      Keys.onReturnPressed: function(event) { if (!event.isAutoRepeat) line.search() }
      Keys.onEnterPressed: function(event) { if (!event.isAutoRepeat) line.search() }
      // with no picture to go to, Tab goes on to the x and Retry (a key counts as taken unless it is given back)
      Keys.onTabPressed: function(event) { event.accepted = line.pictures() }
      Keys.onDownPressed: function(event) { event.accepted = line.pictures() }
      onActiveFocusChanged: {
        pressed = false
        if (activeFocus) line.gotFocus = true
      }
    }
    Act {
      id: closeButton
      anchors.verticalCenter: parent.verticalCenter
      iconText: "\u{F0156}"
      tooltipText: strings.t("search.close")
      onClicked: line.closeLine()
    }
  }

  Text {
    visible: line.searching
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    text: strings.t("search.searching")
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Text {
    visible: line.none
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    text: strings.t("search.none")
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Text {
    visible: line.ready && line.countText !== ""
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    text: line.countText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  readonly property string countText: {
    if (!found || !ready || found.total === null || !found.total) return ""
    var total = found.total
    var fmt = function(n) { return Commons.I18n.formatNumber(n, 0) }
    // The Gallery names 50 at most: then there may be more than that.
    if (found.more === true) return strings.t("search.countMore").arg(fmt(line.count)).arg(fmt(total))
    if (total > line.count) return strings.t("search.count").arg(fmt(line.count)).arg(fmt(total))
    return fmt(total)
  }

  // The state's sentence for the failed search, with Retry: the same word, as it is in the field now.
  Item {
    visible: line.failed
    width: parent.width
    height: Math.max(wrong.implicitHeight, again.height)

    Text {
      id: wrong
      anchors.left: parent.left
      anchors.right: again.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: line.found && line.found.error ? line.found.error.text : strings.t("search.error")
      color: Commons.Color.urgent
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Act {
      id: again
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      kind: "soft"
      text: strings.t("search.retry")
      onClicked: line.search()
    }
  }
}
