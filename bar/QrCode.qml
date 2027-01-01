// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import QtQuick
import qs.Commons

// A QR code from a square matrix of "0" and "1" rows, as the wizard's backend sends it. Only a valid matrix is drawn:
// a square of at most 177 modules, every row the same length, no other characters, and a whole module size of at
// least 3 logical pixels at the space it is given. White and near-black stay fixed (a theme may have too little
// contrast), and the quiet zone is already part of the matrix. The modules never mirror in right-to-left languages.
Item {
  id: root

  property var rows: []
  property int size: 0
  property real maxExtent: Style.space(320)
  property string accessibleName: ""

  readonly property int moduleSize: size > 0 ? Math.max(1, Math.floor(maxExtent / size)) : 0
  readonly property bool valid: {
    if (!(size > 0) || size > 177 || !Array.isArray(rows) || rows.length !== size) return false
    if (moduleSize < 3) return false
    for (var i = 0; i < size; i++) {
      var row = rows[i]
      if (typeof row !== "string" || row.length !== size || !/^[01]+$/.test(row)) return false
    }
    return true
  }
  readonly property real extent: valid ? size * moduleSize : 0

  visible: valid
  implicitWidth: extent
  implicitHeight: extent
  LayoutMirroring.enabled: false
  Accessible.role: Accessible.Graphic
  Accessible.name: accessibleName !== "" ? accessibleName : "QR code"

  Rectangle {
    anchors.fill: parent
    color: "#FFFFFF"
  }

  Grid {
    id: grid
    objectName: "qrGrid"
    anchors.fill: parent
    columns: Math.max(1, root.size)
    LayoutMirroring.enabled: false

    Repeater {
      model: root.valid ? root.size * root.size : 0

      Rectangle {
        required property int index
        readonly property int matrixRow: Math.floor(index / Math.max(1, root.size))
        readonly property int matrixColumn: index % Math.max(1, root.size)

        width: root.moduleSize
        height: root.moduleSize
        color: (root.rows[matrixRow] || "").charAt(matrixColumn) === "1" ? "#111111" : "transparent"
      }
    }
  }
}
