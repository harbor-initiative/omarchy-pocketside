// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The page "Set up your browser": each browser's steps with Copy beside the addresses and names, the first time's
// three plain lines, Front and Turn while the camera is on, and "Ask again" for a browser once told no. No browser
// file is changed here. Copied text goes to wl-copy on standard input, never on the command line.
Column {
  id: page

  property var s: null
  property bool locked: false
  property var act: null
  property string title: strings.t("camera.page.title")
  // The program that puts a text on the clipboard; a test gives its own, so the user's clipboard is never touched.
  property string copyCommand: "wl-copy"

  readonly property var cam: s && s.camera ? s.camera : null
  readonly property bool on: !!(cam && cam.on === true && !locked)
  readonly property bool deniedFirefox: !!(cam && cam.denied && cam.denied.indexOf("firefox") >= 0)
  readonly property bool deniedChrome: !!(cam && cam.denied && cam.denied.indexOf("google-chrome") >= 0)
  readonly property string status: {
    if (!on) return ""
    if (cam.why === "starting") return strings.t("camera.status.starting")
    if (cam.live) return strings.t("camera.status.on")
    if (cam.why === "taken") return strings.t("camera.status.taken")
    if (cam.why === "link") return strings.t("camera.status.link")
    return strings.t("camera.status.dark")
  }
  property string copied: ""
  property bool toldSent: false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  Ink { id: ink }

  width: parent ? parent.width : 0
  spacing: Style.spacing.xxs

  function tell() {
    if (!page.toldSent && page.on && page.visible && page.cam && page.cam.told === false && page.act) {
      page.toldSent = true
      page.act(["camera", "told"], "")
    }
  }
  function start() { page.tell() }
  onOnChanged: page.tell()
  onVisibleChanged: if (page.visible) page.tell()

  function copy(text) {
    if (!page.copyCommand) return
    copyProc.payload = text
    copyProc.stdinEnabled = true
    copyProc.command = [page.copyCommand]
    copyProc.running = true
    page.copied = text
    copiedTimer.restart()
  }
  Timer { id: copiedTimer; interval: 2000; repeat: false; onTriggered: page.copied = "" }

  Process {
    id: copyProc
    property string payload: ""
    onStarted: {
      if (stdinEnabled) {
        write(payload)
        payload = ""
        stdinEnabled = false
      }
    }
  }

  component Head: Text {
    width: page.width
    leftPadding: Style.space(10)
    rightPadding: Style.space(10)
    topPadding: Style.spacing.xl
    bottomPadding: Style.spacing.xxs
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    color: ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
    font.bold: true
  }

  component Plain: Text {
    width: page.width
    leftPadding: Style.space(10)
    rightPadding: Style.space(10)
    topPadding: Style.spacing.xxs
    bottomPadding: Style.spacing.xxs
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  component Step: Item {
    id: step
    required property int number
    property string words: ""
    width: page.width
    height: Math.max(num.implicitHeight, body.implicitHeight) + Style.spacing.xxs * 2

    Text {
      id: num
      x: Style.space(10)
      y: Style.spacing.xxs
      width: Style.space(18)
      textFormat: Text.PlainText
      text: step.number + "."
      color: ink.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Text {
      id: body
      x: Style.space(30)
      y: Style.spacing.xxs
      width: step.width - Style.space(40)
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: step.words
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
  }

  component Address: Item {
    id: address
    required property string text
    width: page.width
    height: copyButton.height + Style.spacing.xxs * 2

    Text {
      id: addressText
      x: Style.space(30)
      anchors.verticalCenter: parent.verticalCenter
      width: address.width - Style.space(30) - copyButton.width - Style.space(14)
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: address.text
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      font.bold: true
    }
    Act {
      id: copyButton
      x: address.width - width - Style.space(6)
      anchors.verticalCenter: parent.verticalCenter
      kind: "soft"
      text: page.copied === address.text ? strings.t("camera.copied") : strings.t("camera.copy")
      onClicked: page.copy(address.text)
    }
  }

  component Denied: Item {
    id: denied
    required property string text
    property var askArgs: []
    width: page.width
    height: Style.space(40)

    Text {
      x: Style.space(30)
      anchors.verticalCenter: parent.verticalCenter
      width: denied.width - Style.space(30) - askButton.width - Style.space(14)
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: denied.text
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Act {
      id: askButton
      x: denied.width - width - Style.space(6)
      anchors.verticalCenter: parent.verticalCenter
      kind: "soft"
      text: strings.t("camera.askAgain")
      onClicked: if (page.act) page.act(denied.askArgs, "")
    }
  }

  // The status of the camera, while it is on: one line on top.
  Plain { visible: page.on; text: page.status; font.bold: true }
  Plain { text: strings.t("camera.page.intro"); color: ink.dim; font.pixelSize: Style.font.caption }

  Row {
    visible: page.on
    x: Style.space(10)
    spacing: Style.spacing.controlGap
    Act {
      kind: "soft"
      text: strings.t("camera.front")
      onClicked: if (page.act) page.act(["camera", page.cam && page.cam.facing === "front" ? "back" : "front"], "")
    }
    Act {
      kind: "soft"
      text: strings.t("camera.turn")
      onClicked: if (page.act) page.act(["camera", "turn"], "")
    }
  }

  Head { text: strings.t("camera.firefox.head") }
  Step { number: 1; words: strings.t("camera.firefox.open") }
  Address { text: "about:config" }
  Step { number: 2; words: strings.t("camera.firefox.search") }
  Address { text: "media.webrtc.camera.allow-pipewire" }
  Step { number: 3; words: strings.t("camera.firefox.switch") }
  Denied { visible: page.deniedFirefox; text: strings.t("camera.denied.firefox"); askArgs: ["camera", "again-firefox"] }

  Head { text: strings.t("camera.chrome.head") }
  Step { number: 1; words: strings.t("camera.chrome.open") }
  Address { text: "chrome://flags/#enable-webrtc-pipewire-camera" }
  Step { number: 2; words: strings.t("camera.chrome.set") }
  Denied { visible: page.deniedChrome; text: strings.t("camera.denied.chrome"); askArgs: ["camera", "again-chrome"] }

  Head { text: strings.t("camera.first.head") }
  Plain { text: strings.t("camera.first.allow") }
  Plain { text: strings.t("camera.first.mic") }
  Plain { text: strings.t("camera.first.own") }

  Item { width: 1; height: Style.spacing.sm }
}
