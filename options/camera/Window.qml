// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import "../../bar/Safe.js" as Safe

// The sign that the phone's camera is on: "Phone camera on · Stop" at the top of every screen, under the bar, on the
// layer above fullscreen windows. The phone's camera opens only after this sign has been seen there, so it is drawn
// the moment it is made, with no fade. After 6 s it shrinks to a dot and the camera glyph; the pointer on it brings the
// words back. "Still using your phone's camera?" stays wide until it is answered.
//
// The root is a QtObject so that the bar can hide it while this computer is locked; the layer windows are bound to
// its visible property.
QtObject {
  id: root

  property var s: null
  property var act: null
  property bool visible: !!(s && s.camera && s.camera.on === true)
  readonly property var camera: s && s.camera ? s.camera : null
  property var strings: Commons.Translations { directory: Qt.resolvedUrl("i18n") }

  signal stop()
  signal keep()
  signal wideChanged(bool wide)

  onStop: if (act) act(["camera", "off"], "")
  onKeep: if (act) act(["camera", "keep"], "")

  // What the sign says: a question, a start, a dark picture, or the camera on.
  readonly property string kind: !camera ? "on"
    : camera.ask ? "ask"
    : camera.why === "starting" ? "starting"
    : !camera.live ? "paused"
    : "on"
  readonly property bool shrinkable: kind !== "ask"
  readonly property string words: kind === "ask" ? strings.t("camera.mark.ask")
    : kind === "starting" ? strings.t("camera.mark.starting")
    : kind === "paused" ? strings.t("camera.mark.paused")
    : strings.t("camera.mark.on")

  // Colours that can be read on the sign's own fill, which is opaque (the popups' background, as it is).
  readonly property color paper: Qt.rgba(Commons.Color.popups.background.r, Commons.Color.popups.background.g,
    Commons.Color.popups.background.b, 1)
  readonly property color warn: rgb(Safe.readable(Commons.Color.warning, paper, 4.6))
  readonly property color ink: rgb(Safe.readable(Commons.Color.popups.text, paper, 4.6))
  readonly property color warnFill: rgb(Safe.readable(Commons.Color.warning, paper, 4.6))
  readonly property color warnInk: rgb(Safe.pole(warnFill))
  function rgb(c) { return Qt.rgba(c.r, c.g, c.b, 1) }

  // The sign itself, once per screen. Its own state: whether it is shrunk and whether the pointer is on it.
  component Sign: Item {
    id: sign

    property bool shrunk: false
    readonly property bool wide: !root.shrinkable || !shrunk || hover.hovered
    onWideChanged: root.wideChanged(wide)

    width: wide ? row.width + Style.space(20) : Style.space(36)
    height: Style.space(28)
    LayoutMirroring.enabled: Commons.I18n.rightToLeft
    LayoutMirroring.childrenInherit: true

    Timer {
      id: shrinkTimer
      interval: 6000
      running: true
      repeat: false
      onTriggered: sign.shrunk = root.shrinkable
    }
    Connections {
      target: root
      function onKindChanged() { sign.shrunk = false; shrinkTimer.restart() }
    }

    Rectangle {
      anchors.fill: parent
      radius: height / 2
      color: root.paper
      border.width: Style.normalBorderWidth
      border.color: root.warn
    }

    HoverHandler {
      id: hover
      onHoveredChanged: if (!hovered) { sign.shrunk = false; shrinkTimer.restart() }
    }

    MouseArea {
      id: area
      anchors.fill: parent
      acceptedButtons: Qt.LeftButton
      onClicked: { sign.shrunk = false; shrinkTimer.restart() }
    }

    Row {
      id: row
      anchors.centerIn: parent
      spacing: Style.space(6)

      Rectangle {
        visible: !sign.wide
        anchors.verticalCenter: parent.verticalCenter
        width: Style.space(8)
        height: width
        radius: width / 2
        color: root.warn
      }
      Text {
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: "\u{F0100}"
        color: root.warn
        font.family: Style.font.family
        font.pixelSize: Style.font.icon
      }
      Text {
        visible: sign.wide
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: root.words
        color: root.ink
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
      Item {
        visible: sign.wide && root.kind === "ask"
        anchors.verticalCenter: parent.verticalCenter
        width: keepText.implicitWidth + Style.space(16)
        height: Style.space(24)
        Rectangle { anchors.fill: parent; radius: height / 2; color: root.warnFill }
        Text {
          id: keepText
          anchors.centerIn: parent
          textFormat: Text.PlainText
          text: strings.t("camera.mark.keep")
          color: root.warnInk
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          font.bold: true
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.keep() }
      }
      Item {
        visible: sign.wide
        anchors.verticalCenter: parent.verticalCenter
        width: stopText.implicitWidth + Style.space(12)
        height: Style.space(24)
        Rectangle {
          anchors.fill: parent
          radius: height / 2
          color: Qt.rgba(root.warn.r, root.warn.g, root.warn.b, stopArea.containsMouse ? 0.3 : 0.14)
        }
        Text {
          id: stopText
          anchors.centerIn: parent
          textFormat: Text.PlainText
          text: strings.t("camera.mark.stop")
          color: root.ink
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          font.bold: true
        }
        MouseArea {
          id: stopArea
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: root.stop()
        }
      }
    }
  }

  // One layer window per screen, top centre, under the bar, with no keyboard. The windows follow the root's visible.
  property var windows: Variants {
    model: Quickshell.screens

    delegate: Component {
      PanelWindow {
        id: win
        required property var modelData

        screen: modelData
        visible: root.visible
        color: "transparent"
        anchors { top: true }
        margins.top: Style.space(4)
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0
        implicitWidth: sign.width
        implicitHeight: sign.height

        WlrLayershell.namespace: "pocketside-camera"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

        Sign { id: sign }
      }
    }
  }
}
