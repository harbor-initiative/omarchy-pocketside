.pragma library
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

// The parts of options that have been taken out of the bar, until it is loaded again. Shared by the bars of all
// screens, so that each is named in the log once.
var taken = ({})

function isTaken(name, place) { return taken[name + "/" + place] === true }

function take(name, place, why) {
  var key = name + "/" + place
  if (taken[key]) return
  taken[key] = true
  console.warn("Pocketside: options/" + key + ".qml is taken out: " + why)
}

// Of the slots of a Repeater, the one to show where only one may: the highest rank among those with something to show,
// the first of equals.
function highest(slots) {
  var best = null
  for (var i = 0; i < slots.count; i++) {
    var slot = slots.itemAt(i)
    if (slot && slot.shown && (best === null || slot.rank > best.rank)) best = slot
  }
  return best
}
