// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The head of the panel, as the panels beside it have it: the phone's glyph, its name, how it stands in small
// capitals, the one filled button (open or close the phone's window) and the way to the options menu.
PanelHero {
  id: hero

  required property var panel
  property bool quiet: false      // the card below has the one filled button
  readonly property var phone: panel.phone
  readonly property bool opening: panel.running && panel.s.screen.state === "opening"
  readonly property bool opened: panel.running && panel.s.screen.state === "open"

  title: phone && phone.name !== "" ? phone.name : panel.strings.t("name")
  meta: status()
  foreground: panel.ink.head
  iconOpacity: panel.running && phone.connected ? 1 : 0.5

  function status() {
    if (!panel.running) return ""
    if (!phone.connected)
      return phone.since === null ? panel.strings.t("head.away")
        : panel.strings.t("head.notConnected").arg(panel.clock(phone.since))
    var parts = [panel.strings.t("head.connected")]
    // Full only at the top, plugged in or said to be charged; a phone that stops at its own limit, or a weak
    // charger, shows the percent
    if (phone.battery === 100 && (phone.charged || phone.charging === true)) parts.push(panel.strings.t("battery.full"))
    else if (phone.battery !== null) parts.push(panel.strings.t("battery").arg(Commons.I18n.formatNumber(phone.battery, 0)))
    if (phone.charging) parts.push(panel.strings.t("head.charging"))
    if (phone.quiet) parts.push(panel.strings.t("head.quiet"))
    return parts.join(" \u00b7 ")
  }

  iconComponent: Component {
    Text {
      textFormat: Text.PlainText
      text: hero.phone && hero.panel.running && !hero.phone.connected ? "\u{F0950}" : "\u{F011C}"
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.display
    }
  }

  trailingControl: Component {
    Row {
      spacing: Style.spacing.xs

      Act {
        kind: (enabled || hero.opening) && !hero.quiet ? "filled" : "soft"
        anchors.verticalCenter: parent.verticalCenter
        text: hero.opened ? hero.panel.strings.t("screen.close")
          : hero.opening ? hero.panel.strings.t("screen.opening") : hero.panel.strings.t("screen.open")
        iconText: hero.opening ? "\u{F0450}" : ""
        iconSpinning: hero.opening && hero.panel.open
        // nothing is opened from a locked computer; an open window can still be closed
        enabled: hero.panel.running && !hero.opening && (!hero.panel.locked || hero.opened)
        opacity: enabled || hero.opening ? 1 : 0.45
        onClicked: hero.panel.act(hero.opened ? ["screen", "close"] : ["screen", "open"])
      }
      // the dots' box reaches past the edge, so that the glyph's ink ends on it
      Item {
        anchors.verticalCenter: parent.verticalCenter
        width: dots.width - dots.inkRight - (dots.width - dots.implicitWidth) / 2
        height: dots.height

        Act {
          id: dots
          anchors.left: parent.left
          enabled: !hero.panel.locked
          iconText: "\u{F01D8}"
          tooltipText: hero.panel.strings.t("hero.options")
          width: Math.max(40, Style.space(32))
          horizontalPadding: 0
          onClicked: if (!hero.panel.locked) hero.panel.menuRequested()
        }
      }
    }
  }
}
