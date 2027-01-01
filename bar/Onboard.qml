// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The onboarding overlay summoned by the bar item, the menu, or `omarchy-shell shell summon`. The host sets `shell`
// and `manifest` and calls open(payloadJson), close() and reads `opened`. It shows the wizard card on a dark scrim,
// keeps the keyboard on Escape, refuses to open or stay open on a locked computer, and stops the backend when it closes.
// Nothing is started until open() is called, so loading the plugin costs nothing.
Item {
  id: root

  property bool opened: false
  property var shell: null
  property var manifest: null
  property string servicePath: pluginDir + "/service/pocketside"
  property alias card: card

  readonly property string pluginDir: decodeURIComponent(Qt.resolvedUrl("../").toString().replace(/^file:\/\//, "")).replace(/\/+$/, "")

  function safeStep(value) {
    return typeof value === "string" && /^[A-Za-z0-9_-]{1,40}$/.test(value) ? value : ""
  }

  function open(payloadJson) {
    var payload = {}
    try { payload = JSON.parse(payloadJson || "{}") || {} } catch (e) {}
    if (root.shell && root.shell.sessionLocked) {
      root.opened = false
      return
    }
    var wasOpen = root.opened
    root.opened = true
    if (!wasOpen || !card.sessionActive) card.startSession(safeStep(payload.step))
    Qt.callLater(function() {
      if (!root.opened) return
      keyCatcher.forceActiveFocus()
      card.takeFocus()
    })
  }

  function close() {
    card.stopSession(false)
    root.opened = false
  }

  function dismiss() {
    root.close()
    if (root.shell && typeof root.shell.hide === "function")
      root.shell.hide((root.manifest && root.manifest.id) || "harbor-initiative.pocketside")
  }

  function escapeAction() {
    if (card.handleEscape()) return
    root.dismiss()
  }

  function openTerminal() {
    root.dismiss()
    const quoted = "'" + root.servicePath.replace(/'/g, "'\\''") + "'"
    Quickshell.execDetached(["omarchy-launch-floating-terminal-with-presentation",
      "python3 -B -I " + quoted + " setup"])
  }

  Connections {
    target: root.shell
    ignoreUnknownSignals: true
    function onSessionLockedChanged() {
      if (root.shell && root.shell.sessionLocked && root.opened) root.dismiss()
    }
  }

  OverlayWindow {
    id: window
    shown: root.opened
    WlrLayershell.namespace: "pocketside-onboarding"

    Rectangle {
      anchors.fill: parent
      color: Qt.rgba(0, 0, 0, 0.78)

      MouseArea {
        anchors.fill: parent
        onClicked: root.dismiss()
      }
    }

    Item {
      id: keyCatcher
      anchors.fill: parent
      focus: true

      Keys.onEscapePressed: root.escapeAction()

      Item {
        id: cardHolder
        anchors.centerIn: parent
        width: Math.min(card.implicitWidth, Math.max(0, keyCatcher.width - Style.space(32)))
        height: card.implicitHeight
        scale: Math.min(1,
          (keyCatcher.width - Style.space(32)) / Math.max(1, width),
          (keyCatcher.height - Style.space(32)) / Math.max(1, height))

        MouseArea {
          anchors.fill: parent
          acceptedButtons: Qt.LeftButton
          onPressed: function(mouse) { mouse.accepted = true }
          onClicked: {}
        }

        OnboardCard {
          id: card
          width: cardHolder.width
          height: card.implicitHeight
          servicePath: root.servicePath
          onCloseRequested: root.dismiss()
          onTerminalRequested: root.openTerminal()
        }
      }
    }
  }
}
