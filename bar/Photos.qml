// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Safe.js" as Safe

// Photos and scans: the newest four in one row, the others behind "More", and the way to send files. With none,
// only the head stands. An option may add a control to the head (PhotosHead.qml), which may show the option's own list
// in place of the newest, and something in a photo's upper corner (PhotoItem.qml). While this computer is locked
// nothing of it shows.
Column {
  id: photos

  required property var panel
  property bool all: false
  readonly property bool built: panel.has("photos")
  readonly property var heads: panel.places.PhotosHead || []
  // The option whose list is shown in place of the newest photos, or "".
  property int tick: 0
  readonly property string source: {
    tick
    for (var i = 0; i < headParts.count; i++) {
      var slot = headParts.itemAt(i), part = slot ? slot.part : null
      // only a list the state has: a name like "constructor" is none
      if (part !== null && typeof part.source === "string" && panel.s.lists.hasOwnProperty(part.source))
        return part.source
    }
    return ""
  }
  readonly property var list: source !== "" ? panel.s.lists[source] : built ? panel.s.photos : null
  // An option's list brings its own line and Retry; the core's loading and error block would stand beside them.
  readonly property bool optionList: source !== ""
  readonly property var items: list !== null && !panel.locked ? list.items : []
  readonly property string how: list !== null ? list.state : "idle"
  readonly property var noPhoto: ({ kind: "image", name: "", thumb: "" })
  // The first photo tile on show, for the keyboard after toPictures.
  function firstTile() {
    for (var i = 0; i < tiles.count; i++) {
      var tile = tiles.itemAt(i)
      if (tile && tile.visible) return tile
    }
    return null
  }
  readonly property real tile: Math.floor((width - Style.spacing.controlGap * 3) / 4)
  readonly property bool shown: panel.onMain && !panel.locked
    && (panel.has("photos") || panel.has("send") || heads.length > 0)
  visible: shown
  spacing: Style.spacing.xs

  SectionHead {
    title: photos.built || photos.heads.length > 0 ? photos.panel.strings.t("photos.title") : ""

    Repeater {
      id: headParts
      model: ScriptModel { values: photos.heads }
      onItemAdded: photos.tick++
      onItemRemoved: Qt.callLater(function() { photos.tick++ })
      delegate: PanelPart {
        panel: photos.panel
        place: "PhotosHead"
        widest: Style.space(200)
        tallest: Style.space(44)
        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
      }
    }
    Act {
      visible: photos.panel.has("send")
      text: photos.panel.strings.t("files.send")
      onClicked: photos.panel.act(["send"])
    }
  }

  Text {
    visible: !photos.optionList && photos.how === "loading"
    width: parent.width
    horizontalAlignment: Text.AlignLeft
    textFormat: Text.PlainText
    text: photos.panel.strings.t("photos.loading")
    color: photos.panel.ink.dim
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Item {
    visible: !photos.optionList && photos.how === "error"
    width: parent.width
    height: Math.max(wrong.implicitHeight, retry.height)

    Text {
      id: wrong
      anchors.left: parent.left
      anchors.right: retry.left
      anchors.rightMargin: Style.spacing.controlGap
      anchors.verticalCenter: parent.verticalCenter
      horizontalAlignment: Text.AlignLeft
      wrapMode: Text.Wrap
      maximumLineCount: 4
      elide: Text.ElideRight
      textFormat: Text.PlainText
      text: photos.list !== null && photos.list.error ? photos.list.error.text
        : photos.panel.strings.t("photos.error")
      color: Commons.Color.urgent
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Act {
      id: retry
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      kind: "soft"
      text: photos.panel.strings.t("photos.retry")
      onClicked: photos.panel.act(["photos", "refresh"])
    }
  }

  Grid {
    id: grid
    visible: photos.items.length > 0
    columns: 4
    spacing: Style.spacing.controlGap

    Repeater {
      id: tiles
      model: ScriptModel { values: photos.items.map(function(p) { return p.id }) }

      delegate: Rectangle {
        id: tileItem
        required property string modelData
        required property int index
        readonly property var photo: photos.panel.byId(photos.items, modelData, photos.noPhoto)
        readonly property bool hasThumb: Safe.thumbOk(photo.thumb, photos.panel.runtimeDir)
        readonly property bool hot: tileMouse.containsMouse || activeFocus
        readonly property string keyGroup: "photos"
        // The option's part in this photo's corner that has a choice going on, or null: a press is then its own.
        property int tick: 0
        readonly property var chooser: {
          tick
          for (var i = 0; i < corner.count; i++) {
            var slot = corner.itemAt(i)
            if (slot && slot.part !== null && slot.part.picking === true) return slot
          }
          return null
        }
        visible: photos.all || index < 4
        width: photos.tile
        height: width
        radius: Style.cornerRadius
        color: Style.normalFill
        activeFocusOnTab: true

        function click() {
          if (chooser !== null) chooser.call("press")
          else photos.panel.act(["photo", "get", tileItem.modelData])
        }

        // Drag out. The file is fetched while the button is held; the drag starts once the state has its
        // `path`, if the button is still held. Let go before that: `photo get`, as a click does.
        readonly property string finished: photo.path
        property bool wanted: false
        property bool dragging: false

        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.mimeData: ({ "text/uri-list": Util.fileUrl(tileItem.finished) + "\r\n" })
        Drag.imageSource: tileItem.hasThumb ? Util.fileUrl(tileItem.photo.thumb) : ""
        // Qt ends an automatic drag by itself at the drop or the cancel; that is where the panel gets its own back.
        Drag.onActiveChanged: if (!Drag.active && tileItem.dragging) tileItem.endDrag()

        onFinishedChanged: if (wanted) startDrag()

        function wantDrag() {
          if (chooser !== null) return
          wanted = true
          if (finished !== "") startDrag()
          else photos.panel.act(["photo", "fetch", tileItem.modelData])
        }
        function startDrag() {
          if (dragging || !wanted || finished === "" || !tileMouse.pressed) return
          dragging = true
          photos.panel.photoDrag(true)
          Drag.active = true
        }
        function endDrag() {
          wanted = false          // the drop has it: letting go is no click
          dragging = false
          Drag.active = false
          photos.panel.photoDrag(false)
        }
        // The button was let go: a drag ends (its drop was already taken), or a press that moved but found no file
        // to drag gets the copy a click gives.
        function letGo() {
          var moved = wanted
          wanted = false
          if (dragging) endDrag()
          else if (moved) photos.panel.act(["photo", "get", tileItem.modelData])
        }
        // Something else took the press: nothing is copied, and nothing is said.
        function giveUp() {
          wanted = false
          if (dragging) endDrag()
        }
        Component.onDestruction: if (dragging) photos.panel.photoDrag(false)
        // A lock or a closed panel ends a drag: the mask goes back with it.
        Connections {
          target: photos.panel
          function onLockedChanged() { if (photos.panel.locked && tileItem.dragging) tileItem.endDrag() }
        }
        // P is the keyboard's way to the mark in the corner: press() of the part that has one. A held P presses once.
        function pressKey(event) {
          if (event.key !== Qt.Key_P || (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) return
          var slot = chooser !== null ? chooser : presser()
          if (slot === null) return
          if (!event.isAutoRepeat) slot.call("press")
          event.accepted = true
        }
        function presser() {
          for (var i = 0; i < corner.count; i++) {
            var slot = corner.itemAt(i)
            if (slot && slot.drawn && typeof slot.part.press === "function") return slot
          }
          return null
        }
        Keys.onPressed: function(event) { pressKey(event) }
        Keys.onReturnPressed: function(event) { if (!event.isAutoRepeat) click() }
        Keys.onEnterPressed: function(event) { if (!event.isAutoRepeat) click() }
        Keys.onSpacePressed: function(event) { if (!event.isAutoRepeat) click() }

        Image {
          anchors.fill: parent
          visible: tileItem.hasThumb
          source: visible ? Util.fileUrl(tileItem.photo.thumb) : ""
          sourceSize: Qt.size(width * 2, height * 2)
          fillMode: Image.PreserveAspectCrop
          asynchronous: true
          smooth: true
        }
        Text {
          anchors.centerIn: parent
          visible: !tileItem.hasThumb
          textFormat: Text.PlainText
          text: photos.panel.strings.t(tileItem.photo.kind === "pdf" ? "photos.pdf" : "photos.image")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
        }
        // A small mark for a PDF, always visible.
        Rectangle {
          visible: tileItem.photo.kind === "pdf"
          anchors.top: parent.top
          anchors.right: parent.right
          anchors.margins: Style.spacing.xxs
          width: pdfMark.implicitWidth + Style.spacing.xs * 2
          height: pdfMark.implicitHeight + Style.spacing.xxs * 2
          radius: Style.cornerRadius
          color: Util.alpha(Commons.Color.popups.background, 0.85)
          Text {
            id: pdfMark
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: photos.panel.strings.t("photos.pdf")
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
          }
        }
        // The name shows on hover or keyboard focus only.
        Rectangle {
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.bottom: parent.bottom
          height: nameText.implicitHeight + Style.spacing.xxs * 2
          color: Util.alpha(Commons.Color.popups.background, 0.85)
          opacity: tileItem.hot ? 1 : 0
          Text {
            id: nameText
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: Style.spacing.xxs
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            text: tileItem.photo.name
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
          }
        }
        // where the keyboard is, over the picture
        Rectangle {
          anchors.fill: parent
          radius: tileItem.radius
          color: "transparent"
          border.width: tileItem.activeFocus ? Style.space(2) : 0
          border.color: Commons.Color.accent
        }
        MouseArea {
          id: tileMouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          property real startX: 0
          property real startY: 0
          property bool moved: false
          property bool armed: false
          // a mouse that moves on a photo takes the photo; else the list under it would follow and end the drag
          preventStealing: armed

          // A press without moving is a click: a copy, with the pop-up. The mouse drags a photo out; a finger on a
          // photo scrolls the panel, as anywhere else in it.
          onPressed: function(m) {
            startX = m.x; startY = m.y; moved = false
            armed = m.source === Qt.MouseEventNotSynthesized       // a real mouse or touchpad, not a finger
          }
          onPositionChanged: function(m) {
            if (!pressed || moved || !armed) return
            if (Math.abs(m.x - startX) + Math.abs(m.y - startY) <= Style.space(8)) return
            moved = true
            tileItem.wantDrag()
          }
          onReleased: { tileItem.letGo(); armed = false }     // the next press may be a finger's
          onCanceled: { tileItem.giveUp(); armed = false }
          onClicked: if (!moved) tileItem.click()
        }
        // last, so that it takes its own presses; mirrored writing puts it in the other corner
        Row {
          anchors.top: parent.top
          anchors.left: parent.left
          anchors.margins: Style.spacing.xxs
          spacing: Style.spacing.xxs
          Repeater {
            id: corner
            model: ScriptModel { values: photos.panel.places.PhotoItem || [] }
            onItemAdded: tileItem.tick++
            onItemRemoved: Qt.callLater(function() { tileItem.tick++ })
            delegate: PanelPart {
              panel: photos.panel
              place: "PhotoItem"
              subject: tileItem.photo
              widest: Style.space(28)
              tallest: Style.space(28)
            }
          }
        }
      }
    }
  }

  Item {
    visible: photos.items.length > 4
    width: parent.width
    height: moreButton.height

    Act {
      id: moreButton
      anchors.left: parent.left
      anchors.leftMargin: -horizontalPadding - Style.space(1)
      tone: photos.panel.ink.dim
      text: photos.panel.strings.t(photos.all ? "alerts.showFewer" : "photos.more")
      onClicked: photos.all = !photos.all
    }
  }
}
