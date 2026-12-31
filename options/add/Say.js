.pragma library
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

// Say.plain(text) -> {text, stop}: a spoken line written as typed, for Add.understand. Rules replace
// or drop words and touch nothing else; a line none of them change comes back as it was. Plain code: Qt's V4 has no
// look-behind, named groups, \p{...} or Intl. Each rule looks a few words ahead, so it is linear.

var STOP_ONE = "Say it with one time."
var STOP_ODD = "Not sure about \u201c%1\u201d. In quotes it is part of the title."
var STOP_WHEN = "Add a day or a time, like friday 3pm."             // Add.js's own sentence
var NUM = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 }
var UNIT = { sec: 1, secs: 1, second: 1, seconds: 1, min: 60, mins: 60, minute: 60, minutes: 60, hour: 3600, hours: 3600, hr: 3600, hrs: 3600 }
var WEEK = " monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thur thurs fri sat sun "
var NEXT_TIME = " that today tonight tomorrow tmr to for on till until with about sharp please pls "
var DAYS = " today tonight tomorrow tmr" + WEEK
var MONTH = " january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec "
var ORDINAL = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10, eleventh: 11, twelfth: 12, thirteenth: 13, fourteenth: 14, fifteenth: 15, sixteenth: 16, seventeenth: 17, eighteenth: 18, nineteenth: 19, twentieth: 20, thirtieth: 30 }
var CONN = " at by till until from before "
var TAIL = " timer alarm to for about with today tonight tomorrow please pls thanks thank ok okay um uh er hey so well just quickly "
var MARKERS = ["no sorry", "sorry no", "sorry i mean", "oh wait", "no wait", "wait no", "sorry", "i meant", "or no", "no", "wait", "actually", "make it", "make that", "or rather", "i mean", "scratch that", "just kidding"]
var STARTS = [["ping me", "remind me"], ["tell me at", "remind me at"], ["tell me in", "remind me in"], ["tell me to", "remind me to"], ["nudge me", "remind me"], ["let me know", "remind me"], ["don't let me forget", "remind me"], ["do a timer", "timer"], ["put a timer on", "timer"], ["start the timer", "timer"], ["set the timer", "timer"], ["new event", "event"], ["gimme a timer", "timer"], ["gimme an alarm", "alarm"], ["gimme a reminder", "reminder"]]
var FILLERS = ["ugh", "oh", "eh", "hmm", "oops", "heads up", "listen", "can u", "could u", "would u", "like", "yeah", "yep", "yes", "actually", "sorry", "thanks", "alright", "all right", "hi", "hello", "um", "uh", "er", "ok", "okay", "hey", "so", "well", "please", "pls", "just", "quickly", "can you", "could you", "would you", "will you", "i want to", "i'd like to", "i need you to"]
var END_FILLERS = ["yeah", "instead", "please", "pls", "thanks", "thank you", "thank you so much", "thanks so much", "thanks a lot", "thank you very much", "okay bye", "ok bye", "okay", "that's it", "that's all", "if you can", "if you could", "right", "ok", "um", "uh"]
var PHRASES = [["half an hour", "30 min", 3], ["a half an hour", "30 min", 4], ["three quarters of an hour", "45 min", 5], ["quarter of an hour", "15 min", 4], ["quarter hour", "15 min", 2], ["a quarter of an hour", "15 min", 5], ["an hour and a half", "1 hour and a half", 5], ["a minute and a half", "1.5 minutes", 5], ["a half hour", "30 min", 3], ["half hour", "30 min", 2]]

function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k) }; function tok(t, p) { return { t: t, p: p || "", k: t.toLowerCase(), q: false } }
function copy(x, p) { return { t: x.t, p: p, k: x.k, q: x.q } }; function join(a) { return a.map(function (x) { return x.t + x.p }).join(" ") }

// Words, their ending punctuation apart. k: the word in lower case (a.m. is am). q: quoted, never rewritten.
function words(text) {
  var out = [], quoted = false
  text.split(" ").forEach(function (raw) {
    var m = /^(.*?)([,.;!?]*)$/.exec(raw), was = quoted
    for (var c = 0; c < raw.length; c++)
      quoted = raw.charAt(c) === '"' ? !quoted : "“„«".indexOf(raw.charAt(c)) >= 0 ? true : "”»".indexOf(raw.charAt(c)) >= 0 ? false : quoted
    if (!m[1]) { if (out.length) out[out.length - 1].p += m[2]; return }
    out.push({ t: m[1], p: m[2], k: m[1].toLowerCase().replace(/\u2019/g, "'").replace(/^([ap])\.m$/, "$1m"),
               q: was || quoted || /["“„«”»]/.test(raw) })
  })
  return out
}
function made(text, p) { var out = words(text); out[out.length - 1].p = p; return out }
function at(a, i, phrase) {
  var w = phrase.split(" ")
  for (var x = 0; x < w.length; x++) if (!a[i + x] || a[i + x].q || a[i + x].k !== w[x]) return false
  return true
}

// A number word from one to fifty-nine at i: {n, j}, j the index after it
function num(a, i) {
  var t = a[i], m, x
  if (!t || t.q) return null
  if ((m = /^(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-([a-z]+)$/.exec(t.k)) && has(NUM, m[2]) && NUM[m[2]] < 10) return { n: NUM[m[1]] + NUM[m[2]], j: i + 1 }
  if (at(a, i, "a couple of")) return { n: 2, j: i + 3 }
  if (!has(NUM, t.k)) return null
  x = a[i + 1]
  if (NUM[t.k] >= 20 && NUM[t.k] % 10 === 0 && x && !x.q && has(NUM, x.k) && NUM[x.k] < 10) return { n: NUM[t.k] + NUM[x.k], j: i + 2 }
  return { n: NUM[t.k], j: i + 1 }
}

// A length in words at i, as digits: {text, j}, or null. Whether it may be digits is for digits() to say.
function lengthAt(a, i) {
  var k = a[i].k, n, j
  for (j = 0; j < PHRASES.length; j++) if (at(a, i, PHRASES[j][0])) return { text: PHRASES[j][1], j: i + PHRASES[j][2] }
  if ((k === "a" || k === "an") && a[i + 1] && /^(hour|minute)$/.test(a[i + 1].k)) return more("1 " + a[i + 1].t, i + 1)
  n = num(a, i) || (/^\d{1,2}$/.test(k) && !a[i].q && (at(a, i + 1, "and a half") || at(a, i + 2, "and a half")) ? { n: +k, j: i + 1 } : null)
  if (n && at(a, n.j, "and a half") && a[n.j + 3] && /^(hour|minute)s?$/.test(a[n.j + 3].k)) return { text: n.n + ".5 " + a[n.j + 3].t, j: n.j + 4 }   // "two and a half hours"
  if (!n || !a[n.j] || a[n.j].q || !has(UNIT, a[n.j].k)) return null
  if (at(a, n.j + 1, "and a half") && /^(hour|minute)s?$/.test(a[n.j].k) && !(a[n.j + 4] && has(UNIT, a[n.j + 4].k))) return { text: n.n + ".5 " + a[n.j].t, j: n.j + 4 }
  return more(n.n + " " + a[n.j].t, n.j)
  // what follows the unit at u: "one hour and twenty minutes", "an hour fifteen"
  function more(text, u) {
    var s = at(a, u + 1, "and") ? u + 2 : u + 1, y = !a[u].p && (num(a, s) || (a[s] && !a[s].q && /^\d{1,2}$/.test(a[s].k) ? { n: +a[s].k, j: s + 1 } : null))
    if (y && a[y.j] && !a[y.j].q && has(UNIT, a[y.j].k) && UNIT[a[y.j].k] < UNIT[a[u].k]) return { text: text + " and " + y.n + " " + a[y.j].t, j: y.j + 1 }
    if (y && y.n % 5 === 0 && y.n < 60 && UNIT[a[u].k] === 3600 && (!a[y.j] || a[y.j].k === "timer" || (s === u + 1 && endsTime(a, y.j)))) return { text: text + " and " + y.n + " min", j: y.j }
    if (y && y.n % 5 === 0 && y.n < 60 && UNIT[a[u].k] === 60 && s === u + 1 && a[0].k === "timer" && (!a[y.j] || a[y.j].k === "for")) return { text: text + " and " + y.n + " sec", j: y.j }      // "timer a minute thirty"
    return { text: text, j: u + 1 }
  }
}

// A time in words at i, as digits: {text, j}, or null. Only where 2.2 lets a number word be a time.
function timeAt(a, i, forced) {
  if (!a[i]) return null
  var k = a[i].k, nx = a[i + 1] ? a[i + 1].k : "", x, n, m
  var cx = a[i].q === false && (CONN.indexOf(" " + (a[i - 1] ? a[i - 1].k : "") + " ") >= 0 || (a[i - 1] || {}).k === "alarm"
    || ((a[i - 1] || {}).k === "me" && (a[i - 2] || {}).k === "wake") || ((a[i - 1] || {}).k === "up" && (a[i - 2] || {}).k === "me" && (a[i - 3] || {}).k === "wake"))
  if (!cx && !a[i].q && i && DAYS.indexOf(" " + a[i - 1].k + " ") >= 0 && (n = hourWord(a, i)) && a[n.j]
    && /^(to|till|until)$/.test(a[n.j].k) && a[n.j + 1]) cx = /^(noon|midnight)$/.test(a[n.j + 1].k) || !!timeAt(a, n.j + 1, true)   // "tuesday ten till noon"
  if (!cx && !a[i].q && i && DAYS.indexOf(" " + a[i - 1].k + " ") >= 0)           // "wednesday twenty past ten", "tomorrow half nine"
    cx = /^(half|quarter)$/.test(k) || ((n = num(a, i)) && (at(a, n.j, "past") || (n.n > 12 && at(a, n.j, "to"))))
  var before = a[i - 1] ? a[i - 1].k : "", range = before === "from" || before === "between" || DAYS.indexOf(" " + before + " ") >= 0
  if (!cx && i > 1 && /^(it|that|no|wait|actually|mean|rather)$/.test(a[i - 1].k) && (/^(half|quarter)$/.test(k) || ((n = num(a, i)) && at(a, n.j, "past")))
    && (at(a, i + 1, "past") || at(a, i + 1, "to") || at(a, n ? n.j : i + 1, "past"))) cx = true                                      // "at seven, no make that quarter to seven"
  if (!cx && i && !a[i].q && !/^(am|pm)$/.test(k) && (n = num(a, i)) && n.n <= 12 && (m = minuteAt(a, n.j)) && m.n >= 10 && m.n < 60 && a[m.j] && !a[m.j].q && DAYS.indexOf(" " + a[m.j].k + " ") >= 0) return { text: "at " + n.n + ":" + m.n, j: m.j }      // "be at the airport five thirty tomorrow"
  if (before === "at" && i === 3 && /^remind$/.test(a[0].k) && a[1].k === "me" && (n = num(a, i)) && n.n <= 12 && a[n.j] && !has(UNIT, a[n.j].k) && !minuteAt(a, n.j) && !/^(o'clock|am|pm|or|to|past|hundred|different|of)$/.test(a[n.j].k)) return { text: String(n.n), j: n.j }      // "remind me at four that the cookies are done"
  if (i && !a[i].q && (DAYS.indexOf(" " + a[i - 1].k + " ") >= 0 || /^\d{1,2}(st|nd|rd|th)$/.test(a[i - 1].k) || (i > 1 && /^\d{1,2}$/.test(a[i - 1].k) && MONTH.indexOf(" " + a[i - 2].k + " ") >= 0) || (a[i - 1].k === "at" && i > 1 && DAYS.indexOf(" " + a[i - 2].k + " ") >= 0))
    && (n = num(a, i)) && n.n <= 12 && !(a[n.j] && has(UNIT, a[n.j].k))) {
    if ((m = minuteAt(a, n.j)) && m.n < 60 && !(a[m.j] && has(UNIT, a[m.j].k))) return { text: n.n + ":" + (m.n < 10 ? "0" : "") + m.n, j: m.j }                                       // "saturday seven thirty"
    if (a[i - 1].k === "at" && a[n.j] && !/^(of|or|and|to|till|until|different|places?|hundred|other|percent|dollars|people)$/.test(a[n.j].k) && !a[n.j].q && !/s$/.test(a[n.j].k)) return { text: String(n.n), j: n.j }   // "on tuesday at one lunch with Example"
  }
  if (forced) cx = true
  if (!cx && k === "half" && /^\d{1,2}$/.test(nx) && a[i + 2] && WEEK.indexOf(" " + a[i + 2].k + " ") >= 0) cx = true          // "half 4 Friday"
  if (!cx && i > 1 && k === "a" && nx === "quarter" && /^(it|that|no|wait|actually|mean|rather)$/.test(a[i - 1].k)) cx = true
  if (cx && k === "a" && nx === "quarter" && a[i + 2] && /^(past|to|of)$/.test(a[i + 2].k) && (n = timeAt(a, i + 1, true))) return n    // "at a quarter past six"
  if (cx && a[0].k === "alarm" && (n = num(a, i)) && /^(5|10|20)$/.test(String(n.n)) && at(a, n.j, "of") && (x = num(a, n.j + 1)) && x.n <= 12) return { text: (x.n === 1 ? 12 : x.n - 1) + ":" + (60 - n.n), j: x.j }     // "five of seven"
  function named(j) { return num(a, j) || (a[j] && !a[j].q && /^\d{1,2}$/.test(a[j].k) ? { n: +a[j].k, j: j + 1 } : null) }   // "quarter to 3"
  function hour(y) { return y && y.n >= 1 && y.n <= 12 ? y : null }
  function clock(h, mins, j) { return { text: h + ":" + (mins < 10 ? "0" : "") + mins, j: j } }
  if (a[i].q || (before === "by" && i > 1 && (/^\d{1,3}$/.test(a[i - 2].k) || has(NUM, a[i - 2].k)))) return null
  if (cx) {                                                           // "half past four", "ten to nine"
    if (k === "half" && nx === "past" && (x = hour(named(i + 2)))) return clock(x.n, 30, x.j)
    if (k === "half" && (x = hour(num(a, i + 1)) || (before !== "for" && a[i + 2 ] === undefined || (a[i + 2] && endsTime(a, i + 2)) ? hour(named(i + 1)) : null))) return clock(x.n, 30, x.j)
    if (k === "quarter" && nx === "of" && /^(at|by|till|until|around)$/.test(before) && (x = hour(named(i + 2)))) return clock(x.n === 1 ? 12 : x.n - 1, 45, x.j)
    if (k === "quarter" && (nx === "past" || nx === "to") && (x = hour(named(i + 2))))
      return nx === "past" ? clock(x.n, 15, x.j) : clock(x.n === 1 ? 12 : x.n - 1, 45, x.j)
    n = num(a, i) || (/^(5|10|20|25)$/.test(k) && (nx === "past" || (+k > 12 && nx === "to")) ? { n: +k, j: i + 1 } : null)   // "10 to 11" is a range
    if (n && [5, 10, 20, 25].indexOf(n.n) >= 0 && (at(a, n.j, "past") || (!range && at(a, n.j, "to"))) && (x = hour(named(n.j + 1))))
      return a[n.j].k === "past" ? clock(x.n, n.n, x.j) : clock(x.n === 1 ? 12 : x.n - 1, 60 - n.n, x.j)
  }
  if (cx && (m = /^([a-z]+)-([a-z]+(?:-[a-z]+)?)$/.exec(k)) && has(NUM, m[1]) && NUM[m[1]] <= 12) {       // "five-thirty"
    n = m[2].split("-")
    x = has(NUM, n[0]) ? NUM[n[0]] + (n[1] && has(NUM, n[1]) ? NUM[n[1]] : 0) : 0
    if (x >= 10 && x < 60) return clock(NUM[m[1]], x, i + 1)
  }
  if ((forced || before === "at" || (k.charAt(0) === "0" && /^(by|until|till|before|from)$/.test(before)) || a[0].k === "alarm") && /^(0\d|1\d|2[0-3])[0-5]\d$/.test(k) && (k.charAt(0) === "0" || kindNamed(a)) && endsTime(a, i + 1))
    return { text: k.slice(0, 2).replace(/^0(\d)/, "$1") + ":" + k.slice(2), j: i + 1 }                       // "at 0900"
  n = num(a, i)
  if (!n || n.n > 23) return null
  if (cx && at(a, n.j, "hundred") && before !== "for" && (!a[n.j + 1] || a[n.j + 1].k === "hours" || endsTime(a, n.j + 1))) return clock(n.n, 0, a[n.j + 1] && a[n.j + 1].k === "hours" ? n.j + 2 : n.j + 1)   // "eighteen hundred"
  if ((m = minuteAt(a, n.j)) && a[m.j] && /^(am|pm|a\.m\.?|p\.m\.?)$/.test(a[m.j].k) && n.n <= 12) return clock(n.n, m.n, m.j)   // "eight thirty am standup"
  if (/^(am|pm|o'clock)$/.test(nx)) return n.n > 12 ? null : { text: String(n.n), j: n.j }
  if (!cx) return null
  if ((m = minuteAt(a, n.j))) return clock(n.n, m.n, m.j)
  if (forced === "from" && !(a[n.j] && (has(UNIT, a[n.j].k) || /^(of|people|guests|kids|percent|dollars|miles|pages|years|days|weeks|months|times)$/.test(a[n.j].k)))) return { text: String(n.n), j: n.j }
  return endsTime(a, n.j) ? { text: String(n.n), j: n.j } : null
}

// The hour in words at i, "five" or "five thirty" or "five-thirty": {j}, or null
function hourWord(a, i) {
  var n = num(a, i), m
  if (/^[a-z]+-(fifteen|thirty|forty-five)$/.test(a[i].k)) return { j: i + 1 }
  if (!n || n.n < 1 || n.n > 12) return null
  m = minuteAt(a, n.j)
  return { j: m ? m.j : n.j }
}

// "thirty", "oh five": the minutes after an hour, in words
function minuteAt(a, j) {
  var x = at(a, j, "oh") && num(a, j + 1)
  if (x && x.n < 10) return { n: x.n, j: x.j }
  return (x = num(a, j)) && x.n >= 10 ? { n: x.n, j: x.j } : null
}

// What may follow a bare hour: the end, a comma or full stop, or a word that goes with a time
function endsTime(a, j) {
  var x = a[j]
  if (!x) return true
  return !x.q && (/[,.;!?]/.test(a[j - 1].p) || NEXT_TIME.indexOf(" " + x.k + " ") >= 0 || WEEK.indexOf(" " + x.k + " ") >= 0 || at(a, j, "in the")
    || (x.k === "instead" && at(a, j + 1, "of") && a[j + 2] && (num(a, j + 2) || /^\d/.test(a[j + 2].k)))
    || (x.k === "not" && a[j + 1] && (num(a, j + 1) || /^\d{1,2}(:\d\d)?$/.test(a[j + 1].k)) && !a[(num(a, j + 1) || { j: j + 2 }).j]))
}

// Lengths (2.1) and times (2.2) in digits, in place
function digits(a) {
  var paid = a.some(function (x) { return !x.q && /^(pay|paid|owe|owes|cost|costs|price|send|transfer|tip|venmo|dollars?|euros?|bucks|pounds?|lbs?|miles?|km|kg)$/.test(x.k) })
  for (var z = 0; z < a.length; z++) {                               // "standup mon 9.15", "lunch 12.30 tomorrow"
    if (a[z].q) continue
    var pre0 = z ? a[z - 1].k : "", dot = /^(\d|1\d|2[0-3])\.([0-5]\d)$/.exec(a[z].k)
    if (dot && !paid && (DAYS.indexOf(" " + pre0 + " ") >= 0 || (a[z + 1] && DAYS.indexOf(" " + a[z + 1].k + " ") >= 0))) a[z] = tok(+dot[1] + ":" + dot[2], a[z].p)
  }
  var link = a[1]
  if (a[0].k === "alarm" && link && !link.q && /^(for|to)$/.test(link.k) && a[2]) {   // "alarm for seven" is alarm at seven
    a[1] = tok("at", link.p)
    if (lengthAt(a, 2) || !(timeAt(a, 2) || (link.k === "to" && /^\d{1,2}(:\d\d)?$/.test(a[2].k)))) a[1] = link   // "for two hours", "for two of us"
  }
  if (a[0].k === "alarm" && a.length > 2 && !a[1].q && /^\d{1,2}$/.test(a[1].k) && /^[0-5]\d$/.test(a[2].k) && endsTime(a, 3))
    a.splice(1, 2, tok(a[1].t + ":" + a[2].t, a[2].p))                // "alarm 6 30"
  for (var x = 1; x + 1 < a.length; x++)                             // "alarm for 5 45", "leave at 5 45"
    if (/^\d{1,2}$/.test(a[x].k) && +a[x].k < 24 && /^[0-5]\d$/.test(a[x + 1].k) && !a[x].q && !a[x].p && !a[x + 1].q && (endsTime(a, x + 2) || /^(am|pm)$/.test(a[x + 2].k))
      && (a[x - 1].k === "at" || (x < 5 && /^(alarm|wake)$/.test(a[0].k) && /^(for|up|me|alarm)$/.test(a[x - 1].k)))) a.splice(x, 2, tok(a[x].t + ":" + a[x + 1].t, a[x + 1].p))
  for (x = 1; x < a.length && x < 5 && /^(alarm|wake)$/.test(a[0].k); x++)
    if (/^[1-9][0-5]\d$/.test(a[x].k) && !a[x].q && /^(alarm|at|for|up|me)$/.test(a[x - 1].k) && endsTime(a, x + 1)) a[x] = tok(a[x].k.charAt(0) + ":" + a[x].k.slice(1), a[x].p)   // "alarm 530"
  if (a[1] && a[1].k === "o'clock" && !a[0].q && (/^\d{1,2}$/.test(a[0].k) || num(a, 0)) && a.length > 2) a.unshift(tok("at"))          // "two o'clock meeting"
  var timer = /^(timer|alarm|reminder)$/.test(a[0].k) || /^(timer|alarm|reminder)$/.test(a[a.length - 1].k)   // named at the start or end
  for (var i = 0; i < a.length; i++) {
    if (a[i].q) continue
    var L = i && /^(a|an)$/.test(a[i - 1].k) ? null : lengthAt(a, i), pre = a.slice(Math.max(0, i - 3), i).map(function (x) { return x.k }).join(" ")   // "a 5 minute timer" reads wrong in Add
    if (L && / for$|^for$/.test(pre) && endsTime(a, L.j) && a.slice(0, i - 1).some(function (y, z) { return !y.q && (/^\d{1,2}(:\d\d)?(am|pm)?$/.test(y.k) && (y.k.length > 2 || /^(at|to)$/.test((a[z - 1] || {}).k) || (z && DAYS.indexOf(" " + a[z - 1].k + " ") >= 0) || /^(am|pm)$/.test(a[z + 1].k)) || /^(noon|midnight)$/.test(y.k)) })) pre = "in"   // "friday 3pm for two hours"
    if (L && at(a, L.j, "from now")) { Array.prototype.splice.apply(a, [i, L.j + 2 - i].concat(made("in " + L.text, a[L.j + 1].p))); continue }          // "two hours from now"
    var T = L ? (timer || /(^| )in$|for the next$/.test(pre)) && !(a[L.j] && a[L.j].k === "of" && a[0].k !== "timer") && L : timeAt(a, i)
    if (T) Array.prototype.splice.apply(a, [i, T.j - i].concat(made(T.text, a[T.j - 1].p)))
    if (!L) secondEnd(a, i)
  }
  if (a[0].k === "timer")                                            // "timer 1 minute 30"
    for (x = 2; x < a.length; x++)
      if (/^(minutes?|mins?|hours?|hrs?)$/.test(a[x - 1].k) && !a[x - 1].p && /^\d{1,2}$/.test(a[x - 2].k) && /^[1-5]?\d$/.test(a[x].k) && !a[x].q && (!a[x + 1] || /^(for|please)$/.test(a[x + 1].k)))
        a.splice(x + 1, 0, tok(/^m/.test(a[x - 1].k) ? "sec" : "min"))
}

// "from two to four", "from noon to two", "between 2 and 4": the other end of a time that stands at i
function secondEnd(a, i) {
  var b = a[i - 1] ? a[i - 1].k : "", j = i + 1, T
  if (!/^(noon|midnight|\d{1,2}(:\d\d)?)$/.test(a[i].k) || !(b === "from" || b === "between" || DAYS.indexOf(" " + b + " ") >= 0)) return
  if (a[j] && /^(am|pm)$/.test(a[j].k)) j++
  if (!a[j] || a[j].q || !(b === "between" ? a[j].k === "and" : /^(to|till|until)$/.test(a[j].k)) || !a[j + 1]) return
  T = timeAt(a, j + 1, b === "from" && !a[j].p ? "from" : true)          // "from nine to five work"
  if (T) Array.prototype.splice.apply(a, [j + 1, T.j - j - 1].concat(made(T.text, a[T.j - 1].p)))
  if (b === "between" && /^(noon|midnight|\d{1,2}(:\d\d)?)$/.test(a[j + 1].k) && endsTime(a, j + 2 + (a[j + 2] && /^(am|pm)$/.test(a[j + 2].k) ? 1 : 0))) {
    a[i - 1] = tok("from")
    a[j] = tok("to")
  }
}

// Days in words (2.8): "the day after tomorrow", "in two weeks", "three days from now", "January fifth", "the third of May"
function dates(a) {
  var i, n, o, x
  function put(from, to, text) { Array.prototype.splice.apply(a, [from, to - from].concat(made(text, a[to - 1].p))) }
  function ordinal(j) {                                              // {n, j}: "fifth", "twenty-first", "twenty first"
    var m, t = a[j]
    if (!t || t.q) return null
    if (has(ORDINAL, t.k)) return { n: ORDINAL[t.k], j: j + 1 }
    if ((m = /^(twenty|thirty)-([a-z]+)$/.exec(t.k)) && has(ORDINAL, m[2]) && ORDINAL[m[2]] < 10) return { n: NUM[m[1]] + ORDINAL[m[2]], j: j + 1 }
    if (/^(twenty|thirty)$/.test(t.k) && a[j + 1] && !t.p && has(ORDINAL, a[j + 1].k) && ORDINAL[a[j + 1].k] < 10) return { n: NUM[t.k] + ORDINAL[a[j + 1].k], j: j + 2 }
    return null
  }
  // may and march are words too: a month only with a capital and not first in the line
  function month(j) { return a[j] && !a[j].q && MONTH.indexOf(" " + a[j].k + " ") >= 0 && (!/^(may|march|mar|dec|sun)$/.test(a[j].k) || (j > 0 && /^[A-Z]/.test(a[j].t)) || (j > 1 && a[j - 1].k === "of")) }
  for (i = 0; i < a.length; i++) {
    if (a[i].q) continue
    if (WEEK.indexOf(" " + a[i].k + " ") >= 0 && !a[i].p) {           // "Tuesday next week", "next week Tuesday": next Tuesday
      x = at(a, i + 1, "next week") ? 3 : at(a, i + 1, "of next week") ? 4 : 0
      if (x) { put(i, i + x, "next " + a[i].t); i++; continue }
    }
    if (at(a, i, "next week") && a[i + 2] && !a[i + 2].q && WEEK.indexOf(" " + a[i + 2].k + " ") >= 0) { a.splice(i + 1, 1); i++ }
    else if (at(a, i, "next week on") && a[i + 3] && !a[i + 3].q && WEEK.indexOf(" " + a[i + 3].k + " ") >= 0) { a.splice(i + 1, 2); i++ }
    else if (at(a, i, "end of day") || at(a, i, "end of the day") || at(a, i, "eod")) {                             // "email Omar by end of day Friday"
      n = a[i].k === "eod" ? i + 1 : at(a, i, "end of day") ? i + 3 : i + 4
      x = i
      while (x > 1 && /^(by|the|at|before)$/.test(a[x - 1].k)) x--
      if (x > 0 && (!a[n] || /^(today|tomorrow)$/.test(a[n].k) || WEEK.indexOf(" " + a[n].k + " ") >= 0) && !a.some(function (y) { return /^\d/.test(y.k) })) {
        if (a[n]) a.splice(x, n - x)
        else put(x, n, a.some(function (y, z) { return z < x && DAYS.indexOf(" " + y.k + " ") >= 0 }) ? "" : "today")
        if (a[x] && !a[x].t) a.splice(x, 1)
      }
    } else if (a[i].k === "sometime" && a[i + 1] && i && (DAYS.indexOf(" " + a[i + 1].k + " ") >= 0 || /^(on|before|by|next)$/.test(a[i + 1].k))) { a.splice(i, 1); i-- }
    else if (at(a, i, "first thing tomorrow")) put(i, i + (at(a, i + 3, "morning") ? 4 : 3), "tomorrow morning")
    else if (at(a, i, "the day after tomorrow")) put(i, i + 4, "in 2 days")
    else if (at(a, i, "day after tomorrow")) put(i, i + 3, "in 2 days")
    else if ((n = num(a, i) || (/^\d{1,3}$/.test(a[i].k) || /^an?$/.test(a[i].k) ? { n: /^a/.test(a[i].k) ? 1 : +a[i].k, j: i + 1 } : null)) && a[n.j] && !a[n.j].q && /^(days?|weeks?)$/.test(a[n.j].k)) {
      if (at(a, n.j + 1, "from now") || at(a, n.j + 1, "from today")) { put(i, n.j + 3, "in " + n.n + " " + a[n.j].k); i += 2 }
      else if (i && a[i - 1].k === "in") { put(i, n.j, String(n.n)); i++ }
    } else if (month(i)) {
      if ((o = ordinal(i + 1)) && o.n <= 31) put(i + 1, o.j, String(o.n))
      else if ((o = ordinal(i + 2)) && at(a, i + 1, "the") && o.n <= 31) put(i + 1, o.j, String(o.n))
      if (a[i + 3] && /^\d{1,2}$/.test(a[i + 1].k) && /^(to|through|thru|till|until)$/.test(a[i + 2].k) && /^\d{1,2}(st|nd|rd|th)?$/.test(a[i + 3].k) && endsTime(a, i + 4)) {
        a[i + 2] = tok("to")                                         // "January 12 through 14"
        a.splice(i + 3, 0, tok(a[i].t))
      } else if (a[i + 3] && /^\d{1,2}(st|nd|rd|th)?$/.test(a[i + 1].k) && /^(through|thru)$/.test(a[i + 2].k) && MONTH.indexOf(" " + a[i + 3].k + " ") >= 0) a[i + 2] = tok("to")
      else if (a[i + 1] && !a[i + 1].q && (x = /^(\d{1,2})-(\d{1,2})$/.exec(a[i + 1].k)) && +x[1] < +x[2] && +x[2] <= 31 && endsTime(a, i + 2))    // "Jan 14-16"
        put(i + 1, i + 2, x[1] + " to " + a[i].t + " " + x[2])
    } else if ((o = ordinal(i)) && o.n <= 31) {
      x = at(a, o.j, "of") ? o.j + 1 : o.j
      if (month(x)) { n = i && a[i - 1].k === "the" ? i - 1 : i; put(n, x, String(o.n)); i = n + 1 }
      else if (i > 1 && a[i - 1].k === "the" && (/^(on|by|for)$/.test(a[i - 2].k) || WEEK.indexOf(" " + a[i - 2].k + " ") >= 0) && (endsTime(a, o.j) || at(a, o.j, "of the month") || (WEEK.indexOf(" " + a[i - 2].k + " ") >= 0 && num(a, o.j)) || /^(at|from|by|and|noon)$/.test(a[o.j].k)))      // "on the fifth", "tuesday the fifth at one"
        put(i, o.j, o.n + (o.n % 10 === 1 && o.n !== 11 ? "st" : o.n % 10 === 2 && o.n !== 12 ? "nd" : o.n % 10 === 3 && o.n !== 13 ? "rd" : "th"))
    }
  }
}

// An item at s: {sort, s, j, text, mer, unit}; sort is time (a connector, am, pm, o'clock or a colon), length, day
// (a weekday) or num (a bare number). Words of a length are no item: digits() has to make them digits first.
function itemAt(a, s) {
  var t = a[s], c = s, conn = "", w, dig, n, j, mer = "", text, x
  if (!t || t.q) return null
  if (CONN.indexOf(" " + t.k + " ") >= 0) { conn = t.k; c = s + 1 }
  w = a[c]
  if (!w || w.q) return null
  if (!conn && (WEEK + "today tomorrow tonight ").indexOf(" " + w.k + " ") >= 0) return { sort: "day", s: s, j: c + 1, text: w.t, mer: "", unit: "" }
  if (/^(noon|midnight)$/.test(w.k)) return { sort: "time", s: s, j: c + 1, text: w.t, conn: conn, mer: "", unit: "" }
  dig = /^\d{1,2}(:\d\d)?$/.test(w.k)
  n = dig ? { n: 0, j: c + 1 } : num(a, c)
  if (!n || (!dig && a[n.j] && has(UNIT, a[n.j].k))) return null
  text = dig ? w.t : String(n.n)
  j = n.j
  if (!dig && n.n <= 12 && (x = minuteAt(a, j)) && !(a[x.j] && has(UNIT, a[x.j].k))) { text += ":" + (x.n < 10 ? "0" : "") + x.n; j = x.j; dig = true }   // "no nine fifteen"
  if (a[j] && !a[j].q && /^(am|pm|o'clock)$/.test(a[j].k)) { mer = a[j].t; text += " " + mer; j++ }
  if (!mer && a[j] && !a[j].q && has(UNIT, a[j].k)) return { sort: "length", s: s, j: j + 1, text: text + " " + a[j].t, mer: "", unit: a[j].t }
  return { sort: conn || mer || (dig && /:/.test(text)) ? "time" : "num", s: s, j: j, text: text, conn: conn, mer: mer, unit: "" }
}

function parse(a) {
  var out = [], i = 0, it
  while (i < a.length) if ((it = itemAt(a, i))) { out.push(it); i = it.j } else i++
  return out }

// A bare number fits an item of any sort but a weekday; the other sorts only their own
function fits(have, want) { return have === want || (have !== "day" && want !== "day") }

function tailOk(a, j) {
  var x = a[j]
  return !x || (!x.q && (/,/.test(a[j - 1].p) || TAIL.indexOf(" " + x.k + " ") >= 0))
}

// Corrections (2.6): a marker with an item after it replaces the item before it of the same sort; the marker goes
// "Lunch at 11 am, no, at 1": the corrected time takes the half of the day that lies nearer to the first one: 1 pm
function nearHalf(target, it) {
  var m = /^(\d{1,2})(?::(\d\d))?$/.exec(it.text), t = /(\d{1,2})(?::(\d\d))?/.exec(target.text), at1, want
  if (!m || !/^(am|pm)$/i.test(target.mer) || +m[1] > 12 || !+m[1] || !t) return it.text + (it.sort === "num" && target.mer ? " " + target.mer : "")
  at1 = (+t[1] % 12 + (/^pm$/i.test(target.mer) ? 12 : 0)) * 60 + +(t[2] || 0)
  want = +m[1] % 12 * 60 + +(m[2] || 0)
  var far = function (x) { var d = Math.abs(x - at1); return Math.min(d, 1440 - d) }
  return it.text + " " + (far(want) < far(want + 720) || (far(want) === far(want + 720) && /^am$/i.test(target.mer)) ? "am" : "pm")
}
function corrections(a) {
  for (var o = 1; o + 2 < a.length; o++)                             // "at seven instead of six"
    if (at(a, o, "instead of") && !a[o].q && (itemAt(a, o + 2) || {}).j === a.length && itemAt(a, o - 1)) a = a.slice(0, o).concat([tok("not")], a.slice(o + 2))
  var tried = 0, many = -1                                                      // three times in the line or more: 1
  for (var m = 0; m < a.length; m++) {
    var L = 0, x, n, s, it, prior, same, target, text, mid, keep, not = false
    if (a[m].q) continue
    for (x = 0; x < MARKERS.length && !L; x++) if (at(a, m, MARKERS[x])) L = MARKERS[x].split(" ").length
    if (!L && !(not = at(a, m, "not"))) continue
    if (many < 0) many = parse(a).filter(function (p) { return p.sort !== "day" }).length > 2 ? 1 : 0
    if (many) return kindNamed(a) || parse(a).some(function (p) { return p.sort === "time" || p.sort === "length" || (a[p.j] && /^(to|till|until)$/.test(a[p.j].k)) }) ? { a: a, stop: STOP_ONE } : { a: a, stop: null }
    s = m + (L || 1)
    if (L && a[s] && /^(at|to|for|by)$/.test(a[s].k)) s++
    it = itemAt(a, s)
    if (!it || (it.sort === "day" && not) || !(tailOk(a, it.j) || (it.sort === "day" && a[it.j] && /^(at|noon|morning|afternoon|evening|night|\d.*)$/.test(a[it.j].k)) || (L > 1 && it.sort !== "num" && a[it.j] && !a[it.j].q))) continue
    if (a.slice(it.j).some(function (y) { return /^(if|when|unless)$/.test(y.k) })) continue
    if (++tried > 6) return { a: a, stop: STOP_ONE }                 // nobody corrects themself that often
    prior = parse(a.slice(0, m))
    if (!prior.length) {                                             // "call mum actually at six"
      if (L && /^actually$/.test(a[m].k) && (it.sort !== "num" || s > m + L) && m) { a = a.slice(0, m).concat(a.slice(m + 1)); m-- }
      continue
    }
    for (x = 0; x + 1 < prior.length; x++)
      if (prior[x + 1].s === prior[x].j + 1 && /^(to|till|until)$/.test(a[prior[x].j].k)) return { a: a, stop: STOP_ONE }
    same = prior.filter(function (p) { return fits(p.sort, it.sort) })
    if (same.length !== 1) { if (same.length || !not) return { a: a, stop: STOP_ONE }; continue }
    target = same[0]
    if (not) { keep = a.slice(0, m); keep[m - 1] = copy(keep[m - 1], ""); return { a: keep.concat(a.slice(it.j)), stop: null } }   // "at 3, not 4, to call Ivo"
    if (it.sort === "num" && target.sort === "time" && +it.text > 23) return { a: a, stop: STOP_ONE }
    text = it.sort === "num" ? (target.sort === "time" ? (target.conn ? target.conn + " " : "") + nearHalf(target, it)
      : target.sort === "length" ? it.text + " " + target.unit : it.text) : (it.sort === "time" && target.conn ? target.conn + " " : "") + (it.sort === "time" && target.sort === "time" ? nearHalf(target, it) : it.text)
    mid = a.slice(target.j, m)
    if (L && a[it.j] && a[it.j].k === "to" && mid.length && mid[0].k === "to") mid = []      // "at three to call, no, at four to call Ivo": said anew
    for (x = 0; x < MARKERS.length; x++)                             // "at 4, scratch that, make it 5"
      while (mid.length && at(mid, mid.length - (n = MARKERS[x].split(" ").length), MARKERS[x])) { mid = mid.slice(0, -n); x = 0 }
    if (mid.length) mid[mid.length - 1] = copy(mid[mid.length - 1], a[it.j - 1].p)
    a = a.slice(0, target.s).concat(made(text, a[it.j - 1].p), mid, a.slice(it.j))
    m = target.s
  }
  return { a: a, stop: null }
}

// "set a 5 minute timer for the eggs", "start a half-hour timer": the length said before the word timer (2.4), or null
var ASKS = ["let's say", "let's do", "let's have", "set me", "start me", "set up", "put on", "give me", "i need", "i want", "set", "start", "put", "do", "make", "run"]
var NOT_TIMER = /^(timer|before|after|from|until|till|late|early|left|ago|at|in|and|or|is|was|per|to|of|away|later|more|max|each|every|a)$/
var LATER = /^(at|tomorrow|today|tonight|noon|midnight|ago|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday|remind|timer|alarm|reminder)$/
function lengthTimer(a) {
  var i = 0, x, m, v, verb = false, name
  if (a.length > 3 && a[a.length - 1].k === "timer" && a[0].q)       // "'the big pot' 20 min timer"
    for (x = 1; x < a.length - 1; x++) if (!a[x].q) { m = lengthAny(a, x); if (m && m.j === a.length - 1 && a.slice(0, x).every(function (y) { return y.q })) return made("timer " + m.text, "").concat(a.slice(0, x)); break }
  for (x = 0; x < ASKS.length && !i; x++) if (at(a, 0, ASKS[x])) i = ASKS[x].split(" ").length
  if (a[i] && /^(a|an|another)$/.test(a[i].k) && a[i + 1] && !/^(hour|minute|quarter|half|couple)$/.test(a[i + 1].k)) i++
  m = a[i] && !a[i].q && (lengthAt(a, i) || (/^\d{1,3}$/.test(a[i].k) && a[i + 1] && !a[i + 1].q && has(UNIT, a[i + 1].k) ? { text: a[i].t + " " + a[i + 1].t, j: i + 2 } : null))
  for (x = m ? m.j : 0; m && x < a.length && x <= m.j + 3; x++) {    // "seven minutes egg timer", "start a twenty minute nap timer", "ten minute timer called laundry"
    if (a[x].k === "timer" && !a[x].q) {
      name = a.slice(m.j, x)
      if (!a[x + 1] && name.length) return made("timer " + m.text, "").concat(name)
      if (a[x + 1] && a[x + 1].k === "for" && a[x + 2] && !name.length && !a[x].p) return made("timer " + m.text, "").concat(a.slice(x + 1))       // "eighteen minute timer for the pizza"
      if (a[x + 1] && /^(called|named)$/.test(a[x + 1].k) && a[x + 2]) return made("timer " + m.text, "").concat(name, a.slice(x + 2))
      break
    }
    if (a[x].q || a[x].p || NOT_NAME.test(a[x].k)) break
  }
  i = 0
  for (x = 0; a[x] && /^\d{1,3}$/.test(a[x].k) && a[x + 1] && !a[x].q && has(UNIT, a[x + 1].k); ) x += at(a, x + 2, "and") ? 3 : 2     // "3 min 30 sec timer tea"
  if (x && a[x] && x <= 4 && !a[x - 1].p && !a[x].q && !NOT_TIMER.test(a[x].k) && UNIT[a[1].k] && !a.some(function (y) { return !y.q && (/^\d/.test(y.k) && a.indexOf(y) >= x || LATER.test(y.k)) }))
    return [tok("timer")].concat(a.slice(0, x), a.slice(/^(for|on)$/.test(a[x].k) && a[x + 1] ? x + 1 : x))                    // "5 min tea", "10 min for the eggs"
  if (a.length > 3 && at(a, a.length - 1, "timer") && !a[a.length - 1].q && (m = x ? { text: join(a.slice(0, x)), j: x } : lengthAt(a, 0)) && at(a, m.j, "for") && m.j + 2 < a.length)
    return made("timer " + m.text, "").concat(a.slice(m.j + 1, -1))  // "twelve minutes for the potatoes timer"
  if (!x && (m = lengthAt(a, 0)) && a[m.j] && a[m.j].k === "for" && a[m.j + 1] && !a.some(function (y) { return !y.q && (/^\d/.test(y.k) || LATER.test(y.k)) }))
    return made("timer " + m.text, "").concat(a.slice(m.j + 1))      // "ten minutes for the pizza"
  if (!x && (m = lengthAt(a, 0)) && /^(minutes|min|mins|hours|hrs|seconds|secs)$/.test(a[m.j - 1].k) && a[m.j] && a[m.j].k !== "on" && a.length <= m.j + 3 && !a[m.j - 1].p && !a[m.j].q && !NOT_TIMER.test(a[m.j].k) && !a.some(function (y, z) { return !y.q && z >= m.j && (/^\d/.test(y.k) || LATER.test(y.k) || has(NUM, y.k)) }))
    return made("timer " + m.text, "").concat(a.slice(m.j))          // "twelve minutes cookies"
  if (x && at(a, x, "timer") && a[x + 1]) return [tok("timer")].concat(a.slice(0, x), a.slice(x + 1))
  for (x = 0; x < ASKS.length && !verb; x++) if (at(a, 0, ASKS[x])) { i = ASKS[x].split(" ").length; verb = true }
  for (x = 0; x < PHRASES.length && !v; x++) if (at(a, i, PHRASES[x][0])) v = { text: PHRASES[x][1], j: i + PHRASES[x][2] }
  if (!v && a[i] && /^(a|an|my|another)$/.test(a[i].k) && !(/^an?$/.test(a[i].k) && at(a, i + 1, "timer"))) i++
  if (!a[i] || a[i].q) return null
  if (v) x = 0                                                       // "a quarter of an hour timer"
  else if (!i) return null
  else if ((m = /^([a-z]+|\d{1,3})-([a-z]+)$/.exec(a[i].k)) && has(UNIT, m[2]) && (m[1] === "half" || has(NUM, m[1]) || /^\d/.test(m[1])))
    v = { text: m[1] === "half" ? (UNIT[m[2]] === 3600 ? "30 min" : "") : (has(NUM, m[1]) ? NUM[m[1]] : m[1]) + " " + m[2], j: i + 1 }
  else if (at(a, i, "half hour")) v = { text: "30 min", j: i + 2 }
  else if (/^\d{1,3}$/.test(a[i].k) && a[i + 1] && !a[i + 1].q && has(UNIT, a[i + 1].k)) v = { text: a[i].t + " " + a[i + 1].t, j: i + 2 }
  else if (/^(hour|minute)$/.test(a[i].k)) v = { text: "1 " + a[i].t, j: i + 1 }
  else v = lengthAt(a, i)
  if (!v || !v.text || !at(a, v.j, "timer") || (!verb && a[v.j + 1] && !at(a, v.j + 1, "for"))) return null
  return made("timer " + v.text, a[v.j].p).concat(a.slice(v.j + 1))
}

var NOT_NAME = /^(a|an|the|my|buy|get|order|fix|return|test|check|find|read|clean|replace|bring|is|was|remind|reminder|alarm|event|note|set|start|put|do|make|run|to|in|for|at|on|by)$/
// "egg timer for 4 minutes", "oven timer 1 hour 15 minutes": the timer by its name, then its length to the end
function namedTimer(a) {
  var e = a.length - 1, b = e - 2                                    // "pasta 11 min timer"
  if (e >= 3 && b <= 3 && a[e].k === "timer" && !a[e].q && has(UNIT, a[e - 1].k) && /^\d{1,3}$/.test(a[b].k)
    && !a.slice(0, b).some(function (x) { return x.q || x.p || NOT_NAME.test(x.k) || /\d/.test(x.k) })) return [tok("timer")].concat(a.slice(b, e), a.slice(0, b))
  for (var i = 1; i <= 3 && i + 1 < a.length; i++) {
    if (a[i].k !== "timer" || a[i].q) continue
    for (var x = 0; x < i; x++) if (a[x].q || NOT_NAME.test(a[x].k)) return null
    var j = a[i + 1].k === "for" ? i + 2 : i + 1, rest = a.slice(j), end = lengthAt(a, j) || (a[j + 1] && /^\d{1,3}$/.test(a[j].k) && !a[j].q && has(UNIT, a[j + 1].k) ? { text: a[j].t + " " + a[j + 1].t, j: j + 2 } : null)
    if (end && MARKERS.some(function (y) { return at(a, end.j, y) })) { rest = a.slice(end.j); rest[rest.length - 1] = copy(rest[rest.length - 1], ","); return made("timer " + end.text, a[end.j - 1].p).concat(rest, a.slice(0, i)) }   // "tea timer five minutes, actually make that four"
    if (!rest.length || !(lengthAt(a, j) || (/^\d{1,3}$/.test(rest[0].k) && rest[1] && has(UNIT, rest[1].k)))) return null
    for (x = 0; x < rest.length; x++) if (!/^\d{1,3}$/.test(rest[x].k) && !has(UNIT, rest[x].k) && !has(NUM, rest[x].k) && !/^(and|a|an|half|quarter|of)$/.test(rest[x].k)) return null
    rest[rest.length - 1] = copy(rest[rest.length - 1], "")
    return [tok("timer")].concat(rest, a.slice(0, i))
  }
  return null
}

// Kind phrases (2.4): at the start, the plain word. A timer or an alarm said in the middle or at the end, with its
// length or time, goes to the front.
var WANTS = ["i need", "i want", "can i get", "could i get", "can i have", "could i have", "give me", "get me"]

// What dictation leaves in: "uh" and "um" anywhere, a word said twice ("the, the"), and "..." for a pause
function spoken(a) {
  var out = []
  if (a.length && /^(calendar|timer|alarm|event|reminder):$/.test(a[0].k) && !a[0].q) a[0] = tok(a[0].t.slice(0, -1), a[0].p)
  a.forEach(function (x) {
    var last = out[out.length - 1]
    if (/:$/.test(x.k) && out.length && !x.q && (has(NUM, x.k.slice(0, -1)) || /^\d.*(am|pm|\d):$|^(am|pm|noon):$/.test(x.k) || DAYS.indexOf(" " + x.k.slice(0, -1) + " ") >= 0)) x = tok(x.t.slice(0, -1), ",")      // "tomorrow at half nine: ..."
    if (!x.q && /^(um|uh|uhm|umm|uhh|erm|hmm)$/.test(x.k) || (!x.q && x.t === "er")) { if (last && x.p && !last.p && out.length > 1) last.p = x.p === "," ? "" : x.p; else if (last && last.p === "," && x.p === "," && /^(the|a|an|to|my|for|at|in|on|of|until|till|by|from)$/.test(last.k)) last.p = ""; return }
    if (last && !x.q && x.k === "m" && /^[ap]$/.test(last.k) && !last.p && out.length > 1 && (/^\d/.test(out[out.length - 2].k) || has(NUM, out[out.length - 2].k))) { out[out.length - 1] = tok(last.k + "m", x.p); return }   // "nine a m"
    if (last && !x.q && !last.q && x.k === last.k && /^(the|to|a|an|at|my|for|and|in|on|of|is|me|i)$/.test(x.k) && /^,?$/.test(last.p)) { last.p = x.p; return }
    if (!x.q && last && (/^(at|around|about|by|like|until|till)$/.test(last.k) || (/^\d/.test(x.k) && +/^\d+/.exec(x.k)[0] < 13)) && /^(\d{1,2}(:\d\d)?|[a-z]{3,6})-?ish$/.test(x.k) && (/^\d/.test(x.k) || has(NUM, x.k.replace(/-?ish$/, "")))) { x = tok(x.t.replace(/-?ish$/i, ""), x.p); if (!/^(at|around|about|by|like|until|till)$/.test(last.k)) out.push(tok("at")) }   // "at 5ish", "coffee 10ish tomorrow"
    if (!x.q && x.k === "like" && x.p === "," && last && last.p === ",") { last.p = ""; return }                 // "remind me, like, at 3"
    out.push(/^\.{2,}$/.test(x.p) ? copy(x, ",") : /^\?{2,}$/.test(x.p) ? copy(x, "?") : copy(x, x.p))
  })
  return out.length ? out : a
}

// A line that tells what was, or how long something is, asks for nothing: "I waited 20 minutes for the bus", "that was a 5
// minute walk", "the meeting was at 3 last week", "order the cake for the 9th" (not on the 9th). It stays a note.
var COMPOUND = new RegExp("^((alarm (clock|system|company|sound|code|battery|panel)|timer (battery|app|button|function|knob)|meeting (place|point|spot)|event (planner|planner's|space|venue|staff|details|photos|tickets|page)|meeting (notes|room|minutes|agenda|link|went|ran)|reminder (app|email|card|letter)) "
  + "|(alarm|timer|event|meeting|reminder) (is|was|were|went|needs|didn't|doesn't|has|broke|rang|goes|failed|keeps|won't|isn't|wasn't) )")
function story(a) {
  var i, it, kind = /^(remind|reminder|timer|alarm|wake|event|meeting|note)$/.test(a[0].k), s = a.map(function (x) { return x.q ? "\"" : x.k + (x.p === "," ? "," : "") }).join(" ") + " ", free
  if (/^(what|what's|whats|when|when's|where|where's|who|who's|why|how|how's|is|are|does|did|was|were|do i|do we|do you|am i|should i|should we) /.test(s)) return true          // a question asks for nothing to be made
  if (/ (hours?|minutes?|days?|weeks?) to go /.test(s) || /^(an? |half an )?(\d{1,3} )?(hours?|minutes?|mins?) of (?!the )[a-z]/.test(s)) return true
  if (COMPOUND.test(s) && !a.some(function (x) { return !x.q && (DAYS + "noon midnight at ").indexOf(" " + x.k + " ") >= 0 || /^(am|pm)$|^\d+(:\d\d|am|pm)/.test(x.k) })) return true
  if (/^(meeting|event|alarm|timer|reminder) (ran|went|was|were) /.test(s)) return true
  if (kind) return !/\d/.test(s) && !a.some(function (x) { return !x.q && (DAYS + "noon midnight ").indexOf(" " + x.k + " ") >= 0 }) && COMPOUND.test(s)
  if (/ at \d{1,3} (minute|min|hour|second|sec|degree|floor|percent|mile|dollar|cent)s? /.test(s) || /(^| )(1\/[234568]|[23]\/[345]|10\/10|24\/7) (cups?|tsp|tbsp|teaspoons?|tablespoons?|of|off|done|full|empty|pounds?|lbs?|inch|inches|miles?|gallons?|price|way|tank|sheet|yards?|pharmacy|support|service|access)( |$)/.test(s)) return true
  if (/^(find|show|show me|get|look for|search for) (the |my |all |those )*(photos|pictures|pics) /.test(s) && !/ (at|to) \d/.test(s)) return true
  if (/^the \d{1,2}(:\d\d)?( ?(am|pm|o'clock))? [a-z]/.test(s) && !a.some(function (x, y) { return !x.q && (y > 2 && x.k === "at" || (DAYS + MONTH).indexOf(" " + x.k + " ") >= 0) })) return true              // "the 6 pm news"
  if (/^(we|i|he|she|they|it|who) sat /.test(s)) return true
  if (a[0].k === "sat" && a[1] && /^(with|down|in|on|at|there|next|by|through)$/.test(a[1].k)) return true
  free = !a.some(function (x) { return !x.q && ((DAYS + MONTH).indexOf(" " + x.k + " ") >= 0 || /^(am|pm|noon|midnight)$|^\d.*([:\/]|am$|pm$)/.test(x.k)) }) && !/(^| )at \d{1,2} /.test(s)
  if (free && (/^(the )?(\d{1,2}(-| to )\d{1,2} (shift|job|on|of|people|pages|years|minutes|days|times|scale)|9(-| to )5) |^\d{1,2}-\d{1,2} $/.test(s)
    || /(^| )(pages?|chapters?|ages?|aged|grades?|rooms?|steps?|levels?|lanes?|rows?|seats?|sizes?|questions?|items?|numbers?|figures?|verses?|scale of|won|lost|score|beat them) \d{1,3}(-| to | through | thru )\d/.test(s))) return true
  if (free && !/ (in|within|next) /.test(" " + s) && / for (an?|\d{1,3}) (hour|hours|minutes?|mins?) /.test(s) && !/^\d/.test(s)) return true      // "bake at 350 for 20 minutes": no moment is named
  if (/^(i |we )?(ran|walked|waited|drove|slept|spent|finished|rode|swam|won|lost|paid|sold|forgot|missed|went|watched|worked|arrived|talked|woke) /.test(s)) return true
  if (/ \d{1,3} (minutes?|mins?|hours?|days?|weeks?) (long|late|early|old|away|short|too) /.test(s)) return true
  for (i = 0; i < a.length; i++) {
    if (a[i].q) continue
    if (/^(yesterday|ago)$/.test(a[i].k) || (a[i].k === "last" && a[i + 1] && /^(week|month|year|night|time)$/.test(a[i + 1].k))) return true
    if (i && i < 5 && /^(was|were)$/.test(a[i].k)) return true
    it = has(UNIT, a[i].k) && i && (/^\d{1,3}$/.test(a[i - 1].k) || has(NUM, a[i - 1].k)) ? i - 1 : -1
    if (it > 0 && (/^(a|an|the|that)$/.test(a[it - 1].k) || (a[0].k === "i" && !/^(in|next)$/.test(a[it - 1].k)))) return true
  }
  if (/^(move|reschedule|push|shift|switch|change|bump)$/.test(a[0].k) && a.some(function (x, y) { return y > 1 && y < 7 && !x.q && (/^(to|from|until)$/.test(x.k) || (x.k === "by" && a[y + 2] && has(UNIT, a[y + 2].k))) })) return true
  if (/^(order|book|buy|reserve|get|bake|make|prepare|print)$/.test(a[0].k))
    for (i = 1; i + 1 < a.length; i++)
      if (a[i].k === "for" && !a[i].q && (DAYS.indexOf(" " + a[i + 1].k + " ") >= 0 || dateAt(a, i + 1)) && !/^(today|tonight)$/.test(a[i + 1].k)) return true
  return false
}
// "the 9th", "Jan 9", "9 January", "1/9" at i
function dateAt(a, i) {
  var D = /^\d{1,2}(st|nd|rd|th)?$/, x = a[i], y = a[i + 1]
  return /^\d{1,2}\/\d{1,2}$/.test(x.k) || (!!y && ((x.k === "the" && /^\d{1,2}(st|nd|rd|th)$/.test(y.k)) || (MONTH.indexOf(" " + x.k + " ") >= 0 && D.test(y.k)) || (D.test(x.k) && MONTH.indexOf(" " + y.k + " ") >= 0)))
}

// A second time tied on by "or" or "and": "alarm 7 and 8", "ten minutes or maybe twenty". One line makes one thing.
function second(a) {
  var i, j, it = null, p
  for (i = 0; i < a.length; i++) {
    p = itemAt(a, i)
    if (p) { it = p.sort === "day" ? null : p; i = p.j - 1; continue }
    if (!it || i !== it.j || a[i].q || !/^(or|and)$/.test(a[i].k)) { it = null; continue }
    if (it.sort === "num" && !(kindNamed(a) && it.s <= 2)) continue
    j = i + 1
    while (a[j] && /^(maybe|also|then|at|perhaps|even)$/.test(a[j].k)) j++
    p = a[j] && itemAt(a, j)
    if (p && p.sort !== "day" && !(p.sort === "num" && a[p.j] && !tailOk(a, p.j) && WEEK.indexOf(" " + a[p.j].k + " ") < 0 && !(/^[0-5]\d$/.test(a[p.j].k) && !a[p.j + 1])) && !(it.sort === "length" && p.sort === "length" && a[i].k === "and")) return true
  }
  return false
}

// The words before "remind me" or "wake me up" that are only a day or a time go behind it: "at 3 remind me to leave"
var WHENS = /^(at|on|in|by|next|this|the|noon|midnight|morning|afternoon|evening|night|half|quarter|past|to|an?|and|hours?|hrs?|minutes?|mins?|days?|weeks?|am|pm|a\.m\.?|p\.m\.?|o'clock|\d{1,2}([:\/]\d\d?)?(am|pm|st|nd|rd|th)?)$/
function kindFirst(a) {
  for (var i = 0; i < a.length && i < 10; i++) {
    var n = at(a, i, "wake me up") ? 3 : at(a, i, "remind me") ? 2 : i && at(a, i, "reminder") && a[i + 1] && /^(to|for|about)$/.test(a[i + 1].k) ? 1 : 0
    if (n && i) return a[i - 1].p && a[i - 1].p !== "," ? a : a.slice(i, i + n).concat(a.slice(0, i - 1), [copy(a[i - 1], "")], a.slice(i + n))
    if (n || a[i].q || !(WHENS.test(a[i].k) || has(NUM, a[i].k) || (DAYS + MONTH).indexOf(" " + a[i].k + " ") >= 0)) return a
  }
  return a
}

var NO_MEETING = /^(the|this|that|my|before|after|for|to|in|at|on|about|of|no|and|prep|prepare|call|move|cancel|remind|reminder|remember|leave|book|reschedule|skip|join|attend|miss|missed|email|send|print|bring|find|note|timer|alarm|wake|ask|tell|get|was|is|if|when|delete|check|confirm|start|end|run|lead|record|pay|reply|answer|text|first|last|next|event|calendar|buy|order|clean|review|finish|write|read)$|\d/
function kinds(a) {
  var i, j, v, p, n, value, T, rest, first
  // "an alarm, sorry, a timer for 35 minutes": the kind corrected
  for (i = 0; i < 4 && i + 2 < a.length; i++)
    if (/^(timer|alarm|reminder|event|meeting)$/.test(a[i].k) && !a[i].q && (p = MARKERS.filter(function (y) { return at(a, i + 1, y) }).sort(function (x, y) { return y.length - x.length })[0])) {
      j = i + 1 + p.split(" ").length
      if (a[j] && /^(a|an|the|make|it)$/.test(a[j].k)) j++
      if (a[j] && /^(timer|alarm|reminder|event|meeting)$/.test(a[j].k)) { a = a.slice(0, i).concat(a.slice(j)); if (i === 1 && /^(a|an|the)$/.test(a[0].k)) a = a.slice(1); break }
    }
  // "twenty past six, take the bread out", "quarter to nine alarm": a time first needs its "at"
  if (/^(half|quarter)$/.test(a[0].k) && a[1] && /^(past|to|after)$/.test(a[1].k) && a[2] && num(a, 2) || (num(a, 0) && /^(5|10|20|25)$/.test(String(num(a, 0).n)) && a[num(a, 0).j] && /^(past|to)$/.test(a[num(a, 0).j].k) && num(a, num(a, 0).j + 1)) && (function (z) { var e = num(a, z); return e && (!a[e.j] || a[e.j - 1].p || /^(am|pm|alarm|tomorrow|tonight|today|in)$/.test(a[e.j].k)) })(num(a, 0).j + 1)) a = [tok("at")].concat(a)
  if (at(a, 0, "a quarter past") || at(a, 0, "a quarter to")) a = [tok("at")].concat(a)
  // "9pm alarm, leave for class", "10pm bedtime alarm"
  if (/^at$|^\d{1,2}(:\d\d)?(am|pm)$|^\d{1,2}:\d\d$/.test(a[0].k) || (/^\d{1,2}$/.test(a[0].k) && a[1] && /^(am|pm|o'clock)$/.test(a[1].k)))
    for (i = 1; i < a.length && i < 9; i++) {
      if (a[i].q || (a[i].p && a[i].k !== "alarm")) break
      if (a[i].k !== "alarm") continue
      for (j = 0; j < i && (WHENS.test(a[j].k) || has(NUM, a[j].k) || DAYS.indexOf(" " + a[j].k + " ") >= 0); ) j++
      if (j && i - j <= 2 && !a.slice(j, i).some(function (x) { return NOT_NAME.test(x.k) })) a = [tok("alarm")].concat(a[0].k === "at" ? [] : [tok("at")], a.slice(0, j - 1), [copy(a[j - 1], ",")], a.slice(j, i), a.slice(i + 1))
      break
    }
  i = /^(add|create|make|put|set)$/.test(a[0].k) ? 1 : 0             // "set a reminder for 5 to call Example"
  if (a[i] && /^(a|an|the|my)$/.test(a[i].k)) i++
  if (a[i] && a[i].k === "reminder" && at(a, i + 1, "for") && a[i + 2] && !a[i + 2].q && (/^\d{1,2}(:\d\d)?$/.test(a[i + 2].k) || (num(a, i + 2) && num(a, i + 2).n <= 12)) && at(a, /^\d/.test(a[i + 2].k) ? i + 3 : num(a, i + 2).j, "to")) return made("remind me at", "").concat(a.slice(i + 2))
  if (at(a, 0, "alarm set for") || at(a, 0, "alarm set at")) a = [a[0]].concat(a.slice(2))
  // "ninety seconds on a timer for the eggs"
  T = lengthAny(a, 0)
  if (T && (at(a, T.j, "on a timer") || at(a, T.j, "on the timer") || at(a, T.j, "on my timer"))) return made("timer " + T.text, "").concat(a.slice(T.j + 3))
  // "a 2 hour event for the potluck Saturday at noon", "event 30 min check-in Thursday 10am": the length goes behind
  i = /^(add|create|make|put|set|schedule|book)$/.test(a[0].k) ? 1 : 0
  if (a[i] && /^(a|an)$/.test(a[i].k)) i++
  if (a[i] && /^(event|calendar)$/.test(a[i].k)) i++
  T = lengthAny(a, i)
  if (T && i && (a[i - 1].k === "event" || a[i - 1].k === "calendar") && a[T.j] && !/^(before|after|from|at|for)$/.test(a[T.j].k)) return [tok("event")].concat(a.slice(T.j, -1), [copy(a[a.length - 1], "")], made("for " + T.text, ""))
  if (T && a[T.j] && /^(event|meeting)$/.test(a[T.j].k) && a[T.j + 1]) return [tok("event")].concat(a[T.j].k === "meeting" ? [a[T.j]] : [], a.slice(a[T.j].k === "event" && a[T.j + 1].k === "for" && a[T.j + 2] ? T.j + 2 : T.j + 1, -1), [copy(a[a.length - 1], "")], made("for " + T.text, ""))
  if (/^(add|create|make|put|set)$/.test(a[0].k) && a[1] && /^(a|an|the)$/.test(a[1].k) && a[2] && a[2].k === "meeting" && a[3]) a = a.slice(2)
  if (/^(add|create|make|put|set)$/.test(a[0].k) && a[1] && /^(a|an)$/.test(a[1].k) && at(a, 2, "reminder to")) a = a.slice(2)
  n = a.length - 1
  if (n > 2 && a[n].k === "calendar" && !a[n].q && !/^(a|an|the|my|new|wall|on|in|to|this|that|desk|buy)$/.test(a[n - 1].k) && a.slice(0, n).some(function (x) { return !x.q && (DAYS + "noon ").indexOf(" " + x.k + " ") >= 0 || /^\d/.test(x.k) })) return [tok("event")].concat(a.slice(0, n - 1), [copy(a[n - 1], "")])
  for (i = 1; i + 4 < a.length; i++)                                 // "the kids have swim lessons, put them on the calendar at four on Wednesday"
    if (/^(put|add)$/.test(a[i].k) && /^(it|them|that|this)$/.test(a[i + 1].k) && /^(on|in|to)$/.test(a[i + 2].k) && /^(my|the)$/.test(a[i + 3].k) && a[i + 4].k === "calendar") { a = [tok("event")].concat(a.slice(0, i - 1), [copy(a[i - 1], "")], a.slice(i + 5)); return a }
  for (i = 2; i < a.length; i++)                                     // "ring the bell 5 o'clock"
    if (a[i].k === "o'clock" && (/^\d{1,2}$/.test(a[i - 1].k) || has(NUM, a[i - 1].k)) && !a[i - 1].q && !/^(at|by|for|until|till|to|from|before|after|the|around|about|like|no|and|or|alarm|up|me)$/.test((a[i - 2] || { k: "at" }).k) && DAYS.indexOf(" " + a[i - 2].k + " ") < 0 && (!a[i + 1] || endsTime(a, i + 1))) { a = a.slice(0, i - 1).concat([tok("at")], a.slice(i - 1)); break }
  var said = function (list) { for (var y = 0; y < list.length; y++) if (at(a, 0, list[y])) return list[y].split(" ").length; return 0 }
  if ((n = said(["take a note that", "take a note", "make a note that", "make a note", "write down that", "write down", "jot down that", "jot down", "new note"])) && a[n]) return [tok("note")].concat(a.slice(n))
  if (at(a, 0, "remind me that") && a[3]) a = a.slice(0, 2).concat(a.slice(3))
  if (at(a, 0, "add a reminder for me to") || at(a, 0, "set a reminder for me to")) a = a.slice(0, 3).concat(a.slice(5))
  v = said(["i need to remember to", "i have to remember to", "remember to", "don't forget to", "gotta", "i have to", "i need to", "i've got to", "i gotta", "i got to", "i must", "i should", "we have to", "we need to", "i want to", "make sure i", "make sure to"])
  if (v && a[v + 1] && /^(wake|get)$/.test(a[v].k) && a[v + 1].k === "up" && a[v + 2] && /^(at|by|before)$/.test(a[v + 2].k)) a = made("wake me up", "").concat(a.slice(v + 2))        // "I have to wake up at six"
  else if (v && a[v + 1] && !a[v].q && a.some(function (x, y) { return y > v && !x.q && (/^(\d.*|noon|midnight)$/.test(x.k) || DAYS.indexOf(" " + x.k + " ") >= 0 || (/^(at|by|in)$/.test(x.k) && a[y + 1] && (num(a, y + 1) || /^(half|quarter|an?)$/.test(a[y + 1].k)))) })) a = a.slice(v)
  for (i = 0; i + 2 < a.length && i < 4; i++)                        // "set an alarm so I wake up at six", "alarm to get up at six thirty"
    if (a[i].k === "alarm" && !a[i].q && (T = /^(so i (can )?|so that i (can )?|to )(wake me up|wake up|get up|wake me|get me up|be up)( at| by| for)? /.exec(join(a.slice(i + 1)).toLowerCase() + " "))) {
      a = a.slice(0, i + 1).concat([tok("at")], a.slice(i + 1 + T[0].trim().split(" ").length)); break }
  if (said(["book a meeting", "book the meeting", "set up a meeting", "set up the meeting", "arrange a meeting", "plan a meeting", "schedule a meeting"]) && a.length > 3) a = a.slice(a[0].k === "set" ? 3 : 2)
  for (i = 1; i + 1 < a.length; i++)                                 // "the cake is in the oven, ping me at twenty past four"
    if ((at(a, i, "ping me") || at(a, i, "nudge me")) && !a[i].q && (a[i - 1].p === "," || i + 2 === a.length)) a = a.slice(0, i).concat([tok("remind"), a[i + 1]], a.slice(i + 2))
  n = a.length - 2
  if (n > 1 && at(a, n, "remind me") && !a[n].q && a.slice(0, n).some(function (x, y) { return !x.q && (/^\d/.test(x.k) || DAYS.indexOf(" " + x.k + " ") >= 0 || (x.k === "at" && num(a, y + 1)) || /^(noon|half|quarter)$/.test(x.k)) }))
    a = a.slice(n).concat(a.slice(0, n - 1), [copy(a[n - 1], "")])   // "check the mail at quarter to four, remind me"
  n = a.length - 1
  if (n > 1 && /^(event|reminder)$/.test(a[n].k) && !(a[n].k === "event" && a.some(function (x) { return /^\d{1,2}(:\d\d)?(am|pm)?-\d/.test(x.k) })) && !a[n].q && !/^(a|an|the|my|this|that|main|big|next|last|first|to|for|of|send|about)$/.test(a[n - 1].k) && !/^(a|send|write|cancel|delete|note)$/.test(a[0].k)
    && a.slice(0, n).some(function (x, y) { return y && !x.q && (/^\d/.test(x.k) || (DAYS + "noon ").indexOf(" " + x.k + " ") >= 0) })) {       // "the dentist friday three to four event", "taxes friday, you know, reminder"
    j = n >= 3 && at(a, n - 2, "you know") ? n - 2 : n
    a = [tok(a[n].k)].concat(a.slice(0, j - 1), [copy(a[j - 1], "")])
  }
  for (i = 1; i < 4 && i + 1 < a.length; i++)                        // "staff meeting monday at 8"
    if (a[i].k === "meeting" && !a[i].q && !a[i].p && a.slice(0, i).every(function (x) { return !x.q && !x.p && !NO_MEETING.test(x.k) }) && a.slice(i + 1).some(function (x) { return !x.q && ((DAYS + MONTH + "noon ").indexOf(" " + x.k + " ") >= 0 || /^\d/.test(x.k) || x.k === "at") })) { a = [tok("event")].concat(a); break }
  a = kindFirst(a)
  for (i = 0; i < a.length; i++)                                     // "start a five minute countdown"
    if (a[i].k === "countdown" && !a[i].q && (!i || /^(a|an|the|my|set|start)$/.test(a[i - 1].k) || has(UNIT, a[i - 1].k)) && a.some(function (x) { return has(UNIT, x.k) })) {
      a = a.slice()
      a[i] = { t: "timer", k: "timer", q: false, p: a[i].p }
    }
  if ((at(a, 0, "wake up") || at(a, 0, "get up")) && a[2] && /^(at|by)$/.test(a[2].k)) a = made("wake me up", "").concat(a.slice(2))
  for (i = 1; i + 2 < a.length; i++)                                 // "dentist, remind me at 9"
    if (at(a, i, "remind me") && a[i + 2].k === "at" && a.length <= i + 8 && a.slice(i + 3).every(function (x) { return !x.q && (WHENS.test(x.k) || has(NUM, x.k) || DAYS.indexOf(" " + x.k + " ") >= 0) })) {
      a = a.slice(i, a.length - 1).concat([copy(a[a.length - 1], "")], a.slice(0, i - 1), [copy(a[i - 1], "")])
      break
    }
  if (/^(set|start)$/.test(a[0].k) && a[1] && /^(a|an|the|my)$/.test(a[1].k) && (rest = namedTimer(a.slice(2)))) return rest   // "set the oven timer for 45 min"
  if (at(a, 0, "get me up") && a[3] && /^(at|by|in|around|tomorrow)$/.test(a[3].k)) a = [tok("wake")].concat(a.slice(1))
  if (a[0].k === "schedule" && a.length > 2 && !/^(is|was|for|of|has|change|changes|and)$/.test(a[1].k)
    && a.some(function (x) { return DAYS.indexOf(" " + x.k + " ") >= 0 || x.k === "at" || MONTH.indexOf(" " + x.k + " ") >= 0 }))
    return [tok("event")].concat(a.slice(/^(a|an|the|my)$/.test(a[1].k) ? 2 : 1))
  for (i = 0; i < WANTS.length; i++)                                 // "I need an alarm at 6", "can I get a timer for 3 minutes"
    if (at(a, 0, WANTS[i]) && a[j = WANTS[i].split(" ").length] && /^(a|an|another)$/.test(a[j].k) && a[j + 1] && !a[j + 1].q && /^(timer|alarm|reminder)$/.test(a[j + 1].k)
      && a.some(function (x) { return /\d/.test(x.k) || has(NUM, x.k) || DAYS.indexOf(" " + x.k + " ") >= 0 })) { a = a.slice(j + 1); break }
  for (i = 1; i < 3 && i + 1 < a.length; i++)                        // "gym alarm 6am"
    if (a[i].k === "alarm" && !a[i].q && a.slice(0, i).every(function (x) { return !x.q && !x.p && !NOT_NAME.test(x.k) && !/^(smoke|fire|burglar|car|house|home|security|door|false|test|the|my|an?|set|start|new|check|fix|find|stop|cancel|turn|remind|note)$|\d/.test(x.k) })) {
      j = /^(at|for)$/.test(a[i + 1].k) ? i + 2 : i + 1
      if (a[j] && a.slice(j).every(function (x) { return !x.q && (/^\d/.test(x.k) || has(NUM, x.k) || /^(am|pm|noon|midnight|half|quarter|past|to|in|the|morning|tomorrow|tonight|today|o'clock)$/.test(x.k)) }))
        return [tok("alarm"), tok("at")].concat(a.slice(j, -1), [copy(a[a.length - 1], ",")], a.slice(0, i))
    }
  j = a[0].k === "new" ? 1 : /^(create|make|add|schedule|set)$/.test(a[0].k) && a[1] ? (/^(a|an|new)$/.test(a[1].k) ? (at(a, 2, "new") ? 3 : 2) : 1) : 0
  if (at(a, j, "all day")) j += 2
  if (at(a, j, "calendar")) j++
  if (j && a[j + 1] && !a[j].q && /^(event|entry)$/.test(a[j].k)) return [tok("event")].concat(a.slice(/^(called|named|for)$/.test(a[j + 1].k) && a[j + 2] ? j + 2 : j + 1))     // "new calendar event", "create an event", "all day event"
  T = a.some(function (x, y) { return y && !x.q && ((DAYS + MONTH + "noon ").indexOf(" " + x.k + " ") >= 0 || /^\d/.test(x.k) || x.k === "at") })
  if (T && a[0].k === "calendar" && a[2] && !a[0].q && !/^(is|app|invite|link|page|for|event|entry)$/.test(a[1].k)) return [tok("event")].concat(a.slice(1))
  if (T && (at(a, 0, "on my calendar") || at(a, 0, "in my calendar") || at(a, 0, "on the calendar")) && a[4]) return [tok("event")].concat(a.slice(/^(put|add)$/.test(a[3].k) ? 4 : 3))
  if (T && !/^(what|what's|whats|is|check|look|show|see|open|find|ask|share|send|note|remind|reminder|timer|alarm|the|print|sync|fix|clear|delete|cancel|move|buy|hang)$/.test(a[0].k))
    for (i = 1; i + 2 < a.length; i++)                               // "dentist appointment on the calendar wed 3 pm", "block off three to five on the calendar today"
      if (/^(on|in|to|onto|into)$/.test(a[i].k) && /^(my|the)$/.test(a[i + 1].k) && a[i + 2].k === "calendar" && !a[i].q && !(i > 1 && /^(that|it|this)$/.test(a[i - 1].k))) {
        rest = a.slice(0, i).concat(a.slice(i + 3))
        if (i + 3 === a.length) rest[i - 1] = copy(rest[i - 1], "")
        n = at(rest, 0, "block off") || at(rest, 0, "block out") ? 2 : /^(put|add|book|schedule|block|event|meeting)$/.test(rest[0].k) && rest.length > 2 ? (rest[0].k === "meeting" ? 0 : 1) : 0
        if (n && rest[n] && /^(a|an|the|my)$/.test(rest[n].k) && rest.length > n + 1) n++
        return [tok("event")].concat(rest.slice(n))
      }
  n = a.length - 6
  if (T && n > 1 && /^(put|add)$/.test(a[n].k) && /^(that|it|this)$/.test(a[n + 1].k) && /^(on|in|to)$/.test(a[n + 2].k) && /^(my|the)$/.test(a[n + 3].k) && a[n + 4].k === "calendar") n = n
  else if (T && a.length > 6 && /^(put|add) (that|it|this) (on|in|to) (my|the) calendar$/.test(a.slice(-5).map(function (x) { return x.k }).join(" "))) n = a.length - 5
  else n = 0
  if (n) return [tok("event")].concat(a.slice(0, n - 1), [copy(a[n - 1], "")])                                          // "lunch with Example at one, put that on my calendar"
  if (a[0].k === "calendar" && a[2] && !a[0].q && (/^\d/.test(a[1].k) || (DAYS + MONTH).indexOf(" " + a[1].k + " ") >= 0)) return [tok("event")].concat(a.slice(1))
  if (/^(put|add)$/.test(a[0].k) && a[1] && /^(on|to|in|into)$/.test(a[1].k) && a[j = a[2] && /^(my|the)$/.test(a[2].k) ? 3 : 2] && a[j].k === "calendar" && a[j + 1])
    return [tok("event")].concat(a.slice(j + 1))                     // "add to my calendar workshop friday at three"
  if (a[0].k === "timer") for (i = 2; i + 1 < a.length; i++) if (a[i].k === "like" && !a[i].q && (num(a, i + 1) || /^\d/.test(a[i + 1].k) || at(a, i + 1, "half an hour"))) { a.splice(i, 1); break }
  if (at(a, 0, "timer for") && a[2] && !/^\d|^(in|at|on|to|by)$/.test(a[2].k) && !num(a, 2) && !lengthAt(a, 2))                                               // "timer for the rice 18 minutes"
    for (i = 3; i < a.length - 1 && i < 8; i++)
      if ((T = lengthAt(a, i) || (/^\d{1,3}$/.test(a[i].k) && has(UNIT, a[i + 1].k) ? { text: a[i].t + " " + a[i + 1].t, j: i + 2 } : null)) && T.j === a.length) { a = made("timer " + T.text, "").concat(a.slice(2, i - 1), [copy(a[i - 1], "")]); break }
  if (/^(a|an|the)$/.test(a[0].k) && a[1] && /^(timer|alarm|reminder)$/.test(a[1].k) && a[1].p === "," && a[2]) a = a.slice(1)      // "a timer, the eggs, four and a half minutes"
  if (a[0].k === "timer" && a[0].p === ",") {
    for (i = 1; i < a.length - 1 && i < 6; i++)
      if ((T = lengthAt(a, i) || (/^\d{1,3}$/.test(a[i].k) && has(UNIT, a[i + 1].k) ? { text: a[i].t + " " + a[i + 1].t, j: i + 2 } : null)) && T.j === a.length) { a = made("timer " + T.text, "").concat(i > 1 ? a.slice(1, i - 1).concat([copy(a[i - 1], "")]) : []); break }
  }
  if (/^(timer|alarm)$/.test(a[0].k) && a[1] && a[1].k === "that" && a[2] && ((at(a, 2, "goes off") && (n = 4)) || (/^(rings|ends|lasts|runs)$/.test(a[2].k) && (n = 3))) && a[n]) a = a.slice(0, 1).concat(a.slice(a[0].k === "timer" && a[n].k === "in" ? n + 1 : n))      // "timer that goes off in 15 minutes"
  if (/^(put|set|start)$/.test(a[0].k) && (T = lengthAt(a, 1) || (/^\d{1,3}$/.test((a[1] || {}).k) && a[2] && has(UNIT, a[2].k) ? { text: a[1].t + " " + a[2].t, j: 3 } : null)) && (at(a, T.j, "on the timer") || at(a, T.j, "on a timer")))
    return made("timer " + T.text, "").concat(a.slice(T.j + 3))      // "put ten minutes on the timer"
  n = said(["time me for", "time", "start counting down from", "count down from", "count down"])
  if (n && a[n] && (T = lengthAt(a, n) || (/^\d{1,3}$/.test(a[n].k) && a[n + 1] && has(UNIT, a[n + 1].k) ? { text: a[n].t + " " + a[n + 1].t, j: n + 2 } : null)) && (!a[T.j] || a[T.j].k === "for")) return made("timer " + T.text, "").concat(a.slice(T.j))
  if (/^(new|quick|another)$/.test(a[0].k) && a[1] && /^(timer|alarm|reminder|note)$/.test(a[1].k) && a[2] && !a[0].q && !a[0].p) a = a.slice(1)       // "new timer five minutes"
  if (a[0].k === "timer") for (i = 1; i < 3 && a[i]; i++)            // "timer for twenty no thirty minutes"
    if ((n = num(a, i)) && (p = MARKERS.filter(function (y) { return at(a, n.j, y) })[0]) && (T = lengthAt(a, n.j + p.split(" ").length)) && has(UNIT, (words(T.text)[1] || { k: "" }).k)) { a = a.slice(0, n.j).concat(made(words(T.text)[1].t, a[n.j - 1].p), a.slice(n.j)); break }
  first = lengthTimer(a) || namedTimer(a)
  if (first) return first
  for (i = 0; i < STARTS.length; i++)
    if (at(a, 0, STARTS[i][0])) { n = STARTS[i][0].split(" ").length; return made(STARTS[i][1], a[n - 1].p).concat(a.slice(n)) }
  if (/^(set|start|put|do|make|create|add)$/.test(a[0].k)) {        // "set an alarm for seven": the kind word first
    i = a[1] && a[1].k === "me" ? 2 : 1
    if (a[i] && /^(a|an|the|my|another)$/.test(a[i].k)) i++
    if (a[i] && !a[i].q && /^(timer|alarm|reminder)$/.test(a[i].k)) {
      a = a.slice(i)
      return a
    }
  }
  if (a[0].k === "add" && a.length > 4 && at(a, a.length - 3, "to my reminders") && !a[1].q) return made("remind me to", "").concat(a.slice(/^(a|an)$/.test(a[1].k) ? 2 : 1, -4), [copy(a[a.length - 4], "")])
  if (at(a, 0, "put"))                                               // "put the gym on Thursday at 6:30"
    for (j = 2; j + 1 < a.length && j < 8; j++)
      if (a[j].k === "on" && !a[j].q && DAYS.indexOf(" " + a[j + 1].k + " ") >= 0 && a.some(function (x, i) { return i > j + 1 && (/^(\d|noon$)/.test(x.k) || has(NUM, x.k)) }))
        return [tok("event")].concat(a.slice(/^(a|an|the|my)$/.test(a[1].k) ? 2 : 1))
  if (at(a, 0, "put") || at(a, 0, "add"))
    for (j = 2; j + 2 < a.length; j++)
      if (/^(on|to)$/.test(a[j].k) && a[j + 1].k === "calendar") return [tok("event")].concat(a.slice(1, j), a.slice(j + 2))   // "add workshop to calendar friday 3pm"
      else if (/^(on|to|in|into)$/.test(a[j].k) && /^(my|the)$/.test(a[j + 1].k) && a[j + 2].k === "calendar")
        return [tok("event")].concat(a.slice(j > 2 && /^(a|an|the|my)$/.test(a[1].k) ? 2 : 1, j), a.slice(j + 3))
  for (i = 1; i < a.length; i++) {
    if (/^(set|start|put|do)$/.test(a[i].k)) { v = i + 1; if (a[v] && /^(a|an|the|my)$/.test(a[v].k)) v++ }
    else if (/^(a|an)$/.test(a[i].k) && !(i === 1 && /^(set|start|put|do)$/.test(a[0].k))) v = i + 1   // at the start, not moved
    else continue
    if (!a[v] || !/^(timer|alarm)$/.test(a[v].k)) continue
    p = v + 1
    if (a[p] && /^(for|at)$/.test(a[p].k)) p++
    if (!a[p]) continue
    T = /^\d{1,2}(:\d\d)?$/.test(a[p].k) ? { text: a[p].t, j: p + 1 } : null
    if (a[v].k === "timer") value = lengthAt(a, p) || (T && a[T.j] && has(UNIT, a[T.j].k) ? { text: T.text + " " + a[T.j].t, j: T.j + 1 } : null)
    else value = T || (num(a, p) ? { text: String(num(a, p).n), j: num(a, p).j } : null)
    if (!value) continue
    if (a[v].k === "alarm" && a[value.j] && /^(am|pm)$/.test(a[value.j].k)) value = { text: value.text + " " + a[value.j].t, j: value.j + 1 }
    rest = a.slice(0, i)
    if (rest.length) rest[rest.length - 1] = copy(rest[rest.length - 1], "")
    return made(a[v].k === "timer" ? "timer" : "alarm at", "").concat(made(value.text, ""), rest, a.slice(value.j))
  }
  return a
}

// Fillers (2.3): out of the start, and out of the end with the comma before them; `went` says whether any went.
function fillers(a) {
  var went = false, again = true, i, n, s
  while (again && a.length > 1) {
    again = false
    for (i = 0; i < FILLERS.length && !again; i++)
      if (a.length > (n = FILLERS[i].split(" ").length) && at(a, 0, FILLERS[i])) { a = a.slice(n); again = went = true }
    for (i = 0; i < END_FILLERS.length && !again; i++)
      if ((s = a.length - (n = END_FILLERS[i].split(" ").length)) > 0 && at(a, s, END_FILLERS[i])) {
        a = a.slice(0, s)
        a[s - 1] = copy(a[s - 1], "")
        again = went = true
      }
  }
  return { a: a, went: went }
}

// Titles (2.5): a leading for, about, it's or called of what is left goes
function titles(a) {
  var kind = a[0].k, i = 1, it, j
  if (!/^(remind|wake|reminder|timer|alarm|event|meeting|note)$/.test(kind)) return a
  if (kind === "remind" || kind === "wake") i = a[1] && a[1].k === "me" ? (a[2] && a[2].k === "up" ? 3 : 2) : 1
  it = itemAt(a, i) || (at(a, i, "for") && itemAt(a, i + 1))
  j = it ? it.j : i
  while (it && kind === "timer" && (it = itemAt(a, j) || (at(a, j, "and") && (it = itemAt(a, j + 1)) && it.sort === "length" ? it : null))) j = it.j     // "1 minute 30 sec"
  if (kind === "timer" && at(a, j, "and a half")) j += 3
  if (kind === "timer" && at(a, j, "on for")) a.splice(j, 1)
  if (kind === "timer" && j > i && has(UNIT, a[j - 1].k) && at(a, j, "of") && a[j + 1]) a.splice(j, 1)      // "timer 5 minutes of planking"
  if (kind === "timer" && j === i && a[i + 1]) {                      // "2.5 minutes"
    if (/^\d+\.\d$/.test(a[i].k) && has(UNIT, a[i + 1].k)) j = i + 2
    else if (a[i].k === "for" && a[i + 2] && /^\d+\.\d$/.test(a[i + 1].k) && has(UNIT, a[i + 2].k)) j = i + 3
  }
  for (var c = j; c > 0 && c + 1 < a.length && /^(alarm|timer|event)$/.test(kind); c++) {
    if (/^(called|named|labeled)$/.test(a[c].k) && !a[c].q) { a.splice(c, 1); break }     // "alarm at 7 tomorrow morning called run"
    if (a[c].q || !(WHENS.test(a[c].k) || (DAYS + MONTH).indexOf(" " + a[c].k + " ") >= 0)) break
  }
  if (a[j] && !a[j].q && a[j + 1] && /^(please|pls)$/.test(a[j].k)) a.splice(j, 1)      // "timer 2 hours please, slow cooker"
  if (a[j] && !a[j].q && a[j + 1] && /^(for|about|it's|called)$/.test(a[j].k)) a.splice(j, 1)
  return a
}

// A weekday beside its own date, "Tuesday Jan 5", is said twice: the date stays. When they do not agree both stay, and
// the card asks. "in the morning" of a reminder is tomorrow's (before 5 at night: this one's). `now` as Add.js has it.
function twice(a, now) {
  var i, j, m, y, d, x
  for (i = 1; i + 1 < a.length; i++)                                 // "dry cleaning, 5 tomorrow"
    if (/^\d{1,2}(:\d\d)?$/.test(a[i].k) && !a[i].q && +a[i].k.split(":")[0] < 24 && a[i - 1].p === "," && !a[i].p && DAYS.indexOf(" " + a[i + 1].k + " ") >= 0) { a.splice(i, 0, tok("at")); i++ }
  if (a[0].k === "timer") {                                          // "2 hours, 120 minutes": the same said twice
    x = lengthAny(a, at(a, 1, "for") ? 2 : 1)
    y = x && a[x.j - 1].p === "," && lengthAny(a, x.j)
    if (y && !a[y.j] && parseFloat(x.text) * UNIT[a[x.j - 1].k] === parseFloat(y.text) * UNIT[a[y.j - 1].k]) { a.splice(x.j); a[x.j - 1] = copy(a[x.j - 1], "") }
  }
  for (i = 0; i + 3 < a.length; i++) {                               // "a week from Friday", "two weeks from tomorrow"
    d = /^(a|one)$/.test(a[i].k) ? 1 : /^\d$/.test(a[i].k) ? +a[i].k : num(a, i) ? num(a, i).n : 0
    if (!d || a[i].q || !/^weeks?$/.test(a[i + 1].k) || a[i + 2].k !== "from") continue
    x = WEEK3.indexOf(a[i + 3].k.slice(0, 3))
    j = a[i + 3].k === "today" ? 0 : a[i + 3].k === "tomorrow" ? 1 : WEEK.indexOf(" " + a[i + 3].k + " ") < 0 ? -1
      : (x - new Date(Date.UTC(now.year, now.month - 1, now.day)).getUTCDay() + 6) % 7 + 1
    if (j >= 0) Array.prototype.splice.apply(a, [i, 4].concat(made("in " + (d * 7 + j) + " days", a[i + 3].p)))
  }
  for (i = 0; i + 1 < a.length; i++) {
    x = WEEK.trim().split(" ").indexOf(a[i].k)
    if (x < 0 || a[i].q || !/^,?$/.test(a[i].p)) continue
    j = i + 1
    y = now.year
    if (MONTH.indexOf(" " + a[j].k + " ") >= 0 && a[j + 1] && (d = /^(\d{1,2})(st|nd|rd|th)?$/.exec(a[j + 1].k))) m = month3(a[j].k)
    else if ((d = /^(\d{1,2})(st|nd|rd|th)?$/.exec(a[j].k)) && a[j + 1] && MONTH.indexOf(" " + a[j + 1].k + " ") >= 0) m = month3(a[j + 1].k)
    else if ((d = /^(\d{1,2})\/(\d{1,2})$/.exec(a[j].k))) { m = +d[1] - 1; d = [0, d[2]] }
    else if (a[j].k === "the" && a[j + 1] && (d = /^(\d{1,2})(st|nd|rd|th)$/.exec(a[j + 1].k))) m = +d[1] < now.day ? now.month % 12 : now.month - 1
    else continue
    if (m < now.month - 1 || (m === now.month - 1 && +d[1] < now.day)) y++
    if (WEEK3[new Date(Date.UTC(y, m, +d[1])).getUTCDay()] === a[i].k.slice(0, 3)) a.splice(i, 1)
  }
  for (i = 0; i < a.length; i++)
    if (at(a, i, "first thing in the morning") && !a.some(function (x) { return DAYS.indexOf(" " + x.k + " ") >= 0 }))
      Array.prototype.splice.apply(a, [i, 5].concat(made(now.hour < 5 ? "this morning" : "tomorrow morning", a[i + 4].p)))
  for (i = 1; i < a.length && now.hour < 18; i++)                    // "remind me in the evening to stretch"
    if (/^(remind|reminder|wake)$/.test(a[0].k) && at(a, i, "in the evening") && !a.some(function (x) { return /\d/.test(x.k) || (DAYS + "noon midnight ").indexOf(" " + x.k + " ") >= 0 })) a.splice(i, 2, tok("this"))
  if (!/^(remind|reminder)$/.test(a[0].k) || a.some(function (x) { return /\d/.test(x.k) || (DAYS + "noon midnight ").indexOf(" " + x.k + " ") >= 0 })) return
  for (i = 1; i < a.length; i++)
    if (at(a, i, "in the morning")) {
      Array.prototype.splice.apply(a, [i, j = 3].concat(made(now.hour < 5 ? "this morning" : "tomorrow morning", a[i + j - 1].p)))
      return
    }
}
// "remind me next week to ...", "dentist next week at 5", "... when I get home": a time was meant that nobody here can tell
function vague(a) {
  function day(x) { return !x.q && ((DAYS + MONTH).indexOf(" " + x.k + " ") >= 0 || /^\d{1,2}(st|nd|rd|th|[\/-]\d.*)$/.test(x.k)) }
  var i = at(a, 0, "remind me") ? 2 : 0, w = a[i] ? a[i].k + " " + (a[i + 1] ? a[i + 1].k : "") : "", x
  for (x = 0; x + 2 < a.length; x++)                                 // "in a few minutes", "in a bit"
    if (a[x].k === "in" && !a[x].q && /^(a|some)$/.test(a[x + 1].k) && (/^(bit|while|moment|sec|few|little)$/.test(a[x + 2].k) || (a[x + 1].k === "some" && a[x + 2].k === "time")) && (i || x + 3 >= a.length || /^(minutes?|hours?|days?|weeks?|while|bit)$/.test(a[x + 3].k)) && !(a[x + 2].k === "few" && !a[x + 3])) return !a.some(function (y) { return !y.q && /^\d/.test(y.k) })
  for (x = 0; x + 2 < a.length; x++)                                 // "the first Monday of the month"
    if (/^(first|second|third|fourth|last)$/.test(a[x].k) && !a[x].q && WEEK.indexOf(" " + a[x + 1].k + " ") >= 0 && /^(of|in)$/.test(a[x + 2].k) || (WEEK.indexOf(" " + a[x].k + " ") >= 0 && at(a, x + 1, "after next"))) return true
  if (a.some(day)) return false
  x = a.length - 2                                                   // "remind me to ring mum at lunch"
  if (i && x > 1 && a[x].k === "at" && !a[x].q && /^(lunch|lunchtime|dinner|dinnertime|breakfast|teatime|recess)$/.test(a[x + 1].k) && !a.some(function (y) { return !y.q && /\d|^(noon|midnight)$/.test(y.k) })) return true
  for (x = 0; x + 1 < a.length; x++)                                 // a week with a clock time beside it, but no day
    if (/^(next|this)$/.test(a[x].k) && !a[x].q && !a[x + 1].q && /^(week|weekend|month|year)$/.test(a[x + 1].k)
      && ((a[x + 2] && a[x + 2].k === "at" && a[x + 3] && /^(\d|noon|midnight)/.test(a[x + 3].k)) || (x && /^(\d{1,2}(:\d\d)?(am|pm)?|am|pm|noon)$/.test(a[x - 1].k)))) return true
  return !!i && !!a[i] && !a[i].q && /^(later|soon|sometime)( |$)|^(when|once|if|before|after|during|whenever) |^(next|this) (week|weekend|month|year)$|^at (lunch|dinner|breakfast|work|home|school)$|^in the$|^the (day|week) (after|before)( |$)/.test(w + (/^the (day|week)$/.test(w) && a[i + 2] ? " " + a[i + 2].k : "") + (w === "in the" && !(a[i + 2] && /^(afternoon|evening|morning|night)$/.test(a[i + 2].k)) ? " x" : ""))
    && !a.some(function (y) { return !y.q && /\d|^(noon|midnight)$/.test(y.k) })
}
var WEEK3 = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]
function month3(k) { return ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].indexOf(k.slice(0, 3)) }

// Feasts with a date of their own. "New Year's Eve party at 9 pm" is on that day; "Christmas party at 6" need not be, so
// the card asks. A line without a time stays what it is ("Christmas party ideas"). Returns true when it has to be asked.
var FEASTS = [["new year's eve", 12, 31], ["new years eve", 12, 31], ["new year's day", 1, 1], ["new years day", 1, 1], ["christmas eve", 12, 24], ["christmas day", 12, 25],
  ["christmas", 12, 25], ["halloween", 10, 31], ["valentine's day", 2, 14], ["valentines day", 2, 14], ["thanksgiving", 11, 0], ["independence day", 7, 4]]
function fourth(y) { return 22 + (11 - new Date(Date.UTC(y, 10, 1)).getUTCDay()) % 7 }              // the fourth Thursday of November
function feasts(a, now) {
  function dated(x) { return !x.q && ((DAYS + MONTH).indexOf(" " + x.k + " ") >= 0 || /^\d{1,2}(st|nd|rd|th|[\/-]\d.*)$/.test(x.k)) }
  function timed(x, i) { return !x.q && (/^(\d{1,2}:\d\d|\d{1,2}(am|pm)|noon|midnight)/.test(x.k) || (/^\d{1,2}$/.test(x.k) && i && a[i - 1].k === "at")) }
  if (a.some(dated)) return false
  var kind = /^(remind|reminder|event|meeting|alarm)$/.test(a[0].k), i, x, n, d, sure
  for (i = 0; i < a.length; i++) for (x = 0; x < FEASTS.length; x++) {
    if (!at(a, i, FEASTS[x][0])) continue
    n = i + FEASTS[x][0].split(" ").length
    sure = i && /^(on|by|before|until|till)$/.test(a[i - 1].k)
    if (!sure && !kind && !a.some(timed)) return false
    if (!sure && x > 5 && !(a[n] && /^(dinner|morning|brunch|lunch|breakfast)$/.test(a[n].k))) return a.some(timed)
    d = FEASTS[x][2] || fourth(now.year)
    if (!FEASTS[x][2] && (now.month === 12 || (now.month === 11 && now.day > d))) d = fourth(now.year + 1)
    var date = made(["jan", "feb", "", "", "", "", "jul", "", "", "oct", "nov", "dec"][FEASTS[x][1] - 1] + " " + d, a[n - 1].p)
    if (sure && kind) Array.prototype.splice.apply(a, [i, n - i].concat(date))                    // "remind me on Christmas to call"
    else if (sure) { a.splice(i - 1, 1); Array.prototype.splice.apply(a, [n - 1, 0, tok("on")].concat(date)) }
    else { a[n - 1] = copy(a[n - 1], ""); Array.prototype.splice.apply(a, [n, 0, tok("on")].concat(date)) }
    return false
  }
  return false
}

// "in like twenty minutes", "for like ten minutes", "at like five": the word that says nothing
function lengthAny(a, i) { return a[i] && !a[i].q ? lengthAt(a, i) || (/^\d{1,3}$/.test(a[i].k) && a[i + 1] && !a[i + 1].q && has(UNIT, a[i + 1].k) ? { text: a[i].t + " " + a[i + 1].t, j: i + 2 } : null) : null }
function likes(a) {
  var n, s
  for (var e = 1; e + 1 < a.length; e++) {                           // "at 11 in the morning lasting until 1", "ends at 4"
    if (/^(lasting|going|running|ending|ends)$/.test(a[e].k) && !a[e].q && /^(until|till|to|at|by)$/.test(a[e + 1].k) && a[e + 2] && (num(a, e + 2) || /^(\d|noon|midnight|half|quarter)/.test(a[e + 2].k))) a.splice(e, 2, tok("until"))
    else if (a[e].k === "lasting" && !a[e].q && lengthAny(a, e + 1)) a[e] = tok("for")
    if (a[e].k === "," || !a[e]) break
  }
  for (e = 1; e + 3 < a.length; e++)                                 // "at 11 in the morning until 1"
    if (/^(\d{1,2}(:\d\d)?)$/.test(a[e].k) || (has(NUM, a[e].k) && NUM[a[e].k] <= 12)) if (at(a, e + 1, "in the morning") && a[e + 4] && /^(until|till|to|for)$/.test(a[e + 4].k)) a.splice(e + 1, 3, tok("am"))
  if (a[0].k === "event" && a[2] && num(a, 1) && a[n = num(a, 1).j] && /^(to|till|until)$/.test(a[n].k) && num(a, n + 1)) a.splice(1, 0, tok("from"))        // "block off three to five"
  for (e = 1; e < a.length; e++)                                     // "team sync tomorrow 9, half hour"
    if (a[e - 1].p === "," && !a[e].q && a[0].k !== "timer" && (s = lengthAny(a, e)) && s.j === a.length && a.slice(0, e).some(function (x) { return !x.q && /^\d/.test(x.k) })) { a[e - 1] = copy(a[e - 1], ""); a.splice(e, 0, tok("for")); break }
  for (s = 1; s < a.length; s++) {                                   // "bake sale sat 10-2": Add takes a bare "sat" or "sun" for a word
    if (/^(sat|sun)$/.test(a[s].k) && !a[s].q && !/^(the|in|of|full|we|he|she|they|i|who|it|and|a)$/.test(a[s - 1].k)
      && (a[s + 1] ? !a[s].p && (/^\d/.test(a[s + 1].k) || /^(at|from|noon|morning|afternoon|evening|night)$/.test(a[s + 1].k)) : /^(remind|reminder|event|meeting|on|this|next|by)$/.test(a[0].k) || /^(on|this|next|by)$/.test(a[s - 1].k))) a[s] = tok(a[s].k === "sat" ? "saturday" : "sunday", a[s].p)
    if (a[s].k === "wed" && !a[s].q && !a[s + 1] && s > 1 && !/^(to|be|newly|will|and|just|get|getting|they)$/.test(a[s - 1].k)) a[s] = tok("wednesday", a[s].p)
    if (/^(sat|sun)$/.test(a[s].k) && !a[s].q && !a[s + 1] && s > 1 && /^(return|water|call|pay|buy|pick|take|clean|wash|mow|go|get|bring|send|mail|drop|order|fix|finish|text|email|visit|meet|feed|rent|move|pack|paint)$/.test(a[0].k) && !/^(the|in|of|a)$/.test(a[s - 1].k)) a[s] = tok(a[s].k === "sat" ? "saturday" : "sunday", a[s].p)
    if (/^\d{1,2}h$/.test(a[s].k) && !a[s].q && !a[s + 1] && a[0].k !== "timer") Array.prototype.splice.apply(a, [s, 1].concat(made(a[s].k.slice(0, -1) + " hours", a[s].p)))      // "meeting budget 3pm 1h"
  }
  for (var i = 1; i + 1 < a.length; i++)
    if (a[i].k === "like" && !a[i].q && /^(in|for|at|around|about|till|until|from|by|tomorrow|today|tonight)$/.test(a[i - 1].k) && (num(a, i + 1) || /^(\d|an?$|half$|quarter$|noon$)/.test(a[i + 1].k))) a.splice(i, 1)
  for (i = 1; i < a.length; i++)                                     // "fri 4p", "at 9a"
    if (/^\d{1,2}(:\d\d)?[ap]$/.test(a[i].k) && !a[i].q && (/^(at|by|from|to|till|until)$/.test(a[i - 1].k) || DAYS.indexOf(" " + a[i - 1].k + " ") >= 0)) a[i] = tok(a[i].t + "m", a[i].p)
  for (i = 1; i + 1 < a.length; i++) {                               // "in about 20 minutes", "at around five", "meeting around 3"
    if (!/^(around|about|roughly)$/.test(a[i].k) || a[i].q) continue
    var n = num(a, i + 1), j = n ? n.j : i + 2, b = a[i - 1].k
    if (/^(in|for)$/.test(b) && (a[j] && has(UNIT, a[j].k) || at(a, i + 1, "an hour") || at(a, i + 1, "half an hour"))) a.splice(i, 1)
    else if (b === "at" && (n || /^(\d|noon$|midnight$|half$|quarter$)/.test(a[i + 1].k))) a.splice(i, 1)
    else if (a[i].k === "around" && !/^(in|for|at|the)$/.test(b) && (/^(half|quarter)$/.test(a[i + 1].k) || at(a, i + 2, "past") || (n && at(a, n.j, "to")))) a[i] = tok("at")
    else if (a[i].k === "around" && !/^(in|for|at|the)$/.test(b) && (n || /^(\d{1,2}(:\d\d)?(am|pm)?|noon|midnight)$/.test(a[i + 1].k)) && endsTime(a, j + (a[j] && /^(am|pm|a\.m\.?|p\.m\.?)$/.test(a[j].k) ? 1 : 0))) a[i] = tok("at")
  }
}

// "event dentist for Tuesday at 3." is "event dentist Tuesday at 3": the word before the day, and the full stop dictation sets
function tidied(a) {
  var last
  for (var x = a.length - 1; x > 0; x--)                             // "7 am sharp", "at 5 on the dot"
    if (!a[x].q && (a[x].k === "sharp" || at(a, x, "on the dot")) && /^(\d{1,2}(:\d\d)?(am|pm)?|am|pm|a\.m|p\.m|noon|midnight|o'clock)$/.test(a[x - 1].k)) a.splice(x, a[x].k === "sharp" ? 1 : 3)
  if (a.length > 3 && at(a, a.length - 2, "all day") && a.some(function (y) { return !y.q && (DAYS + MONTH).indexOf(" " + y.k + " ") >= 0 }) && !a.some(function (y) { return /:|^\d+(am|pm)$|^at$/.test(y.k) })) a.splice(a.length - 2, 2)   // "offsite Friday all day"
  if (!/^(what|when|where|who|why|how|which|is|if|remind|note)$/.test(a[0].k))
    for (x = 1; x + 1 < a.length; x++)                               // "the flight is at noon on Thursday"
      if (/^(is|are)$/.test(a[x].k) && !a[x].q && !a[x].p && (/^(at|on)$/.test(a[x + 1].k) && a[x + 2] && (/^(\d|noon$|midnight$)/.test(a[x + 2].k) || dateAt(a, x + 2) || DAYS.indexOf(" " + a[x + 2].k + " ") >= 0)
        || dateAt(a, x + 1) || DAYS.indexOf(" " + a[x + 1].k + " ") >= 0)) { a.splice(x, 1); break }
  for (x = 1; x + 1 < a.length; x++) if (/^(noon|midnight)$/.test(a[x].k) && a[x + 1].k === "time" && !a[x].p) a.splice(x + 1, 1)
  if (/^(the|my|our)$/.test(a[0].k) && a[2] && /[a-z]'s$/.test(a[1].k) && /^(at|on)$/.test(a[2].k) && !a[1].q) a[1] = tok(a[1].t.slice(0, -2), a[1].p)      // "the meeting's at four"
  last = a[a.length - 1]
  for (var i = 1; i + 1 < a.length; i++)
    if (a[i].k === "for" && !a[i].q && !a[i].p && !a[i + 1].q
      && (DAYS.indexOf(" " + a[i + 1].k + " ") >= 0 || dateAt(a, i + 1))) a.splice(i, 1)
  for (x = 2; x + 2 < a.length; x++) if (at(a, x, "of the month") && !a[x].q && /^\d{1,2}(st|nd|rd|th)$/.test(a[x - 1].k)) { a.splice(x, 3); break }      // "the 1st of the month"
  for (x = 1; x + 1 < a.length; x++) if (at(a, x, "or so") && !a[x].q && /^(\d{1,2}(:\d\d)?|am|pm|noon)$/.test(a[x - 1].k) && (!a[x + 2] || DAYS.indexOf(" " + a[x + 2].k + " ") >= 0)) { a.splice(x, 2); break }        // "10 or so"
  last = a[a.length - 1]
  if (last.p === "." && last.k.length > 2 && !/\./.test(last.k) && !/^(etc|inc|ltd|approx)$/.test(last.k)) a[a.length - 1] = copy(last, "")
  return a
}

function kindNamed(a) { return a.length > 0 && (/^(remind|reminder|wake|timer|alarm|event|meeting|note)$/.test(a[0].k) || /^(timer|alarm|reminder|event|meeting|note)$/.test(a[a.length - 1].k)) }

// A note asked for in other words: "um, note Example takes oat milk", "write down that Omar owes me twenty". What follows is kept as typed.
var NOTED = /^(?:(?:um|uh|ok|okay|so|hey|well|please|just|can you|could you|i want to|i'd like to)[, ]+)*(?:(?:make|take|add|write|new)(?: me)?(?: a| another)? note(?: to self)?(?: that| of| saying)?|note to self|note(?: down)?(?: that)?|write (?:this |that )?down(?: that)?|jot (?:this |that )?down(?: that)?|take this down)(?:[:,] ?| )(?=.)/i
// "read pages 3 to 5 by Friday": numbers that count something are no time; in quotes Add.js leaves them in the title
var COUNTS = /(^| )((?:pages?|chapters?|grades?|rooms?|steps?|levels?|lanes?|rows?|seats?|questions?|items?|units?|lessons?|ages?) \d{1,3} ?(?:to|through|thru|-) ?\d{1,3})(?= |$|[.,])/i
function plain(text, now) {
  var r = plainOf(text, now)
  if (!r.stop && !r.note && !r.keep && !/["\u201c\u201d\u201e\u00ab\u00bb]/.test(r.text) && COUNTS.test(r.text) && r.text.length < 600) r.text = r.text.replace(COUNTS, '$1"$2"')
  return r
}
// "à 5h", "at 17h30" and "meet Example 17h" are times; "nap 2h" and "in 17h" are lengths
var HOUR_H = /(^| )(?:(at|by|from|until|till|\u00e0) (\d|1\d|2[0-3])|(?!(?:in|for|next|within|of|every|after) )(\S+ )(1[3-9]|2[0-3]))h([0-5]\d)?(?=$|[ ,.!?])/gi
function clockOfH(all, gap, link, a, word, b, mins) { return gap + (link ? (link === "\u00e0" ? "at" : link) + " " + a : word + b) + ":" + (mins || "00") }
function plainOf(text, now) {
  var flat = typeof text === "string" ? text.replace(/\s+/g, " ").trim() : ""
  if (!flat || flat.length > 600) return { text: typeof text === "string" ? text : "", stop: null }
  text = text.replace(/(^|\s)'([^'"]{2,80})'(?=[\s,.!?]|$)/g, '$1"$2"')                   // 'pick up the dry cleaning' by six
  flat = text.replace(/\s+/g, " ").trim()
  if (/^(?:from|fwd?|re|subject|sent|pasted?|e-?mail|text|message|msg|quote)\b[^:]{0,30}: /i.test(flat)) return { text: text, stop: null, note: true }     // pasted: whatever it says
  if (/^(?:whatsapp|sms|signal|telegram|messenger|slack|teams|discord|instagram|imessage): /i.test(flat) || /^[A-Z][\w'.-]* (?:asked|asks|wrote|writes|says|texted|replied)\b(?! (?:to|me to|that i should|for) )/.test(flat)
    || (/^(?!(?:Calendar|Reminder|Remind|Timer|Alarm|Event|Meeting|Note|Todo|Tomorrow|Today|Tonight|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day)\b)[A-Z][\w'.-]*(?: [A-Z][\w'.-]*)?: /.test(flat) && (/\?$/.test(flat) || /^[^:]+: (?:are|is|do|does|did|can|could|will|would|what|when|where|who|why|how) /i.test(flat))))
    return { text: text, stop: null, note: true }                    // "Example: are you coming at 5?", "Example asked: is the meeting at 3?"
  var lead = NOTED.exec(flat)
  if (lead && !/^note/i.test(flat)) return { text: "note " + flat.slice(lead[0].length), stop: null, keep: true }
  try {
    var before = join(words(flat)), word = words(/["\u201c\u201e\u00ab]|^timer/i.test(flat) ? flat : flat.replace(HOUR_H, clockOfH)), f = fillers(spoken(word))
    var a = kinds(f.a)
    likes(a)
    dates(a)
    digits(a)
    if (now) twice(a, now)
    if (story(a)) return { text: text, stop: null, note: true }
    if (second(a)) return { text: join(titles(a)), stop: STOP_ONE }
    if (now && feasts(a, now) || vague(a)) return { text: join(titles(a)), stop: STOP_WHEN }
    var fixedFrom = a.length, fixed = corrections(a)
    a = tidied(fixed.a)
    if (!fixed.stop && a.length !== fixedFrom && /^\d/.test(a[0].k)) a = lengthTimer(a) || a      // "3 minutes, actually make it 4 for the rolls"
    if (!fixed.stop && join(a) === before && !(/^(alarm|timer|event)$/.test(a[0].k) && a.some(function (x) { return /^(called|named|labeled)$/.test(x.k) || (x.k === "for" && a[0].k === "alarm") }))) return { text: text, stop: null }
    if (f.went && a[a.length - 1].p === "?") a[a.length - 1] = copy(a[a.length - 1], "")   // "can you remind me at 5 to call Ivo?"
    if (f.went && !(kindNamed(a) || a.some(function (x) { return /\d/.test(x.k) || (DAYS + "noon midnight ").indexOf(" " + x.k + " ") >= 0 }))) return { text: text, stop: fixed.stop }
    return { text: join(titles(a)), stop: fixed.stop }
  } catch (e) { return { text: text, stop: null } }
}

// What the title still holds of a time, a correction or a second time: "Or one", "Lasting until 1", "Eight, nah, I mean". It was
// said for something and not understood, so the card asks. In quotes it is a title. Returns the words, or "".
var ODD_START = /^(?:or|until|till|til|lasting|and|not|sharp|nah|maybe|of|again) .+|^no, .+|^no (?:wait|sorry|at|not|\d).*|^(?:or|until|till|til|and|of|again)$|^(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten) and (?:again|then) .*|^pause (?:for|until|till|\d+|twenty|thirty|forty|fifty|ten|five|an?) .*/i
var ODD_IN = /(?:^|[ ,])(?:no,? wait|wait,? no|scratch that|i mean|i meant|actually,? no|no,? actually|no,? sorry|sorry,? no|no,? make (?:it|that)|make that|nah|oops|or maybe|no,(?= (?:room|at|the|it|its|it's|make|number|\d))|no \d{1,2}(?::\d\d)?(?= with| for|$))(?:[ ,.]|$).*/i
var ODD_AGAIN = /(?:^| )([a-z]{3,}) .*?\b(actually,? \1\b.*)/i        // "call Ivo er actually call Ivo's office"
var ODD_END = /(?:^|[ ,])(?:or|and|until|till|til|like|not|the|a|an|after|before|ping me|remind me)$|, (?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)$|(?:^|[ ,])(?:(?:half|quarter) (?:an )?hour|(?:an|one|\d{1,3}) (?:hours?|hrs?|minutes?|mins?))$/i
var ODD_RANGE = /(?:^| )(?:[a-z]+ )?((?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) (?:to|till|until|or) (?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: \d\d| thirty| fifteen)?)$/i
// a kind word that was not taken for the kind: "Bedtime alarm", "Alarm, leave for class", "Ugh I need an alarm for the flight"
var ODD_KIND = /^(?:alarm|timer|reminder)(?:[ ,].*)?$|^event, .+|(?:^|[ ,])(?:\S+ )?(?:alarm|timer|reminder|calendar)$/i
var THING_KIND = /(?:^| )(?:fire|smoke|car|false|burglar|house|egg|kitchen|oven|co|wall|advent) (?:alarm|timer|reminder|calendar)$/i
var ODD_ASKED = /(?:^|[ ,])(?:need|want|wanted|set|put|add|do|make|gimme|give me|no,? a|sorry,? a|sorry,?|no,) (?:an? |another |the )?(?:\S+ )?(?:alarm|timer|reminder|event)(?:[ ,]|$)|(?:put (?:it|them|that|this) )?(?:on|in|to) (?:the|my) calendar(?:[ ,]|$)|just kidding|(?:^|, )(?:no|sorry), .*|actually (?:the|a|an|my) .*/i
// a time in words that was not read
var ODD_TIME = /(?:^|[ ,])((?:at|by|until|till|around|from|before) (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d{1,2}(?::\d\d)?)(?=[,:]|$)|(?:an? )?(?:half|quarter) (?:past|to|after) \S+|(?:five|ten|twenty|twenty.five) (?:past|to|after) (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)|(?:at|by|until|from) \S+ o'clock|\S+ o'clock$|in the (?:morning|evening|afternoon)$)/i
var COUNTED = /(?:pages?|chapters?|ages?|aged|grades?|rooms?|steps?|levels?|lanes?|rows?|seats?|sizes?|questions?|items?|numbers?|units?|weeks?|days?) (?:\S+ )(?:to|till|until|or) \S+$/i
function unsure(title, typed) {
  if (typeof title !== "string" || /(?:^|\s)'[^']{2,80}'(?:[\s,.!?]|$)|["\u201c\u201d\u201e\u00ab\u00bb]/.test(typed)) return ""
  var m = ODD_START.exec(title) || ODD_IN.exec(title) || ODD_END.exec(title) || (!COUNTED.test(title) && ODD_RANGE.exec(title))
  if (!m && !THING_KIND.test(title) && !/^(?:buy|test|fix|check|replace|get|order|return|install|hang|change|bring|find|clean|reset|turn|move|sell|take|give|look|ask|call|pick|charge|wind|repair|silence|stop|cancel|send|write|print)(?: |$)/i.test(title)) m = ODD_KIND.exec(title)
  if (!m && (m = ODD_AGAIN.exec(title))) m = [m[2]]
  if (!m) m = ODD_ASKED.exec(title) || ODD_TIME.exec(title.replace(/\d{1,3} by \d{1,4}/g, "x"))
  if (!m) return ""
  m = (m[1] || m[0]).replace(/^[ ,]+|[ ,.]+$/g, "")
  return m.length > 32 ? m.slice(0, 31).replace(/ $/, "") + "\u2026" : m
}

// The whole reading of a line that is no doing (Do.js): Add.js on what plain() made of it, a note from the text as typed.
// said: plain()'s answer, or null for the line as typed. understand: Add.understand. hand: the kind picked with Tab, or "".
function read(typed, now, hand, understand, said) {
  var r = understand(said ? said.text : typed, now, hand ? hand : said && said.note ? "note" : null), odd
  if (r.kind === "note" && !(said && said.stop)) r = understand(said && said.keep && hand !== "note" ? said.text : typed, now, "note")
  if (said && said.stop) return { kind: r.kind, ready: false, line: said.stop, until: null, order: null }
  odd = said && r.ready && r.kind !== "note" && r.order ? unsure(r.order.title, typed) : ""
  return odd ? { kind: r.kind, ready: false, line: STOP_ODD.replace("%1", odd), until: null, order: null } : r
}
