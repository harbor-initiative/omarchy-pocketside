// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Standalone fallback for `pocketside onboard` when the shell overlay cannot be summoned. It loads the same
// OnboardCard.qml from the plugin folder (POCKETSIDE_PLUGIN, or the parent of this file when run from the plugin)
// and runs the same protocol. The terminal setup stays the last resort.
FloatingWindow {
  id: root

  readonly property string pluginDir: Quickshell.env("POCKETSIDE_PLUGIN")
    || decodeURIComponent(Qt.resolvedUrl("../").toString().replace(/^file:\/\//, "")).replace(/\/+$/, "")
  readonly property string servicePath: Quickshell.env("POCKETSIDE_SERVICE") || pluginDir + "/service/pocketside"
  readonly property string cardUrl: "file://" + encodeURI(pluginDir + "/bar/OnboardCard.qml")

  visible: true
  implicitWidth: Style.space(620)
  implicitHeight: Style.space(720)
  color: Commons.Color.background

  onVisibleChanged: if (!visible && cardLoader.item) cardLoader.item.stopSession(false)

  Shortcut {
    sequences: ["Escape"]
    onActivated: root.close()
  }

  Loader {
    id: cardLoader
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.verticalCenter: parent.verticalCenter
    width: Math.max(0, root.width - Style.space(48))
    height: item ? item.implicitHeight : 0
    source: root.cardUrl
    onLoaded: {
      var card = item
      if (!card) return
      card.width = Qt.binding(function() { return cardLoader.width })
      card.height = Qt.binding(function() { return card.implicitHeight })
      card.servicePath = root.servicePath
      card.startSession("")
    }
  }

  Connections {
    target: cardLoader.item
    ignoreUnknownSignals: true
    function onCloseRequested() { root.close() }
    function onTerminalRequested() {
      if (cardLoader.item) cardLoader.item.stopSession(false)
      const quoted = "'" + root.servicePath.replace(/'/g, "'\\''") + "'"
      Quickshell.execDetached(["omarchy-launch-floating-terminal-with-presentation",
        "python3 -B -I " + quoted + " setup"])
      root.close()
    }
  }

  Column {
    visible: cardLoader.status !== Loader.Ready
    anchors.centerIn: parent
    spacing: Style.spacing.md
    width: Math.min(parent.width - Style.space(48), Style.space(420))

    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: "Setup could not open here. Run pocketside setup in a terminal."
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      wrapMode: Text.Wrap
    }
    Button {
      focusable: true
      text: "Close"
      onClicked: root.close()
    }
  }
}
