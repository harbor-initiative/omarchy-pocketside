// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The page before there is a running service: "Set up", "Finish setup" or "Starting", with the panel's own head.
// Setting up and finishing open the graphical wizard; a second button keeps the terminal setup one click away.
// Each line says one thing, in plain words.
Column {
  id: setup

  required property var panel
  readonly property string status: panel.status
  readonly property bool toDo: status === "setup" || status === "finish"

  spacing: Style.spacing.md

  PanelHero {
    width: parent.width
    title: setup.panel.strings.t(setup.status === "setup" ? "setup.title"
      : setup.status === "finish" ? "finish.title" : "starting.title")
    meta: setup.panel.strings.t(setup.status === "setup" ? "setup.state"
      : setup.status === "finish" ? "finish.state" : "starting.state")
    foreground: setup.panel.ink.head
    iconComponent: Component {
      Text {
        textFormat: Text.PlainText
        text: "\u{F011C}"
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.display
      }
    }
  }

  Repeater {
    model: setup.status === "setup" ? ["setup.what", "setup.puts", "setup.reads", "setup.asks"]
      : setup.status === "finish" ? ["finish.why"] : ["starting.text"]
    delegate: Text {
      required property string modelData
      width: setup.width
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: setup.panel.strings.t(modelData)
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
  }

  Flow {
    visible: setup.toDo
    width: parent.width
    spacing: Style.spacing.controlGap

    Act {
      kind: "filled"
      enabled: !setup.panel.locked
      text: setup.panel.strings.t(setup.status === "setup" ? "setup.button" : "finish.button")
      onClicked: if (!setup.panel.locked) setup.panel.need("setup")
    }
    Act {
      kind: "soft"
      enabled: !setup.panel.locked
      text: setup.panel.strings.t("setup.terminal")
      onClicked: if (!setup.panel.locked) setup.panel.need("setup-terminal")
    }
  }
}
