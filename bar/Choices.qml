// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe

// "What may it do?": the eight core switches, the picture's size and quality, and every option with its switch.
// Values come from settings.json (the service writes it); what is built and broken comes from the state.
Column {
  id: choices

  required property var panel
  readonly property var s: panel.s

  readonly property var settings: {
    try {
      var o = JSON.parse(settingsFile.text)
      return o !== null && typeof o === "object" ? o : {}
    } catch (e) {
      return {}
    }
  }
  readonly property var on: Safe.isObj(settings.on) ? settings.on : {}
  readonly property string size: ["auto", "small", "large"].indexOf(settings.size) >= 0 ? settings.size : "auto"
  readonly property string quality: ["low", "medium", "high"].indexOf(settings.quality) >= 0 ? settings.quality : "medium"

  // Every option that may be shown: named in the settings, ready, or broken. The core's own names are not options.
  readonly property var optionNames: {
    var seen = {}, out = []
    function add(n) {
      if (Safe.nameOk(n) && !seen[n] && Safe.CORE.indexOf(n) < 0 && Safe.CORE_READY.indexOf(n) < 0) {
        seen[n] = true
        out.push(n)
      }
    }
    Object.keys(on).slice(0, 60).forEach(add)
    s.ready.forEach(add)
    s.broken.forEach(add)
    return out
  }

  WatchedFile {
    id: settingsFile
    path: choices.panel.settingsPath
  }

  spacing: Style.spacing.xxs

  Repeater {
    model: Safe.CORE
    delegate: CoreChoice {
      required property string modelData
      panel: choices.panel
      name: modelData
      on: choices.on[modelData] === true
      width: choices.width
    }
  }

  PanelSeparator { foreground: Commons.Color.popups.text }
  SectionHead { title: choices.panel.strings.t("choices.picture") }

  Repeater {
    model: [["size", ["auto", "small", "large"]], ["quality", ["low", "medium", "high"]]]
    delegate: Item {
      id: line
      required property var modelData
      readonly property string key: modelData[0]
      width: choices.width
      height: Math.max(label.implicitHeight, picks.implicitHeight)

      Text {
        id: label
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: choices.panel.strings.t("choices." + line.key)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
      Row {
        id: picks
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.spacing.sm

        Repeater {
          model: line.modelData[1]
          delegate: Act {
            required property string modelData
            // the one in use is in the accent, as an option that is on is in a tile
            readonly property bool chosen: (line.key === "size" ? choices.size : choices.quality) === modelData
            kind: "soft"
            tone: chosen ? choices.panel.ink.litAccent : Commons.Color.popups.text
            background: chosen ? Util.alpha(Commons.Color.accent, 0.16) : Style.normalFill
            text: choices.panel.strings.t("choices." + line.key + "." + modelData)
            onClicked: choices.panel.act(["set", line.key, modelData])
          }
        }
      }
    }
  }

  PanelSeparator { visible: options.implicitHeight > 0; foreground: Commons.Color.popups.text }
  SectionHead { visible: options.implicitHeight > 0; title: choices.panel.strings.t("choices.options") }
  Text {
    visible: options.implicitHeight > 0
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    wrapMode: Text.Wrap
    bottomPadding: Style.spacing.sm
    textFormat: Text.PlainText
    text: choices.panel.strings.t("choices.restart")
    color: choices.panel.ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
  }

  Column {
    id: options
    width: parent.width
    spacing: Style.spacing.xxs

    Repeater {
      model: choices.optionNames
      delegate: ChoiceOption {
        required property string modelData
        panel: choices.panel
        name: modelData
        width: options.width
        on: choices.on[modelData] === true
        broken: choices.s.broken.indexOf(modelData) >= 0
        impossible: choices.s.impossible.indexOf(modelData) >= 0
      }
    }
  }
}
