// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

// The camera switch beside Clipboard and Sound: on/off, and the browser page on the first use.
Tile {
  id: tile

  property var s: null
  property var act: null
  readonly property var cam: s && s.camera ? s.camera : null
  readonly property bool cameraOn: !!(cam && cam.on === true)
  readonly property bool starting: !!(cam && cam.why === "starting")
  readonly property bool paused: !!(cam && cam.on === true && cam.live !== true)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  on: tile.cameraOn
  accentValue: tile.cameraOn
  icon: "\u{F0100}"
  name: strings.t("camera.tile")
  value: tile.starting ? strings.t("camera.tile.starting")
    : tile.cameraOn ? (tile.paused ? strings.t("camera.tile.paused") : strings.t("camera.tile.on"))
    : strings.t("camera.tile.off")
  tooltipText: strings.t("camera.menu")

  onClicked: {
    if (!tile.act) return
    if (tile.cameraOn) { tile.act(["camera", "off"], ""); return }
    tile.act(["camera", "on"], "")
    if (tile.cam && tile.cam.told === false) tile.openPage()
  }
}
