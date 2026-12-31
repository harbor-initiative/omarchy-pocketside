.pragma library
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

// Omarchy draws one bar on each screen, and so one BarWidget on each. What must be there once only, the floating
// windows of the options, is loaded by the one that leads: the first that came, and when it goes the next. This
// file is shared by all of them.
var members = []

function tell() {
  for (var i = 0; i < members.length; i++) members[i].lead = i === 0
}

function join(member) {
  if (members.indexOf(member) < 0) members.push(member)
  tell()
}

function leave(member) {
  members = members.filter(function(m) { return m !== member })
  tell()
}
