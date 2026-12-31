.pragma library
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

// The rules of "Quick add": understand(text, now, hand) reads one typed line. English, fixed,
// no clock of its own, no Intl, no locale functions; wall time counted by Date.UTC only. It runs in Qt's V4,
// which has no look-behind, no \p{...} and no named groups, so none is used here.
// The steps: clean, find the kind word, hide quoted parts, scan (one table per sort of thing), sort what was
// found, work out the moment, write the line.

var KINDS = { reminder: "Reminder", timer: "Timer", alarm: "Alarm", event: "Event", note: "Note" }
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
var DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
var PART_HOUR = { morning: 9, afternoon: 14, evening: 18, night: 20, tonight: 20 }

var SAY = {
  repeat: "Repeats can't be made here yet.",
  twice: "One time per line.",
  turned: "The end is before the start.",
  passed: "That time has passed.",
  far: "That is too far ahead.",
  time: "Add a time, like 14:30.",
  day: "Add a day or a time, like friday 3pm.",
  length: "Add a length, like 10 min.",
  long: "A timer is 24 hours at most.",
  alarm: "Alarms are for the next 24 hours. Pick Reminder.",
  title: "Too long for a title. Pick Note.",
  about: "Add what to be reminded of.",
  words: "Add some words.",
  longText: "Too long: 4,000 letters at most."
}

// ---- the tables ----

var END = "(?=$| |\\u0002|[,;.!?:)](?![\\da-z]))"          // a word ends here
var MON = "(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
var WEEKDAY = "(monday|mon|tuesday|tues|tue|wednesday|wed|thursday|thurs|thur|thu|friday|fri|saturday|sat|sunday|sun)"
// a date may also end at the dash of a range of days ("dec 30-jan 2"), but not in "dec 30-31"
var DATE_END = "(?:" + END + "|(?=[-\u2013\u2014](?!\\d)|[-\u2013\u2014]\\d{1,2}(?:/|(?:st|nd|rd|th)? " + MON + ")))"
var ON = "(?:(?:on|from|by|before) |@ ?)?"          // goes with the date behind it
var ORD = "(?:st|nd|rd|th)"
var YEAR = "(?:,? (20\\d\\d))?"
var DASH = "(?: ?[-\u2013\u2014] ?| (?:to|until|till) )"
// noon | midnight | 9 | 9:30 | 10.30, then am, pm, a.m., p.m.  (five groups)
var CLOCK = "(?:(noon|midnight)|(\\d{1,2})(?:([:.])(\\d\\d))?(?: ?([ap])(?:m|\\.m\\.?))?)"
var UNIT = "(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)"
var CALENDAR = "(?:days?|weeks?|months?|years?)"

function sticky(source) { return new RegExp(source, "y") }
function monthNo(word) { return "janfebmaraprmayjunjulaugsepoctnovdec".indexOf(word.slice(0, 3)) / 3 + 1 }
function monthDay(m, d, y) { return d >= 1 && d <= 31 && m >= 1 && m <= 12 ? { m: m, d: d, y: y ? +y : 0 } : null }
function monthFirst(a, b) { return a > 12 && a <= 31 && b >= 1 && b <= 12 ? { bad: "Month comes first: " + b + "/" + a + "." } : null }
function later(g) { return { plus: g[1] * (g[2] === "week" ? 7 : 1) } }

// Dates: [pattern, what it means]
var DATES = [
  [ON + "(20\\d\\d)-(\\d\\d?)-(\\d\\d?)", function (g) { return monthDay(+g[2], +g[3], g[1]) }],
  [ON + "(\\d{1,2})/(\\d{1,2})(?:/(20\\d\\d|\\d\\d))?", function (g) {            // month first
    return monthFirst(+g[1], +g[2]) || monthDay(+g[1], +g[2], g[3] && (g[3].length === 2 ? "20" + g[3] : g[3])) }],
  [ON + "(\\d{1,2})\\.(\\d{1,2})\\.(20\\d\\d)", function (g) { return monthFirst(+g[1], +g[2]) }],
  [ON + "(?:the )?" + MON + "\\.? (\\d{1,2})" + ORD + "?" + YEAR, function (g) { return monthDay(monthNo(g[1]), +g[2], g[3]) }],
  [ON + "(?:the )?(\\d{1,2}" + ORD + "?|first(?= of )) (?:of )?" + MON + "\\.?" + YEAR,
    function (g) { return monthDay(monthNo(g[2]), g[1] === "first" ? 1 : parseInt(g[1], 10), g[3]) }],
  [ON + "the (?:(\\d{1,2})" + ORD + "|first)", function (g) {                      // "the 2nd floor": see sortOut
    var d = g[1] === undefined ? 1 : +g[1], digits = g[1] !== undefined
    var said = digits ? /^(?:on|by|before|@)/.test(g[0]) : /^on /.test(g[0])
    return d >= 1 && d <= 31 ? { nth: d, digits: digits, said: said } : null }],
  [ON + "(today|tonight|tomorrow|tmrw|tmr|tmw)", function (g) {
    return { plus: /^(?:tom|tm)/.test(g[1]) ? 1 : 0, part: g[1] === "tonight" ? "tonight" : "" } }],
  [ON + "this (morning|afternoon|evening)", function (g) { return { plus: 0, part: g[1] } }],
  [ON + "(?:(on|next|this) )?" + WEEKDAY, function (g) {
    var name = g[2].charAt(0).toUpperCase() + g[2].slice(1, 3)
    // "sat", "sun" and "wed" are words too: a day after "on" or "next", or beside a time
    if ((g[2] === "sat" || g[2] === "sun" || g[2] === "wed") && !g[1] && !/^(?:on|from|by|before|@)/.test(g[0])) {
      var after = g.input.slice(g.index + g[0].length)
      var number = /^ \d{1,2}(?![\d:]| ?[ap]\.?m)/.exec(after)
      if (number) {                                             // "i sat 2 exams": only at the start or end
        if (!/^[ \u0002]*$/.test(g.input.slice(0, g.index)) && /[a-z0-9\u0001]/.test(after.slice(number[0].length))) return null
      } else if (!/^ (?:at |\d|noon|midnight|morning|afternoon|evening|night)/.test(after)
                 && !/(?:\d|[ap]m) $/.test(g.input.slice(Math.max(0, g.index - 3), g.index))) return null
    }
    return { dow: DAYS.indexOf(name), next: g[1] === "next" } }],
  ["in (\\d{1,4}) (day|week)s?", later],
  ["(\\d{1,4}) (day|week)s? from now", later]
].map(function (row) { return [sticky(row[0] + DATE_END), row[1]] })

function clock(g, at) {
  if (g[at]) return { word: g[at], h: g[at] === "noon" ? 12 : 0, m: 0, mer: "" }
  return { word: "", h: +g[at + 1], m: g[at + 3] ? +g[at + 3] : 0, sep: g[at + 2] || "", mer: g[at + 4] || "",
           zero: g[at + 1].length === 2 && g[at + 1].charAt(0) === "0" }
}
// does it show by itself that it is a time?  ("10.30" without am or pm does not)
function marked(c) { return !!(c.word || c.mer || c.sep === ":") }

function length(conn, seconds, unit) { return { type: "length", conn: conn || "", sec: seconds, unit: unit } }

// Everything else: [pattern, what it means]. The order matters.
var OTHER = [
  ["(?:every|daily|weekly|monthly|weekdays|biweekly|yearly|annually|(?:mon|tues|wednes|thurs|fri|satur|sun)days"
    + "|each (?:day|week|month|year|" + WEEKDAY + "))", function () { return { type: "repeat" } }],
  // parts of the day: a phrase counts wherever it stands, a bare word only right after a day
  ["in the (morning|afternoon|evening)", function (g) { return { type: "part", part: g[1], phrase: true } }],
  ["at night", function () { return { type: "part", part: "night", phrase: true } }],
  ["(morning|afternoon|evening|night)", function (g) { return { type: "part", part: g[1] } }],
  // ranges
  ["(?:(from|at|by|before) |(@) ?)?" + CLOCK + DASH + CLOCK + "(?! ?(?:" + UNIT + "|" + CALENDAR + ")" + END + ")",
    function (g) { return { type: "range", conn: g[1] || g[2] || "", from: clock(g, 3), to: clock(g, 8) } }],
  // lengths
  ["(?:(in|for) )?(half an hour|an hour and a half|an hour)", function (g) {
    return length(g[1], g[2] === "an hour" ? 3600 : g[2] === "half an hour" ? 1800 : 5400,
                  g[2] === "an hour" ? 3600 : 1) }],            // minutes may follow "an hour" only
  ["(?:(in|for) )?(\\d{1,3}) (?:and a half|and 1/2|1/2) (hours?|hrs?|h|minutes?|mins?)", function (g) {
    return length(g[1], (+g[2] + 0.5) * (g[3].charAt(0) === "h" ? 3600 : 60), 1) }],
  ["(?:(in|for) )?(\\d{1,3}) ?(?:hours?|hrs?|h) and a half", function (g) { return length(g[1], g[2] * 3600 + 1800, 1) }],
  ["(?:(in|for) )?(\\d{1,3})h ?(\\d{1,2})(?:m|min|mins)?", function (g) { return length(g[1], g[2] * 3600 + g[3] * 60, 60) }],
  ["(?:(in|for|by) )?(\\d{1,6}(?:\\.\\d{1,2})?) ?" + UNIT, function (g) {
    var unit = g[3].charAt(0) === "h" ? 3600 : g[3].charAt(0) === "m" ? 60 : 1
    var item = length(g[1], g[2] * unit, unit)
    item.letter = g[3].length === 1                           // "2 m of cable": see sortOut
    return item }],
  ["from now", function () { return { type: "fromnow" } }],
  ["(for|in) (\\d{1,6})(?! ?(?:[ap]\\.?m|" + CALENDAR + ")\\b)", function (g) {
    var year = g[1] === "in" && g[2].length === 4 && +g[2] >= 1900 && +g[2] <= 2100
    return year ? null : { type: "bare", conn: g[1], n: +g[2] } }],
  // times of day
  ["(?:(at|from|for|by|before) |(@) ?)?" + CLOCK + "(?: o'clock)?(?! " + CALENDAR + END + ")",
    function (g) { return { type: "time", conn: g[1] || g[2] || "", at: clock(g, 3) } }]
].map(function (row) { return [sticky(row[0] + END), row[1]] })

// a range of small numbers on its own is a time when the line names something one goes to
var EVENT_NAMED = /\b(?:meeting|meet|mtg|event|lunch|dinner|breakfast|brunch|drinks|coffee|party|call|class|lesson|shift|gym|standup|appointment|appt|interview|session|workshop|conference|movie|training|practice|rehearsal|concert|wedding|visit|dentist|doctor|sync)\b/

// "timer", "remind me", "wake me up", or "set a timer (for)": group 1 is the noun after a verb, group 2 the word alone.
// "for", "to" and "at" go with the verb's noun unless a time follows, which then takes them itself.
var KIND_WORD = "(?:(?:set|start|add|make|create|new) (?:(?:a|an|my) )?(timer|alarm|reminder|event|meeting|note)"
  + "(?: (?:to|for|at|of|that)(?=$| (?!\\d|noon|midnight)))?"
  + "|(remind me to|remind me|reminder|timer|alarm|event|meeting|note|wake me up|wake me))"
var HEAD = new RegExp("^" + KIND_WORD + "(?=$| |[:,])[:,]?")
var TAIL = new RegExp(" " + KIND_WORD + "[.!]?$")
var QUOTED = /"[^"]*"|\u201c[^\u201c\u201d]*\u201d|\u201e[^\u201e\u201c\u201d]*[\u201c\u201d]|\u00ab[^\u00ab\u00bb]*\u00bb/g
var SEPARATOR = sticky(DASH)

function kindOf(noun) {
  return noun.charAt(0) === "r" ? "reminder" : noun.charAt(0) === "w" ? "alarm" : noun === "meeting" ? "event" : noun
}
function lower(s) { return s.replace(/[A-Z]+/g, function (w) { return w.toLowerCase() }) }

// ---- clean: no controls (a new line stays), no forced writing direction, no half characters, cut ----

function clean(text) {
  if (typeof text !== "string") return ""
  var s = text.slice(0, 9000), out = ""
  for (var i = 0, count = 0; i < s.length && count < 4100; i++, count++) {
    var c = s.charCodeAt(i), d = s.charCodeAt(i + 1)
    if (c >= 0xd800 && c <= 0xdfff) {
      if (c < 0xdc00 && d >= 0xdc00 && d <= 0xdfff) out += s.charAt(i) + s.charAt(++i)
    } else if (c === 10 || c === 0x2028 || c === 0x2029 || (c === 13 && d !== 10)) out += "\n"
    else if (c < 32 || (c >= 127 && c <= 159)) out += c === 13 ? "" : " "
    else if (!(c === 0x200e || c === 0x200f || c === 0x061c || (c >= 0x202a && c <= 0x202e) || (c >= 0x2066 && c <= 0x2069)))
      out += s.charAt(i)
  }
  return out.trim()
}

// The first `max` code points
function cut(s, max) {
  var i = 0
  for (var n = 0; i < s.length && n < max; n++) i += s.codePointAt(i) > 0xffff ? 2 : 1
  return s.slice(0, i)
}

// UTF-8 bytes of a string, as the service and the phone count limits.
function bytes(s) {
  var n = 0
  for (var i = 0; i < s.length; i++) {
    var c = s.codePointAt(i)
    if (c > 0xffff) i++
    n += c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4
  }
  return n
}

// The first bytes at most, never cutting a character in half.
function cutBytes(s, max) {
  var i = 0, n = 0
  while (i < s.length) {
    var c = s.codePointAt(i), w = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4
    if (n + w > max) break
    n += w
    i += c > 0xffff ? 2 : 1
  }
  return s.slice(0, i)
}

// No stray punctuation at either end, a capital first
function title(s) {
  var a = 0, b = s.length
  while (a < b && " ,;:-\u2013\u2014".indexOf(s.charAt(a)) >= 0) a++
  while (b > a && " ,;:-\u2013\u2014".indexOf(s.charAt(b - 1)) >= 0) b--
  if (a === b) return ""
  var first = String.fromCodePoint(s.codePointAt(a))
  return first.toUpperCase() + s.slice(a + first.length, b)
}

// The line as the tables see it: one space between words, ASCII lower case, quoted text hidden.
// Same length as `text`, so a place in one is the same place in the other.
var PRICE = /\bat \d+(?:[.:]\d\d)?(?= ?(?:%|(?:dollars?|bucks|euros?|pounds?|cents?|percent|degrees|mph|km\/?h|miles|each|apiece)\b))/g   // "at 5 dollars each" is no time
function prepare(flat) {
  var text = cut(flat, 600), marks = {}
  var shadow = lower(text).replace(/\u2019/g, "'").replace(QUOTED, function (q, at) {
    marks[at] = marks[at + q.length - 1] = true
    return new Array(q.length + 1).join("\u0001")
  }).replace(PRICE, function (q) { return "at " + new Array(q.length - 2).join("\u0001") })
    .replace(/(^| )\d{1,3} by \d{1,4}(?= |$)/g, function (q) { return q.replace(/[^ ]/g, "\u0001") })                 // "16 by 20" is a size
  return { text: text, shadow: shadow, marks: marks, long: text.length < flat.length }
}

// ---- scan: at each word, the first table row that fits ----

function match(table, shadow, at) {
  for (var i = 0; i < table.length; i++) {
    table[i][0].lastIndex = at
    var g = table[i][0].exec(shadow)
    var item = g && table[i][1](g)
    if (item) return { item: item, end: at + g[0].length }
  }
  return null
}

function dateAt(shadow, at) {
  var m = match(DATES, shadow, at)
  return m && { type: "date", date: m.item, a: at, b: m.end }
}
function otherAt(shadow, at) {
  var m = match(OTHER, shadow, at)
  if (!m) return null
  m.item.a = at
  m.item.b = m.end
  return m.item
}

function scan(shadow) {
  var items = []
  for (var i = 0; i < shadow.length; i++) {
    // every row starts with a letter, a digit or "@", at the start of a word
    if ((i && " (\u0002".indexOf(shadow.charAt(i - 1)) < 0) || !/[a-z0-9@]/.test(shadow.charAt(i))) continue
    if (shadow.substr(i, 7) === "before " && /(?:day|night|evening|morning|week) $/.test(shadow.slice(Math.max(0, i - 9), i))) continue
    var item = dateAt(shadow, i) || otherAt(shadow, i)
    if (!item) continue
    var prev = items[items.length - 1]
    var gap = prev ? shadow.slice(prev.b, item.a) : null
    if (item.type === "date") {                                   // a range of days: date, dash, date
      SEPARATOR.lastIndex = item.b
      var to = SEPARATOR.exec(shadow) && dateAt(shadow, SEPARATOR.lastIndex)
      if (to) { item.to = to.date; item.b = to.b }
    }
    if (item.type === "length" && prev && prev.type === "length" && !item.conn && item.unit < prev.unit
        && (gap === " " || gap === " and " || gap === ", ")) {    // "1 hour 20 minutes"
      prev.sec += item.sec; prev.unit = item.unit; prev.b = item.b; prev.letter = prev.letter && item.letter
    } else if (item.type === "fromnow") {
      if (prev && prev.type === "length" && gap === " ") { prev.conn = "in"; prev.b = item.b }
    } else items.push(item)
    i = item.b - 1
  }
  return items
}

// ---- sort: which of the finds are dates, times and lengths, and which are only words ----

// The end of the last word that no find covers
function lastWord(shadow, items) {
  var covered = []
  items.forEach(function (it) { for (var i = it.a; i < it.b; i++) covered[i] = true })
  var i = shadow.length - 1
  while (i >= 0 && (covered[i] || !/[a-z0-9\u0001]/.test(shadow.charAt(i)))) i--
  return i + 1
}

function sortOut(p, kind, cueWord) {
  var f = { dates: [], clocks: [], ranges: [], froms: [], lengths: [], spans: [], part: "", repeat: false, bad: "" }
  var items = scan(p.shadow), words = lastWord(p.shadow, items)
  var prev = null, fors = [], phrases = [], start = 0
  while (start < p.shadow.length && " \u0002".indexOf(p.shadow.charAt(start)) >= 0) start++

  function use(item) { f.spans.push(item); prev = item }
  function from(item, sec) { f.froms.push(sec); use(item) }
  function atStart(item) { return item.a <= start }
  function atEnd(item) { return words <= item.b }              // only times, dates and marks follow
  function touches(one, two) { return /^[ ,;.]*$/.test(p.shadow.slice(one.b, two.a)) }
  function beside(item, types) { return !!prev && types.indexOf(prev.type) >= 0 && touches(prev, item) }
  function neighbour(item, k, test) {
    return (k > 0 && touches(items[k - 1], item) && test(items[k - 1]))
      || (k + 1 < items.length && touches(item, items[k + 1]) && test(items[k + 1]))
  }
  function isDate(o) { return o.type === "date" }
  function isTime(o) { return o.type === "range" || (o.type === "time" && (marked(o.at) || !!o.conn)) || !!o.phrase }
  function timeGiven() {
    return f.clocks.length + f.ranges.length + f.froms.length > 0 || (!!f.part && f.dates.length > 0)
  }

  items.forEach(function (it, k) {
    if (it.type === "repeat") f.repeat = true
    else if (it.type === "date") {
      // "the 2nd floor", "the first aid kit": "the Nth" alone is a date only where a date would stand
      var d = it.date
      if (d.nth && !it.to && !d.said && !atEnd(it) && !(d.digits && atStart(it)) && !neighbour(it, k, isTime)) return
      f.bad = f.bad || d.bad || (it.to && it.to.bad) || ""
      f.dates.push({ date: d, to: it.to, part: d.part || "" })
      f.part = f.part || d.part || ""
      use(it)
    } else if (it.type === "part") {
      var day = f.dates[f.dates.length - 1]
      if (it.phrase) { f.part = f.part || it.part; phrases.push(it); prev = it }
      else if (beside(it, ["date"]) && !day.part) { day.part = it.part; f.part = f.part || it.part; use(it) }
    } else if (it.type === "range") {
      var shown = marked(it.from) || marked(it.to) || it.conn === "at"
      var hours = [it.from, it.to].every(function (c) { return marked(c) || (c.h >= 1 && c.h <= 23 && c.sep !== ".") })
      // "buy 2-3 lemons": bare numbers need something that says they are a time
      var meant = marked(it.from) || marked(it.to) || !!it.conn || atStart(it) || atEnd(it)
        || neighbour(it, k, isDate) || kind === "event" || EVENT_NAMED.test(p.shadow)
      if ((shown || hours) && meant) { f.ranges.push(it); use(it) }
    } else if (it.type === "length") {
      if (kind === "timer") { f.lengths.push(it.sec); use(it) }
      else if (it.conn === "by" || (it.letter && !it.conn)) return     // "move it by 5 minutes", "2 m of cable"
      else if (it.conn === "in") from(it, it.sec)
      else if (it.conn === "for") fors.push(it)                   // decided when all times are known
      else if (beside(it, ["time", "range"])) fors.push(it)
      else from(it, it.sec)
    } else if (it.type === "bare") {                              // "in 5", "for 30": not "for 4 people"
      if (kind === "timer") { f.lengths.push(it.n * 60); use(it) }
      else if (kind === "alarm" && it.conn === "for") { it.type = "time"; f.clocks.push({ word: "", h: it.n, m: 0, mer: "" }); use(it) }
      // "in 5 call mom" and "remind me in 10 to stretch" too: nothing but the kind stands before it
      else if (it.conn === "in" && (atEnd(it) || atStart(it))) from(it, it.n * 60)
      else if (!atEnd(it)) return
      else if (timeGiven() && it.n >= 10) { it.sec = it.n * 60; fors.push(it) }   // "for 30", after a time; "for 6" is people
    } else {
      var c = it.at, first = it.a === start, next = items[k + 1]
      var cued = kind !== "timer" && c.sep !== "."
        && (beside(it, ["date", "part"]) || (first && cueWord) || (!!next && !!next.phrase && touches(it, next)))
      var by = /^(?:by|before|@)$/.test(it.conn) && c.h <= 23     // "by 5"
      if (marked(c) || it.conn === "at" || by || (cued && (c.h <= 23 || kind === "alarm"))) { f.clocks.push(c); use(it) }
      else if (kind === "timer" && first && !c.sep && !it.conn) { f.lengths.push(c.h * 60); use(it) }
    }
  })

  // "in the morning" with nothing for it to say is words
  if (f.dates.length || f.clocks.length || f.ranges.length) f.spans = f.spans.concat(phrases)
  else f.part = ""

  // "for 30 min", or a length right after a time: the length of an event
  var asLength = kind === null || kind === "event"
  var dated = f.dates.length > 0, timed = timeGiven()
  fors.forEach(function (it) {
    if (timed) { if (asLength) { f.lengths.push(it.sec); f.spans.push(it) } }
    else if (!dated) { f.froms.push(it.sec); f.spans.push(it) }
  })
  return f
}

// ---- the moment: days since 1970, minutes of wall time ----

function dayNo(y, m, d) { return Math.floor(Date.UTC(y, m - 1, d) / 86400000) }
function dateOf(n) {
  var d = new Date(n * 86400000)
  return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, day: d.getUTCDate(), dow: d.getUTCDay() }
}
function stamp(min) {
  var n = Math.floor(min / 1440), d = dateOf(n), t = min - n * 1440
  return { year: d.year, month: d.month, day: d.day, hour: Math.floor(t / 60), minute: t % 60 }
}
function exists(y, m, d) { return dateOf(dayNo(y, m, d)).day === d }

// The day a date stands for, not before `after`: { day } or { bad }
function dayFor(date, now, after) {
  if (date.plus !== undefined) return { day: now.today + date.plus }
  if (date.dow !== undefined) {
    var weekday = dateOf(after).dow
    if (date.next) return { day: after - (weekday + 6) % 7 + 7 + (date.dow + 6) % 7 }
    return { day: after + (date.dow - weekday + 7) % 7 }
  }
  if (date.y) {
    if (exists(date.y, date.m, date.d)) return { day: dayNo(date.y, date.m, date.d) }
    return { bad: "There is no " + MONTHS[date.m - 1] + " " + date.d + " in " + date.y + "." }
  }
  var from = dateOf(after)
  for (var i = 0; i <= 96; i++) {                                 // Feb 29 can be 8 years off
    var y = date.nth ? from.year + Math.floor((from.month - 1 + i) / 12) : from.year + i
    var m = date.nth ? (from.month - 1 + i) % 12 + 1 : date.m
    var d = date.nth || date.d
    if (exists(y, m, d) && dayNo(y, m, d) >= after) return { day: dayNo(y, m, d) }
  }
  return { bad: "There is no " + MONTHS[date.m - 1] + " " + date.d + "." }
}

// Minutes after midnight, or -1 for no such time. `half` says how to read an hour without am or pm.
function minuteOf(c, half, mer) {
  var h = c.h
  mer = c.mer || mer
  if (c.m > 59 || h > 23) return -1
  if (mer) {
    if (h < 1 || h > 12) return -1
    h = h % 12 + (mer === "p" ? 12 : 0)
  } else if (!c.word && !c.zero && h >= 1 && h <= 12) {
    if (c.meal && (!half || half === "alarm")) h += 12
    else if (half === "morning") h = h % 12
    else if (half === "afternoon") h = h % 12 + 12
    else if (half === "evening") h = h === 12 ? 0 : h + 12
    else if (half === "night" || half === "tonight") h = h === 12 ? 0 : h >= 5 ? h + 12 : h    // 1 to 4: after midnight
    else if (half === "" && h <= 6) h += 12                       // 1 to 6 is afternoon, 7 to 12 as said
  }
  return h * 60 + c.m
}

// Start and end of a range: one am or pm counts for both unless that turns them round
function rangeOf(r, half) {
  var a = minuteOf(r.from, half), b = minuteOf(r.to, half)
  function open(c) { return !c.mer && !c.word && !c.zero && c.h >= 1 && c.h <= 12 }
  function other(mer) { return mer === "a" ? "p" : "a" }
  if (r.from.mer && open(r.to)) {
    b = minuteOf(r.to, half, r.from.mer)
    if (b <= a) b = minuteOf(r.to, half, other(r.from.mer))
  } else if (r.to.mer && open(r.from)) {
    a = minuteOf(r.from, half, r.to.mer)
    if (a >= b) a = minuteOf(r.from, half, other(r.to.mer))
  }
  if (a < 0 || b < 0) return { bad: SAY.time }
  if (b <= a && a >= 720 && b < 720 && b + 720 > a && open(r.from) && open(r.to)) b += 720     // "6-7" is 6 PM to 7 PM
  var late = half === "night" || half === "tonight" || half === "evening"
  if (b <= a && late && b < 300 && open(r.from) && open(r.to)) b += 1440                  // "11-1 tonight"
  if (b > a) return { a: a, b: b }
  return r.from.mer || r.to.mer || r.from.word || r.to.word ? { a: a, b: b + 1440 } : { bad: SAY.turned }
}

// less than 10 s ahead is past: it would be gone before the phone has it
function past(min, now) { return min * 60 < now.sec + 10 }

// When it is: { start, end } in minutes, allDay; start null for no time at all. Or { bad }.
function moment(f, kind, now) {
  var dated = f.dates[0], range = f.ranges[0]
  var half = f.part || (kind === "alarm" ? "alarm" : "")
  if (f.froms.length) {
    var min = Math.round((now.sec + Math.min(f.froms[0], 4e8)) / 60)
    return { start: past(min, now) ? min + 1 : min }
  }
  var at = null, end = null
  if (range) {
    var r = rangeOf(range, half)
    if (r.bad) return r
    at = r.a
    end = r.b
  } else if (f.clocks.length) {
    at = minuteOf(f.clocks[0], half)
    if (at < 0) return { bad: SAY.time }
  } else if (f.part && dated && !dated.to) at = PART_HOUR[f.part] * 60
  if (at === null && !dated) return { start: null }

  var day = now.today
  if (dated) {
    var found = dayFor(dated.date, now, now.today)
    if (found.bad) return found
    day = found.day
  }
  if (dated && dated.to) {                                        // whole days, first to last
    if (at !== null) return { bad: SAY.twice }
    var last = dayFor(dated.to, now, day)
    if (last.bad) return last
    if (last.day < day || (!dated.to.y && last.day - day > 183)) return { bad: SAY.turned }
    if (day < now.today) return { bad: SAY.passed }
    return { start: day * 1440, end: last.day * 1440, allDay: true }
  }
  if (at === null) {
    if (dated.date.dow !== undefined && !dated.date.next && day === now.today && now.min - now.today * 1440 >= 720) day += 7      // "monday" said on a Monday afternoon, without a time: the next one
    if (day < now.today) return { bad: SAY.passed }
    return { start: day * 1440, end: day * 1440, allDay: true }
  }
  // the early hours "tonight" or "friday night" mean the ones after it; up after midnight, the coming ones
  if (dated && at < 360 && (half === "night" || half === "tonight" || half === "evening")
      && !(day === now.today && now.min - day * 1440 < 300 && !past(day * 1440 + at, now))) day++
  if (past(day * 1440 + at, now)) {
    if (!dated || dated.date.part === "tonight") day++            // tomorrow, or tomorrow evening
    else if (dated.date.dow !== undefined && !dated.date.next && day === now.today) day += 7
  }
  if (past(day * 1440 + at, now)) return { bad: SAY.passed }
  return { start: day * 1440 + at, end: end === null ? null : day * 1440 + end }
}

// ---- the line ----

function dayText(min, now) {
  var n = Math.floor(min / 1440), d = dateOf(n)
  var near = n === now.today ? "Today, " : n === now.today + 1 ? "Tomorrow, " : ""
  return near + DAYS[d.dow] + " " + MONTHS[d.month - 1] + " " + d.day + (!near && d.year !== now.year ? ", " + d.year : "")
}
function clockText(min) {
  var t = stamp(min)
  return (t.hour % 12 || 12) + ":" + (t.minute < 10 ? "0" : "") + t.minute + (t.hour < 12 ? " AM" : " PM")
}
function whenText(w, now) {
  if (w.start === null) return "no time"
  var first = dayText(w.start, now)
  var oneDay = w.end === undefined || w.end === null || Math.floor(w.start / 1440) === Math.floor(w.end / 1440)
  if (w.allDay) return first + (oneDay ? "" : " \u2013 " + dayText(w.end, now)) + ", all day"
  var from = clockText(w.start)
  if (w.end === undefined || w.end === null) return first + ", " + from
  var to = clockText(w.end)
  if (!oneDay) return first + ", " + from + " \u2013 " + dayText(w.end, now) + ", " + to
  return first + ", " + (from.slice(-2) === to.slice(-2) ? from.slice(0, -3) : from) + " \u2013 " + to
}
function lengthText(sec) {
  var h = Math.floor(sec / 3600), m = Math.floor(sec / 60) % 60, s = sec % 60
  return [h ? h + " h" : "", m ? m + " min" : "", s ? s + " s" : ""].filter(String).join(" ")
}

function refuse(kind, sentence) { return { kind: kind, ready: false, line: sentence, until: null, order: null } }

function made(kind, when, words, until, order) {
  var line = [KINDS[kind], when, words].filter(String).join(" \u00b7 ")
  return { kind: kind, ready: true, line: line, until: until === null ? null : stamp(until), order: order }
}

// The line can stop being true: its time passes, or "Today" and "Tomorrow" move on at midnight
function goodUntil(w, now) {
  if (w.start === null) return null
  var day = Math.floor(w.start / 1440)
  var until = w.allDay ? (day + 1) * 1440 : w.start
  return day <= now.today + 1 ? Math.min(until, (now.today + 1) * 1440) : until
}

// ---- decide ----

// A note is taken as typed: only the words that named the kind go
function note(full, word) {
  var body = full
  if (word) {
    var meeting = word.noun === "meeting"                        // stays: only "set a" before it goes
    var named = meeting ? word.said.slice(0, word.said.indexOf("meeting")) : word.said
    if (named) {
      var source = named.trim().replace(/ /g, "\\s+")
      body = full.replace(new RegExp(word.atEnd && !meeting ? source + "[.!]?$" : "^" + source + "[:,]?", "i"), "").trim()
      if (/^(?:r|w)/.test(word.noun)) body = body.replace(/^to(?:\s+|$)/i, "")
    }
  }
  body = cut(body, 4000).trim()
  if (bytes(body) > 4000) return refuse("note", SAY.longText)
  var head = cutBytes(cut(title(body.split("\n")[0].replace(/\s+/g, " ")), 60).trim(), 200).trim()
  if (!head) return refuse("note", SAY.words)
  return made("note", "", head, null, { kind: "note", title: head, text: body })
}

// The kind word at the start, or at the end when all before it is a time or a length
function kindWord(p, hand) {
  var found = HEAD.exec(p.shadow), atEnd = !found
  if (atEnd) found = TAIL.exec(p.shadow)
  if (!found) return null
  var a = atEnd ? found.index + 1 : 0
  var word = { noun: found[1] || found[2], a: a, b: atEnd ? p.shadow.length : found[0].length, atEnd: atEnd }
  word.said = p.shadow.slice(word.a, word.b).replace(/[:,.!]+$/, "")
  if (!atEnd) return word
  var before = { shadow: p.shadow.slice(0, found.index) }
  var kind = hand || kindOf(word.noun)
  var spans = sortOut(before, kind === "note" ? null : kind, kind === "alarm").spans
  var rest = before.shadow.split("")
  spans.forEach(function (s) { for (var i = s.a; i < s.b; i++) rest[i] = " " })
  if (!spans.length || /[^ ,;.:]/.test(rest.join(""))) return null
  return word
}

// The parts of the line that the kind word takes out of the title: all of it, but "meeting" stays
function kindSpans(word) {
  if (!word) return []
  if (word.noun !== "meeting") return [word]
  var at = word.a + word.said.indexOf("meeting")
  return [{ a: word.a, b: at }, { a: at + 7, b: word.b }]
}

// A weekday that is part of a name stays in the title, beside its day: "Sunday Market at 10", "the Friday meeting at 3",
// "sunday roast at 1". Either way it was meant, nothing said is lost.
var NAMED_DAY = /^(?:mon|tues|wednes|thurs|fri|satur|sun)day$/
function inName(p, s) {
  var said = p.shadow.slice(s.a, s.b), day = /(?:mon|tues|wednes|thurs|fri|satur|sun)day $/.exec(p.shadow.slice(0, s.a))
  if (/^(?:morning|evening|night)$/.test(said)) return !!day && inName(p, { a: day.index, b: s.a - 1 })      // "Friday Night Lights"
  if (!NAMED_DAY.test(said)) return false
  var before = p.shadow.slice(0, s.a), after = p.text.slice(s.b)
  if (/^ (?:roast|market|school|brunch|funday|bingo|club|league|night football|fish fry)(?![\w'])/i.test(after)) return true
  if (/(?:^| )(?:the|our|my) $/.test(before) && /^ [A-Za-z]/.test(after) && !/^ (?:at|from|by|before|after|morning|afternoon|evening|night|in|on|to|for|and|or|of|is)(?![\w'])/.test(after)) return true
  // capitals through and through: a name, and not a sentence that begins with a day
  return /^[ \u0002]*$/.test(before) && /^[A-Z]/.test(p.text.charAt(s.a)) && /^(?: (?:Night|Morning|Evening))? (?!(?:Night|Morning|Afternoon|Evening) )[A-Z][a-z]+ (?:[A-Z][a-z]|(?:at|on|from) \d|\d|$)/.test(after + " ")
}

// What is left of the line when the times and the kind word are gone
function wordsLeft(p, spans, word) {
  var gone = {}
  spans.forEach(function (s) {
    if (inName(p, s)) return
    var b = s.b
    if (/^[,;.:](?: |$)/.test(p.text.substr(b, 2))) b++
    for (var i = s.a; i < b; i++) gone[i] = true
  })
  var out = ""
  for (var i = 0; i < p.text.length; i++) if (!gone[i] && !p.marks[i]) out += p.text.charAt(i)
  out = out.replace(/\( ?\)/g, "").replace(/\s+/g, " ")                        // "()" held only a time
  out = out.replace(/ (?=[,;.!?](?: |$))/g, "").trim()                          // "mom !" closes up
  if (word && /^(?:r|w)/.test(word.noun)) out = out.replace(/^to(?: |$)/i, "")   // "wake me to run"
  return title(out)
}

function read(text, now, hand) {
  var full = clean(text)
  if (!full) return refuse(hand || "note", "")
  var p = prepare(full.replace(/\s+/g, " "))
  var word = kindWord(p, hand)
  var said = hand || (word ? kindOf(word.noun) : null)
  // picked by hand it keeps the whole line, or there would be no way to "make my alarm quieter"
  if (said === "note") return note(full, word && word.noun === "note" ? word : null)
  if (word) p.shadow = p.shadow.slice(0, word.a) + new Array(word.b - word.a + 1).join("\u0002") + p.shadow.slice(word.b)

  // a bare number at the start of the words is a time after "remind me", "reminder" and "alarm"
  var cueWord = said === "alarm" || (!!word && !word.atEnd && word.noun.charAt(0) === "r" && said === "reminder")
  var f = sortOut(p, said, cueWord)
  var late = /\b(?:dinner|supper|drinks|bedtime|to bed|table for|closes|closing)\b/.test(p.shadow) ? 11 : /\b(?:(?:game|trivia|poker|date|movie) night|party|movies?|film|reservations?|cinema|concert|theat(?:er|re))\b/.test(p.shadow) ? 9 : 0
  if (late) {                                                      // "dinner at 7", "concert at 7:30" are in the evening
    var meal = function (c) { if (c && !c.word && !c.mer && !c.zero && c.h >= 5 && c.h <= late) c.meal = true }
    f.clocks.forEach(meal)
    f.ranges.forEach(function (r) { meal(r.from); meal(r.to) })
  }
  var times = f.clocks.length + f.ranges.length + f.froms.length
  var kind = said || (f.ranges.length || (f.dates[0] && f.dates[0].to) || (times && f.lengths.length) ? "event"
                      : times || f.dates.length || f.bad ? "reminder" : "note")
  if (kind === "note") return note(full, null)
  if (f.repeat) return refuse(kind, SAY.repeat)
  if (f.bad) return refuse(kind, f.bad)

  var words = wordsLeft(p, f.spans.concat(kindSpans(word)), word)
  if (p.long || cut(words, 200) !== words || bytes(words) > 200) return refuse(kind, SAY.title)

  if (kind === "timer") {
    var others = f.clocks.length + f.ranges.length + f.froms.length + f.dates.length
    if (f.lengths.length > 1 || (f.lengths.length && others)) return refuse(kind, SAY.twice)
    var sec = Math.round(f.lengths[0] || 0)
    if (sec < 1) return refuse(kind, SAY.length)
    if (sec > 86400) return refuse(kind, SAY.long)
    return made(kind, lengthText(sec), words, null, { kind: kind, title: words, seconds: sec })
  }

  if (times > 1 || f.dates.length > 1 || (f.froms.length && f.dates.length) || f.lengths.length > 1
      || (f.ranges.length && (f.lengths.length || kind === "alarm"))) return refuse(kind, SAY.twice)
  var w = moment(f, kind, now)
  // "room 4-12": two bare numbers that make no time are none
  if (w.bad === SAY.turned && !said && !f.dates.length && !marked(f.ranges[0].from) && !marked(f.ranges[0].to)) return note(full, null)
  if (w.bad) return refuse(kind, w.bad)
  if (w.start !== null && (w.start >= now.farthest || w.end >= now.farthest)) return refuse(kind, SAY.far)

  if (kind === "alarm") {
    if (w.start === null || w.allDay) return refuse(kind, SAY.time)
    // the phone's clock gets hour and minute only: in the last 10 s before it, "2pm" would ring at once, not tomorrow
    var wait = w.start * 60 - now.sec
    if (wait > 86400) return refuse(kind, wait > 86410 ? SAY.alarm : SAY.passed)
    var alarm = { start: w.start }
    return made(kind, whenText(alarm, now), words, goodUntil(alarm, now), { kind: kind, title: words, start: stamp(w.start) })
  }
  if (kind === "reminder") {
    if (!words) return refuse(kind, SAY.about)
    var due = { start: w.start, allDay: !!w.allDay }
    return made(kind, whenText(due, now), words, goodUntil(due, now),
                { kind: kind, title: words, start: w.start === null ? null : stamp(w.start), allDay: due.allDay })
  }
  if (w.start === null) return refuse(kind, SAY.day)
  if (!w.allDay) {
    if (f.lengths.length) w.end = w.start + Math.round(Math.min(f.lengths[0], 4e8) / 60)
    else if (w.end === undefined || w.end === null) w.end = w.start + 60
    if (w.end <= w.start) return refuse(kind, SAY.turned)
    if (w.end >= now.farthest) return refuse(kind, SAY.far)
  }
  if (w.end - w.start > 366 * 1440) return refuse(kind, SAY.far)                  // the service's limit
  words = words || "Event"
  return made(kind, whenText(w, now), words, goodUntil(w, now),
              { kind: kind, title: words, start: stamp(w.start), end: stamp(w.end), allDay: !!w.allDay })
}

// The kind that the line itself names ("timer", "set an alarm for", "7am alarm"), or "". A single word that is
// still being typed names nothing yet: "note" may become "notebook".
function names(text) {
  try {
    var full = clean(text)
    if (!full || !/\s/.test(String(text).replace(/^\s+/, ""))) return ""
    var word = kindWord(prepare(full.replace(/\s+/g, " ")), null)
    return word ? kindOf(word.noun) : ""
  } catch (e) { return "" }
}

function understand(text, now, hand) {
  var picked = typeof hand === "string" && KINDS.hasOwnProperty(hand) ? hand : null
  try {
    var today = dayNo(now.year, now.month, now.day)
    var min = today * 1440 + now.hour * 60 + now.minute
    return read(text, { year: now.year, today: today, min: min, sec: min * 60 + (now.second || 0),
                        farthest: dayNo(now.year + 10, now.month, now.day) * 1440 }, picked)
  } catch (e) {                                                   // never throws, whatever came in
    return refuse(picked || "note", "")
  }
}
