// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Ui

// The click panel: a KeyboardPanel under the bar item, holding PanelBody.
// It is opened by the bar item and asks for work through `request`.
KeyboardPanel {
  id: panel

  property var s: null
  property string status: "setup"
  property bool locked: false
  property string notice: ""
  property bool silencedOpen: false
  property var memory: ({ drafts: {}, shown: 0 })
  property string page: "main"
  property var needShown: null
  property string settingsPath: ""
  property string optionsDir: ""
  // Which options have which place, and their titles.
  property var places: ({})
  property var titles: ({})

  signal request(var args, string input, var done)
  signal menuRequested()
  signal need(string action)
  signal pageRequested(string name)

  // While a photo is dragged out, only the card takes the pointer, so the drop reaches the window below.
  // This is our own mask; Omarchy's yielding is not used, because it also gives up the keyboard, and then the drop
  // is lost. Every ending sets dragOn back to false: a drop, a cancel, the panel closed, a lock, or
  // the content gone.
  property bool dragOn: false
  onOpenChanged: if (!open) dragOn = false
  onLockedChanged: if (locked) dragOn = false
  onLoadedContentChanged: if (!loadedContent) dragOn = false
  readonly property Region everywhere: Region { width: panel.screenW; height: panel.screenH }
  readonly property Region cardOnly: Region { item: panel.loadedContent }
  mask: dragOn && loadedContent !== null ? cardOnly : everywhere

  focusTarget: panel.loadedContent
  contentWidth: panel.fittedContentWidth(Style.space(440))
  contentHeight: panel.fittedContentHeight(panel.loadedContentHeight, Style.space(640))

  content: PanelBody {
    s: panel.s
    status: panel.status
    locked: panel.locked
    notice: panel.notice
    silencedOpen: panel.silencedOpen
    memory: panel.memory
    page: panel.page
    needShown: panel.needShown
    settingsPath: panel.settingsPath
    optionsDir: panel.optionsDir
    places: panel.places
    titles: panel.titles
    open: panel.open
    maxHeight: panel.fittedContentHeight(100000, Style.space(640)) - panel.verticalContentInset
    onRequest: function(args, input, done) { panel.request(args, input, done) }
    onDismissed: panel.close()
    onMenuRequested: panel.menuRequested()
    onNeed: function(action) { panel.need(action) }
    onPageRequested: function(name) { panel.pageRequested(name) }
    onPhotoDrag: function(on) { panel.dragOn = on }
  }
}
