// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Checks and cuts everything the bar reads from $XDG_RUNTIME_DIR/pocketside/state.json. Every value of the file is
// untrusted: a wrong type gives the default, never an exception, and text is cut to its limit. Pure JavaScript with
// no imports, so that tests/bar_safe.py can load it with node.

var MAX_TEXT = 2000
var MAX_FILE = 120000
var MAX_ROWS = 200
var NAME_RE = /^[a-z]{2,12}$/
var CORE = ["clipboard", "codes", "replies", "photos", "save", "links", "keys", "dock"]
var NEEDS_ACTIONS = ["setup", "update", "start", "reconnect"]
// The names of the core that `ready` may give (the options are all the others).
var CORE_READY = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]
// The places an option can fill, each by a file of that name in its folder (OPTIONS.md).
var PLACES = ["Row", "Page", "Tile", "Card", "Line", "AlertsHead", "AlertItem", "PhotosHead", "PhotoItem", "Glyph",
  "Window"]

function isObj(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v)
}

// Text as plain text, cut to a length. Control characters and line separators become spaces, and the marks that
// turn the direction of writing are taken out. A character written as two halves is never cut in two.
function str(v, max) {
  if (typeof v !== "string") return ""
  var s = v.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u0085\u2028\u2029]/g, " ")
    .replace(/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "")
  var cap = max > 0 ? max : MAX_TEXT
  if (s.length <= cap) return s
  var last = s.charCodeAt(cap - 1)
  return s.slice(0, last >= 0xd800 && last <= 0xdbff ? cap - 1 : cap)
}

// A name cut to fit, with an ellipsis: at a space where one is past the middle, never half a symbol.
// Anything but text is empty; a max that is not a whole number of at least 2 keeps the glyph's 6.
function short(text, max) {
  var t = str(text)
  var cap = typeof max === "number" && isFinite(max) && max >= 2 ? Math.floor(max) : 6
  if (t.length <= cap) return t
  var cut = t.slice(0, cap - 1)
  var last = cut.charCodeAt(cut.length - 1)
  if (last >= 0xd800 && last <= 0xdbff) cut = cut.slice(0, -1)
  else if (t.charAt(cut.length) !== " " && cut.lastIndexOf(" ") > cap / 2) cut = cut.slice(0, cut.lastIndexOf(" "))
  return cut.replace(/\s+$/, "") + "\u2026"
}

function num(v) {
  return typeof v === "number" && isFinite(v) ? v : null
}

function bool(v) {
  return v === true
}

function arr(v, max) {
  return Array.isArray(v) ? v.filter(isObj).slice(0, max > 0 ? max : MAX_ROWS) : []
}

function oneOf(v, allowed, fallback) {
  return Array.isArray(allowed) && allowed.indexOf(v) >= 0 ? v : fallback
}

// A name of a part or option: short, lower case letters only. Anything else is no name (it is used in a path).
function nameOk(v) {
  return typeof v === "string" && NAME_RE.test(v)
}

// Names from the state: each one that is a name, no repeats, at most 40.
function namesOf(v, max) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < max; i++) {
    if (nameOk(v[i]) && out.indexOf(v[i]) < 0) out.push(v[i])
  }
  return out
}

// The switches the state or the settings name: each is on only when it says true. A name that is not there is not a
// switch of this copy.
function switchesOf(o) {
  var out = {}
  Object.keys(isObj(o) ? o : {}).filter(nameOk).slice(0, 60).forEach(function(k) { out[k] = o[k] === true })
  return out
}

// An error with its sentence: null when there is no sentence.
function errorOf(v) {
  if (!isObj(v)) return null
  var text = str(v.text, MAX_TEXT)
  if (text === "") return null
  return { code: str(v.code, 40), text: text }
}

// Compares two dotted versions ("0.1.0"): -1, 0 or 1. A part that is not a number counts as 0.
function compareVersions(a, b) {
  var x = String(a || "").split("."), y = String(b || "").split(".")
  for (var i = 0; i < 3; i++) {
    var p = parseInt(x[i], 10) || 0, q = parseInt(y[i], 10) || 0
    if (p !== q) return p < q ? -1 : 1
  }
  return 0
}

// A time in seconds: a positive number, or null.
function timeOf(v) {
  var n = num(v)
  return n !== null && n > 0 && n <= 4e9 ? n : null
}

// A picture's or a file's path: absolute, short, without "..", and without control characters.
function plainPath(path) {
  if (typeof path !== "string" || path.length < 2 || path.length > 4096) return false
  if (path.charAt(0) !== "/" || path.indexOf("..") >= 0) return false
  return !/[\u0000-\u001f\u007f]/.test(path)
}

// A file the phone shared, as the state gives it: below one of our "From phone" folders and nothing else.
function fromPhoneOk(path) {
  return plainPath(path) && /\/From phone\/[^\/]+$/.test(path)
}

// A thumbnail: a file the service made in the runtime folder, or a file in a "From phone" folder.
function thumbOk(path, runtimeDir) {
  if (!plainPath(path)) return false
  if (typeof runtimeDir === "string" && runtimeDir.length > 0 && path.indexOf(runtimeDir + "/pocketside/") === 0) return true
  return fromPhoneOk(path)
}

// An alert, with the words the service gives it. A login code is only marked: the state holds no digits.
function alertOf(a) {
  var a = isObj(a) ? a : {}
  return {
    id: str(a.id, 80),
    pkg: str(a.pkg, 200),
    app: str(a.app, 120),
    title: str(a.title, 300),
    text: str(a.text, MAX_TEXT),
    when: num(a.when),
    seen: str(a.seen, 80),
    code: bool(a.code),
    reply: bool(a.reply),
    clear: bool(a.clear),
    open: bool(a.open),
    status: oneOf(a.status, ["sending", "sent", "unconfirmed"], null),
    sent: num(a.sent) || 0,
    tried: num(a.tried) || 0,
    refused: oneOf(a.refused, ["gone", "unsent"], null),
    icon: str(a.icon, 400),
    mark: a.mark === true
  }
}

function photoOf(p, runtimeDir) {
  var p = isObj(p) ? p : {}
  var thumb = str(p.thumb, 400)
  return {
    id: str(p.id, 80),
    kind: p.kind === "pdf" ? "pdf" : "image",
    name: str(p.name, 200),
    when: num(p.when),
    thumb: thumbOk(thumb, runtimeDir) ? thumb : "",
    path: fromPhoneOk(p.path) ? p.path : ""
  }
}

// The newest photos, or an option's own list in the same shape.
function photosOf(o, runtimeDir) {
  var o = isObj(o) ? o : {}
  return {
    state: oneOf(o.state, ["idle", "loading", "ready", "error"], "idle"),
    items: arr(o.items, 24).map(function(p) { return photoOf(p, runtimeDir) }),
    error: errorOf(o.error)
  }
}

// What an option keeps in the state under its own name, for its parts: the same shapes, with every text cut and
// plain, and nothing deeper than four levels. A path in it is the part's own to check.
function clean(v, depth) {
  if (typeof v === "string") return str(v, MAX_TEXT)
  if (typeof v === "number") return isFinite(v) ? v : null
  if (typeof v === "boolean") return v
  if (v === null || typeof v !== "object" || depth >= 4) return null
  if (Array.isArray(v)) return v.slice(0, 100).map(function(x) { return clean(x, depth + 1) })
  var out = {}
  Object.keys(v).slice(0, 40).forEach(function(k) { if (k !== "__proto__") out[str(k, 40)] = clean(v[k], depth + 1) })
  return out
}

// What the bar reads of an option.json: its title and the places it has files for.
function optionOf(raw) {
  var o = null
  try { o = JSON.parse(raw) } catch (e) {}
  var has = isObj(o) && Array.isArray(o.bar) ? o.bar : []
  return {
    title: isObj(o) ? str(o.title, 80) : "",
    places: PLACES.filter(function(p) { return has.indexOf(p) >= 0 })
  }
}

// Shared by the phone: "file" with a name (the file's name, and a size), "text" or "link" with the words themselves.
function askOf(a) {
  var a = isObj(a) ? a : {}
  var kind = oneOf(a.kind, ["file", "text", "link"], null)
  var n = num(a.n)
  if (kind === null || n === null || n < 1 || n % 1 !== 0) return null
  return { n: n, kind: kind, name: str(a.name, 2000), size: num(a.size) || 0, until: timeOf(a.until) || 0 }
}

// What needs the user: a sentence, and the one action its button does. Null when there is no need.
function needsOf(o) {
  if (!isObj(o)) return null
  var text = str(o.text, MAX_TEXT)
  var code = str(o.code, 40)
  if (text === "" && code === "") return null
  return { code: code, text: text, action: oneOf(o.action, NEEDS_ACTIONS, null), label: str(o.label, 80) }
}

function screenOf(o) {
  var o = isObj(o) ? o : {}
  var ratio = num(o.ratio), corner = num(o.corner)
  return {
    state: oneOf(o.state, ["closed", "opening", "open", "locked"], "closed"),
    error: errorOf(o.error),
    ratio: ratio !== null && ratio > 0.2 && ratio < 6 ? ratio : null,
    corner: corner !== null && corner >= 0 && corner < 1 ? corner : 0
  }
}

// The phone's own state: its name, model and connection. Every key is there after a parse.
function phoneOf(o) {
  var o = isObj(o) ? o : {}
  return {
    name: str(o.name, 120),
    model: str(o.model, 120),
    connected: bool(o.connected),
    app: bool(o.app),
    bridge: bool(o.bridge),
    since: timeOf(o.since),
    reason: errorOf(o.reason),
    battery: (function(b) { var n = num(b); return n !== null && n >= 0 && n <= 100 ? n : null })(o.battery),
    charging: o.charging === true ? true : o.charging === false ? false : null,
    charged: bool(o.charged),
    quiet: bool(o.quiet),
    locked: o.locked === true ? true : o.locked === false ? false : null
  }
}

// The state, normalised. null: no file. { newer: true }: a state of a later service than this bar knows.
// { bad: true }: anything else that is not a version 1 state. Otherwise every key is present and typed.
function parseState(raw, runtimeDir) {
  if (typeof raw !== "string" || raw.trim() === "") return null
  if (raw.length > MAX_FILE) return /^\s*\{\s*"v"\s*:\s*([2-9]|[1-9]\d)/.test(raw.slice(0, 64)) ? { newer: true } : { bad: true }
  var o
  try {
    o = JSON.parse(raw)
  } catch (e) {
    return { bad: true }
  }
  if (isObj(o) && typeof o.v === "number" && o.v > 1) return { newer: true }
  if (!isObj(o) || o.v !== 1) return { bad: true }

  var transfer = isObj(o.transfer) ? o.transfer : null
  var needs = needsOf(o.needs)
  var on = switchesOf(o.on)
  var ready = namesOf(o.ready, 40)
  var show = isObj(o.show) ? str(o.show.id, 80) : ""
  var out = {
    // seconds: a time in any other unit is no time, and the state then counts as old
    time: timeOf(o.time) || 0,
    version: str(o.version, 20),
    proto: num(o.proto) || 0,
    phone: phoneOf(isObj(o.phone) ? o.phone : {}),
    screen: screenOf(isObj(o.screen) ? o.screen : {}),
    sound: bool(o.sound),
    alerts: arr(o.alerts, MAX_ROWS).map(alertOf),
    unread: Math.max(0, Math.min(99999, Math.floor(num(o.unread) || 0))),
    paused_until: o.paused_until === "resume" ? "resume" : timeOf(o.paused_until),
    silenced: arr(o.silenced, 100).map(function(s) { return { pkg: str(s.pkg, 200), app: str(s.app, 120) } }),
    show: show !== "" ? { id: show, seq: num(o.show && o.show.seq) || 0 } : null,
    replied: (function(r) { var out = {}; if (isObj(r)) Object.keys(r).slice(0, 40).forEach(function(k) { out[str(k, 80)] = num(r[k]) || 0 }); return out })(o.replied),
    run: str(o.run, 16),
    // unknown counts as locked
    locked: o.locked !== false,
    alerts_out: o.alerts_out === true,
    photos: photosOf(o.photos, runtimeDir),
    // the photo lists of options, by the option's name
    lists: {},
    transfer: transfer ? {
      name: str(transfer.name, 200),
      done: Math.max(0, num(transfer.done) || 0),
      total: Math.max(0, num(transfer.total) || 0),
      direction: transfer.direction === "from_phone" ? "from_phone" : "to_phone"
    } : null,
    ask: arr(o.ask, 20).map(askOf).filter(function(a) { return a !== null }),
    needs: needs,
    on: on,
    // what is built and works right now: the core names, the switches that are on, and the options loaded
    ready: ready,
    broken: namesOf(o.broken, 40),
    impossible: namesOf(o.impossible, 60)
  }
  ready.forEach(function(n) {
    if (CORE_READY.indexOf(n) >= 0 || n in out || !isObj(o[n])) return
    out[n] = clean(o[n], 0)
    if (Array.isArray(o[n].items)) out.lists[n] = photosOf(o[n], runtimeDir)
  })
  return out
}

// The app's icon must sit inside the runtime folder's icon folder to be shown.
function iconOk(path, runtimeDir) {
  return plainPath(path) && typeof runtimeDir === "string" && runtimeDir.length > 0
    && path.indexOf(runtimeDir + "/pocketside/icons/") === 0
}

// The letter on a tile that stands in for an icon: the name's first one, past any punctuation.
function initial(name) {
  var t = str(name, 120).replace(/^[\s<>"'`()\[\]{}.,:;\-_#@!?*\/\\|=+~&%$^]+/, "")
  if (t === "") return "?"
  var code = t.charCodeAt(0)
  return t.slice(0, code >= 0xd800 && code <= 0xdbff ? 2 : 1).toUpperCase()
}

// How long ago, for the end of a row. Kinds: "now", "min" (with value), "time" (earlier today), "day" (the
// last six days), "date". null when the time is not known.
function age(when, now) {
  var w = num(when)
  if (w === null || w <= 0) return null
  var s = now - w
  if (s < 60) return { kind: "now", value: 0 }
  if (s < 3600) return { kind: "min", value: Math.floor(s / 60) }
  if (new Date(w * 1000).toDateString() === new Date(now * 1000).toDateString()) return { kind: "time", value: 0 }
  return { kind: s < 6 * 86400 ? "day" : "date", value: 0 }
}

// ---------- contrast. Colours are { r, g, b } from 0 to 1 (a QML colour will do).

// A colour as numbers from 0 to 1; anything else is black.
function rgb(c) {
  var ok = isObj(c) && typeof c.r === "number" && typeof c.g === "number" && typeof c.b === "number"
  return ok ? c : { r: 0, g: 0, b: 0 }
}

function luminance(input) {
  var c = rgb(input)
  function part(v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
  return 0.2126 * part(c.r) + 0.7152 * part(c.g) + 0.0722 * part(c.b)
}

function contrast(a, b) {
  var x = luminance(a), y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

// `share` of a, the rest of b.
function mix(input, backInput, share) {
  var a = rgb(input), b = rgb(backInput)
  return { r: a.r * share + b.r * (1 - share), g: a.g * share + b.g * (1 - share), b: a.b * share + b.b * (1 - share) }
}

// Black or white, whichever can stand out more against the ground.
function pole(ground) {
  var black = { r: 0, g: 0, b: 0 }, white = { r: 1, g: 1, b: 1 }
  return contrast(black, ground) > contrast(white, ground) ? black : white
}

// Second-rank text: the text colour, faded toward the ground as far as `target` allows.
function faded(text, ground, target) {
  for (var k = 70; k < 100; k += 2) {
    var c = mix(text, ground, k / 100)
    if (contrast(c, ground) >= target) return c
  }
  return readable(text, ground, target)
}

// A colour kept as it is where it can be read, else moved toward black or white until it can.
function readable(color, ground, target) {
  var end = pole(ground)
  for (var k = 100; k >= 0; k -= 4) {
    var c = mix(color, end, k / 100)
    if (contrast(c, ground) >= target) return c
  }
  return end
}

// The kit's head writes its small capitals in the title's colour darkened 1.4 times (Qt.darker). The title's
// colour is moved just far enough that those can still be read.
function headColor(text, ground, target) {
  var end = pole(ground)
  for (var k = 100; k >= 0; k -= 2) {
    var c = mix(text, end, k / 100)
    if (contrast({ r: c.r / 1.4, g: c.g / 1.4, b: c.b / 1.4 }, ground) >= target) return c
  }
  return end
}
