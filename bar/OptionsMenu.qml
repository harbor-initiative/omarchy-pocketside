// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import QtQuick.Controls
import qs.Commons
import qs.Ui

// The options menu: a PopupCard that opens on right-click, or on press and hold, under the bar item. It holds
// MenuRows and closes when a row is chosen or when the click lands elsewhere. Larger text can make it taller than
// the screen: then it scrolls.
PopupCard {
  id: menu

  property var s: null
  property string status: "setup"
  property bool locked: false
  property var needShown: null
  property var places: ({})
  property string optionsDir: ""

  signal request(var args, string input, var done)
  signal need(string action)
  signal pageRequested(string name)
  // Opens the panel's silenced list.
  signal openPanel()

  // the card's width counts its own padding and frame, unlike its height
  readonly property real sideInset: menu.padding * 2 + Border.left(menu.borderSpec) + Border.right(menu.borderSpec)
  contentWidth: menu.fittedContentWidth(rows.implicitWidth + menu.sideInset)
  contentHeight: menu.fittedContentHeight(rows.implicitHeight)

  Flickable {
    id: flick
    // as wide as the rows and the padding beside them, where the scroll bar stands
    width: parent ? parent.width + menu.padding : 0
    height: parent ? parent.height : 0
    contentWidth: width
    contentHeight: rows.implicitHeight
    clip: interactive
    interactive: contentHeight > height + 1
    boundsBehavior: Flickable.StopAtBounds
    // it stays while there is more: the last rows must not be a surprise
    ScrollBar.vertical: ScrollBar { policy: flick.interactive ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
    WheelScroll { flickable: flick; enabled: flick.interactive }
    Connections {
      target: menu
      function onOpenChanged() { if (menu.open) flick.contentY = 0 }
    }

    MenuRows {
      id: rows
      width: menu.contentWidth - menu.sideInset
      s: menu.s
      status: menu.status
      locked: menu.locked
      needShown: menu.needShown
      places: menu.places
      optionsDir: menu.optionsDir
      open: menu.open
      // the command goes first: closing ends an option's row, and with it the way the command takes
      onChosen: function(args, input, done) {
        menu.request(args, input, done)
        menu.close()
      }
      onNeed: function(action) {
        menu.close()
        menu.need(action)
      }
      onPageRequested: function(name) {
        menu.close()
        menu.pageRequested(name)
      }
      onOpenPanel: {
        menu.close()
        menu.openPanel()
      }
    }
  }
}
