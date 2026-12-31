// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The line under the tiles for the phone's music: the four keys the phone's player accepts. The title and artist
// stand in the media controls on the session bus, never in the state file.
Row {
  id: line

  property var s: null
  property var act: null
  property bool locked: false
  property bool connected: false
  readonly property bool shown: !locked && connected

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  visible: shown
  width: parent ? parent.width : 0
  spacing: Style.spacing.controlGap
  topPadding: Style.spacing.controlGap

  Text {
    anchors.verticalCenter: parent.verticalCenter
    text: strings.t("music.title")
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
  Act {
    kind: "soft"
    text: strings.t("music.previous")
    onClicked: if (line.act) line.act(["media", "previous"])
  }
  Act {
    kind: "soft"
    text: strings.t("music.play")
    onClicked: if (line.act) line.act(["media", "play"])
  }
  Act {
    kind: "soft"
    text: strings.t("music.pause")
    onClicked: if (line.act) line.act(["media", "pause"])
  }
  Act {
    kind: "soft"
    text: strings.t("music.next")
    onClicked: if (line.act) line.act(["media", "next"])
  }
}
