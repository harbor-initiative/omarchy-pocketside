.pragma library
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

// Doings: a line that is, in full, one of a closed list of things the card does at once.
// order(text, here, plain) -> null or {act, args, input, line, ready, after, help}; line and help are {key, args} for the
// card's strings (en.json "do.", "add."), an argument a string or another {key, args}. No English, Intl or look-behind.
// plain: the line as Say.js writes it, for a pause's time in words. here: {date (this computer's Date), zoneDiffers, phone, battery, charging, locked (the phone's lock), paused (null,
// "resume" or seconds since 1970), ready (the state's list of what is built)}. Never throws.

var FILLERS = ["um", "uh", "er", "ok", "okay", "hey", "so", "well", "please", "pls", "can you", "could you",
  "would you", "will you", "just", "quickly", "i want to", "i'd like to", "i need you to"]
var TAILS = [" for me", " now", " right now", " please", " pls", " thanks", " thank you", " um", " uh"]
var ONES = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11,
  twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19 }
var TENS = { twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 }
var UNITS = { day: 86400, sec: 1, second: 1, min: 60, minute: 60, hr: 3600, hour: 3600, h: 3600 }
var QUOTES = /["\u201c\u201d\u201e\u00ab\u00bb]/
var PAUSE = /^(?:(?:mute|silence|pause) everything|(?:the |my |all )?(?:alerts|notifications) off|(?:pause|mute|stop|silence|snooze|hold|quiet|turn off|switch off|shut off|kill|disable) (?:(?:the|my|all)(?: the| my)? )?(?:alerts|notifications)|turn (?:(?:the|my|all) )?(?:alerts|notifications) off|silence (?:my|the) phone|quiet|no (?:alerts|notifications)|(?:don't|do not) disturb(?: me)?)(?= |$)/
var CLOCK = /^(\d{1,2})(?:[:.](\d\d))?(?: ?(am|pm|a\.m\.?|p\.m\.?))?$/
function own(table, w) { return Object.prototype.hasOwnProperty.call(table, w) ? table[w] : 0 }   // 0: no such word
function lower(s) { return s.replace(/[A-Z]/g, function (c) { return c.toLowerCase() }) }
function same(a, b) { return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate() }

// a number at tok[i]: [value, next index], or null. Digits, a or an, twelve, twenty five.
function count(tok, i) {
  var t = tok[i], n = own(TENS, t), next = own(ONES, tok[i + 1])
  if (t === undefined) return null
  if (/^\d{1,3}$/.test(t) || /^\d{1,2}\.5$/.test(t)) return [+t, i + 1]
  if (t === "a" || t === "an") return [1, i + 1]
  if (n) return next && next < 10 ? [n + next, i + 2] : [n, i + 1]
  return own(ONES, t) ? [own(ONES, t), i + 1] : null
}
function unit(tok, i) { return tok[i] === undefined ? 0 : own(UNITS, tok[i].replace(/s$/, "")) }

// the seconds of a length ("30 min", "an hour", "2 hours and 15 min", "half an hour"); -1 when it is none
function span(s) {
  var t = s.replace(/-/g, " ").split(" "), all = t.join(" ")
  if (all === "half an hour") return 1800
  if (all === "half hour") return 1800
  if (all === "couple hours" || all === "couple of hours" || all === "a couple hours" || all === "a couple of hours") return 7200
  if (all === "hour") return 3600                     // "for the next hour"
  if (all === "an hour and a half" || all === "one hour and a half") return 5400
  var a = count(t, 0), u = a ? unit(t, a[1]) : 0, sec, at, b, v
  if (!u) return -1
  sec = a[0] * u
  at = a[1] + 1
  if (t[at] === "and") {
    b = count(t, at + 1)
    v = b ? unit(t, b[1]) : 0
    if (!v) return -1
    sec += b[0] * v
    at = b[1] + 1
  }
  return at === t.length ? sec : -1
}

// a clock time: {set: the hours it can be, mi, ap}; null when it is none. Without am or pm a 1 to 12 time may be
// either half of the day; 0 and 13 to 23 are a 24-hour clock.
function clock(s) {
  var m = CLOCK.exec(s), h, mi = 0, ap = ""
  if (s === "noon") return { set: [12], mi: 0, ap: "pm" }
  if (s === "midnight") return { set: [0], mi: 0, ap: "" }
  if (m) { h = +m[1]; mi = +(m[2] || 0); ap = m[3] ? m[3].charAt(0) : "" }
  else if (own(ONES, s) && own(ONES, s) <= 12) h = own(ONES, s)
  else return null
  if (mi > 59 || (ap && (h < 1 || h > 12)) || h > 23) return null
  if (ap) return { set: [h % 12 + (ap === "p" ? 12 : 0)], mi: mi, ap: ap }
  return { set: h >= 1 && h <= 12 ? [h % 12, h % 12 + 12] : [h], mi: mi, ap: "" }
}

// The moment a clock time ends: the next one ahead. One that has just passed is asked about (null): within the hour
// without am or pm, within six hours with it ("until 3 pm" at 5 pm is no pause until tomorrow afternoon).
function endOf(c, now) {
  var ms = now.getTime(), today = [], later = [], passed
  var y = now.getFullYear(), mo = now.getMonth(), d = now.getDate()
  c.set.forEach(function (h) {
    today.push(new Date(y, mo, d, h, c.mi).getTime())
    later.push(new Date(y, mo, d + 1, h, c.mi).getTime())
  })
  passed = today.filter(function (x) { return x <= ms })
  if (passed.length && ms - Math.max.apply(null, passed) <= (c.ap ? 21600000 : 3600000)) return null
  return Math.min.apply(null, today.concat(later).filter(function (x) { return x > ms }))
}

// The words for a moment: "3:12 PM", "tomorrow 7:00 AM", "Tue Dec 30 7:00 AM" (as Add.js writes clock times)
function clockKey(d) {
  var h = d.getHours()
  return { key: "do.clock", args: [String(h % 12 || 12), ("0" + d.getMinutes()).slice(-2), { key: h < 12 ? "do.am" : "do.pm" }] }
}
function when(ms, now) {
  var d = new Date(ms), at = clockKey(d), y = d.getFullYear() !== now.getFullYear(), date
  if (same(d, now)) return at
  if (same(d, new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1))) return { key: "do.tomorrowAt", args: [at] }
  date = [{ key: "do.wd." + d.getDay() }, { key: "do.mo." + d.getMonth() }, String(d.getDate())]
  if (y) date.push(String(d.getFullYear()))
  return { key: "do.dayAt", args: [{ key: y ? "do.dateYear" : "do.date", args: date }, at] }
}

function doing(act, args, input, line, sentence, after, help) {
  return { act: act, args: args, input: input, line: sentence ? { key: sentence } : line, ready: !sentence, after: after || "close", help: help || null }
}

// the sentence for why the phone cannot do it now ("" when it can)
function gate(here, feature, locked) {
  if (!here.phone) return "add.away"
  if (locked && here.locked) return "do.locked"
  return here.ready.indexOf(feature) < 0 ? "add.old" : ""
}

// "pause alerts" with its end. `said` is the line as Say.js writes it ("half past four" is "4:30"), tried second. A pause
// whose end is not understood is asked about: read any other way it would be a reminder called "Pause alerts until".
function pauseOf(low, here, said) {
  low = low.replace(/,/g, "").replace(/ (for|until|till|til) (?:like|about|around|maybe) /, " $1 ")
  var m = PAUSE.exec(low), x = m && pauseRest(low.slice(m[0].length), here), n
  if (!m && (n = /^pause(?= (?:for|until|till|til) )/.exec(low)) && (x = pauseRest(low.slice(5), here)) && x.ready) return x        // "pause for the next four hours"
  if (!m || x) return x
  if (said && (n = PAUSE.exec(said)) && (x = pauseRest(said.slice(n[0].length), here))) return x
  return /^ (?:for|till|until|til|from|to|between)(?: |$)/.test(low.slice(m[0].length)) ? doing("pause", null, "", null, "do.pauseHow", "close", null) : null
}

// for a length, till or until a time, until tomorrow, for the next hour (or none: 1 hour)
function pauseRest(rest, here) {
  var now = here.date, ms = now.getTime(), x, sec, c, end = null, sentence = "", length = false, tomorrow = false
  if (rest === "") end = ms + 3600000
  else if ((x = /^ (?:for (?:the next )?)?((?:for )?.+)$/.exec(rest)) && (/^ for /.test(rest) || span(x[1]) > 0)) {   // "pause alerts 30 min"
    sec = span(x[1])
    if (sec < 0) return null
    end = ms + sec * 1000
    length = true
  } else if ((x = /^ (?:till|until|til) (.+)$/.exec(rest))) {
    if ((c = /^(?:tomorrow (?:at )?(.+)|(.+) tomorrow(?: morning)?)$/.exec(x[1])) && !/^morning$/.test(c[1] || "") && (c = clock(c[1] || c[2]))) {          // "until 7 tomorrow", "until tomorrow at 9:30"
      end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, c.set.length > 1 && c.set[0] === 0 ? 12 : c.set[0], c.mi).getTime()
      sec = 0
    } else c = null
    tomorrow = !c && /^(?:tomorrow(?: morning)?|(?:the )?morning)$/.test(x[1])     // as the panel's button has it: 7:00, also from just after midnight
    if (tomorrow) end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 7, 0).getTime()
    else if (!c) {
      c = clock(x[1].replace(/ (?:tonight|today|this evening|this afternoon)$/, ""))
      if (!c) return null
      end = endOf(c, now)
      if (end !== null && / (?:today|this evening|this afternoon)$/.test(x[1]) && new Date(end).getDate() !== now.getDate()) end = null      // "till 1 today", said in the afternoon
      if (end === null) { sentence = "do.passed"; end = ms + 3600000 }
    }
  } else return null
  var ahead = Math.floor(end / 1000) - Math.floor(ms / 1000)
  if (!sentence && ahead < 60) sentence = "do.short"
  if (!sentence && !tomorrow && ahead > (length ? 86400 : 86460)) sentence = "do.long"
  var line = { key: "do.pause", args: [when(end, now)] }, paused = here.paused
  if (paused !== null && paused !== undefined)
    line = { key: "do.pausedNow", args: [line, paused === "resume" ? { key: "do.always" } : { key: "do.until", args: [when(paused * 1000, now)] }] }
  if (here.zoneDiffers) line = { key: "do.zone", args: [line] }
  return doing("pause", ["alerts", "pause", tomorrow ? "tomorrow" : String(Math.floor(end / 1000))], "", line, sentence, "close", null)
}

// the doings that are one exact line (lower case, fillers gone), or null
function exact(low, here) {
  var word
  if (/^(?:you can )?(?:bring back|stop pausing|resume|unpause|unmute|turn on|turn back on|switch on) (?:(?:the|my|all) )?(?:alerts|notifications)(?: again)?$/.test(low)
    || /^(?:you can )?(?:(?:turn |switch )?(?:(?:the|my|all) )?(?:alerts|notifications) (?:back )?on|bring (?:(?:the|my|all) )?(?:alerts|notifications) back)(?: again)?$/.test(low))
    return doing("resume", ["alerts", "resume"], "", { key: "do.resume" }, "", "close", null)
  // the phone's own model marks alerts, on this press only (service part judge.py)
  if (/^(?:(?:show me |tell me |see )?(?:what|who|which (?:alerts|notifications|messages|ones)) (?:needs?|need) (?:me|my (?:attention|answer|reply))|(?:does|do|is) any(?:thing|one|body) (?:needs?|waiting for) me|(?:check|sort|go through|look at|look through|read) (?:(?:all )?my )?(?:alerts|notifications)(?: for me)?|(?:any|which) (?:alerts|notifications) (?:that )?need me)$/.test(low))
    return doing("judge", ["judge"], "", { key: "do.judge" }, here.phone && here.ready.indexOf("judge") < 0 ? "do.judgeOff" : gate(here, "judge", false), "panel", { key: "do.judgeHelp" })
  if (/^(?:(?:grab|get|get me|copy|put|i want) )?(?:(?:the|my|that) )?(?:newest|latest|last|most recent) (?:photo|picture|pic)(?: i took)?(?: (?:off|from) (?:my|the) phone)?(?: (?:to|on|onto|in) (?:the|my) clipboard)?$/.test(low))
    return doing("newest", ["photo", "grab"], "", { key: "do.newest" }, gate(here, "photos", false), "close", { key: "do.clip" })
  if (/^(?:(?:send |open |put |show |pull up )?this (?:page|site|website|tab|link)(?: (?:over )?(?:on|to) (?:my|the) phone)?|can (?:my|the) phone open this (?:page|site|website))$/.test(low))
    return doing("page", ["page"], "", { key: "do.page" }, gate(here, "page", false), "first", { key: "do.clip" })
  if (/^(?:(?:ring|find|ping) (?:(?:my|the) )?phone|(?:make|let) (?:my|the) phone ring(?: i can't find it)?|i (?:can't find|lost) my phone|where(?:'s| is) my phone|where did i (?:leave|put) my phone)$/.test(low))
    return doing("ring", ["ring", "on"], "", { key: "do.ring" }, gate(here, "ring", false), "close", { key: "do.ringHelp" })
  if (/^stop (?:the )?(?:ringing|ring)(?: (?:on|of) (?:my|the) phone)?$|^(?:make|get) (?:my|the) phone (?:to )?stop ringing$|^stop (?:ringing (?:my|the) phone|(?:my|the) phone(?: from)? ringing)$/.test(low))
    return doing("ring", ["ring", "off"], "", { key: "do.stopRing" }, gate(here, "ring", false), "close", null)
  if (/^(?:(?:show|show me|open|bring up|pull up|mirror|let me see) (?:(?:my|the) )?phone(?:(?:'s)? screen)?|(?:pull|bring) (?:my|the) phone(?:(?:'s)? screen)? up)(?: here| on here)?$/.test(low))
    return doing("screen", ["screen", "open"], "", { key: "do.screen" }, gate(here, "screen", false), "close", null)
  low = low.replace(/^((?:play|pause|stop|resume|unpause|skip|next|previous|go back|music) ?.*(?:music|song|track|off|on)) on (?:my|the) phone$/, "$1")
  if (/^(?:play (?:(?:the|some|my) )?|(?:resume|unpause) (?:(?:the|my) )?)music$|^music on$|^turn (?:the |my )?music (?:back )?on$|^turn on (?:the |my )?music$/.test(low)) word = "play"
  else if (/^(?:pause|stop) (?:(?:(?:the|my) )?music|(?:the|this|my) song|(?:the )?song)$|^(?:hit pause(?: on (?:the|my) music)?|music off|turn off (?:the )?music|turn (?:the )?music off)$/.test(low)) word = "pause"
  else if (/^(?:(?:play |go to |skip to )?(?:the )?next (?:song|track)|skip (?:(?:this|the|a) )?(?:song|track))$/.test(low)) word = "next"
  else if (/^(?:(?:play |go (?:back )?to )?(?:the )?previous (?:song|track)|(?:go )?back (?:a|one) (?:song|track))$/.test(low)) word = "previous"
  if (word) return doing("media", ["media", word], "", { key: "do.media", args: [{ key: "do.media." + word }] }, gate(here, "media", false), "close", null)
  if (!STATUS.test(low)) return null
  var b = here.battery, line = !here.phone ? { key: "add.away" } : b === null || b === undefined ? { key: "do.phoneOnly" }
    : { key: "do.phone", args: [String(Math.round(b)), { key: here.charging ? "do.charging" : "do.notCharging" }] }
  return doing("status", null, "", line, "", "close", null)
}

var STATUS = new RegExp("^(?:(?:(?:what|how)(?:'s| is) )?(?:(?:my|the) )?phone(?:'s)? (?:battery|connection|charge|status)(?: level)?(?: and (?:battery|connection|charge))?(?: doing| at| looking| like)?|how(?:'s| is) (?:my|the) phone(?: doing)?"
  + "|is (?:my|the) phone (?:still )?(?:connected|charging|charged|online)|how (?:charged|full) is my phone"
  + "|how much (?:battery|charge|juice) (?:(?:does my phone have|has my phone got)(?: left)?|is (?:left )?(?:on|in) (?:my|the) phone|(?:is )?left (?:on|in) (?:my|the) phone)|battery (?:level )?(?:of|on) (?:my|the) phone|my phone(?:'s)? battery)$")

// "open example.com/menu on my phone": a web address, plain letters only, so that what the line shows is where it goes
var OPEN_ON = /^(?:open|open up|send|show|put|pull up|go to|bring up) (\S+) (?:on|to) (?:(?:my|the) )?phone$/
var ADDRESS = /^(https?:\/\/)?((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}(?::\d{1,5})?)(?:[\/?#]\S*)?$/

// the line itself, fillers and its one end mark gone: null when it is none of the list
function core(s, here, said) {
  var low = lower(s), m, word
  if (QUOTES.test(s)) return null
  if (/^(?:open|open up|send|show|put|pull up|go to|bring up) .*(?: dot [a-z]+|\.[a-z]+ slash )/.test(low)) {                          // said aloud: "example dot com slash menu"
    s = s.replace(/ dot /gi, ".").replace(/ slash /gi, "/")
    low = lower(s)
  }
  m = OPEN_ON.exec(low) || /^(?:open|open up|go to|pull up) ((?:https?:\/\/)?[a-z0-9.-]+\.[a-z]{2,24}(?:[\/?#]\S*)?)$/.exec(low)
  if (m) {
    var web = ADDRESS.exec(m[1]), from = m[0].indexOf(m[1], /^(?:open up|go to|pull up|bring up|open|send|show|put) /.exec(low)[0].length)
    if (!web || m[1].length > 2000) return null
    word = s.slice(from, from + m[1].length)         // as typed: a path knows capitals
    return doing("page", ["page", "-"], (web[1] ? "" : "https://") + word, { key: "do.pageAt", args: [web[2]] }, gate(here, "page", false), "first", null)
  }
  if (/[?!;]/.test(s)) return null                   // a question or a clause inside: not one of the list
  var x = exact(low.replace(/^((?:ring|find) my phone),? (?:i |i've |it's |it is |because |cause ).*$/, "$1"), here)      // "ring my phone, I lost it in the couch"
  if (x) return x
  m = /^(?:find|find me|show|show me|get me|pull up|search for|look for) (?:the|my|that|a) (?:photo|picture|pic) of (?:(?:the|my|an?) (?=.))?(.+)$/.exec(low) || /^(?:(?:find|find me|show|show me|give me|get me|pull up|search for|look for|do i have) )?(?:(?:the|my|all|those|any) )?(?:photos|pictures|pics) (?:of|from the|with) (?:(?:the|my|an?) (?=.))?(.+)$/.exec(low) || /^search (?:(?:the|my|all) )?(?:photos|pictures|pics) for (?:(?:the|my|an?) (?=.))?(.+)$/.exec(low)
  if (m) {
    word = s.slice(s.length - m[1].length)           // lower case is as long as the line: the same cut
    // what is looked for is a few words, not the rest of a sentence ("... and send them to someone", "... need printing by friday")
    if (word.length > 60 || word.split(" ").length > 5 || /(^| )(and|then|need|needs|is|are|was|were|by|send|print|please|yesterday|tomorrow|today|tonight|(mon|tues|wednes|thurs|fri|satur|sun)day)( |$)/.test(m[1])) return null
    return doing("photos", ["search"], word, { key: "do.photos", args: [word] }, gate(here, "search", true), "photos", null)
  }
  return pauseOf(low, here, said)
}

// the line without its spaces, its one end mark, and the fillers at each end
function strip(text) {
  var s = text.replace(/[\s\u00a0]+/g, " ").replace(/,? (?:um|uh|uhm|umm|erm|like),(?= |$)/gi, "").replace(/(^| )(?:um|uh|uhm|umm|erm)[,.]*(?= |$)/gi, "").replace(/\u2019/g, "'").replace(/^ | $/g, ""), again = true, low, i, t
  if (/[.!?]$/.test(s)) s = s.slice(0, -1).replace(/ $/, "")          // "where is my phone?"
  while (again) {
    again = false
    low = lower(s)
    for (i = 0; i < FILLERS.length && !again; i++) {
      t = low.slice(0, FILLERS[i].length + 1)
      if (t === FILLERS[i] + " " || t === FILLERS[i] + ",") { s = s.slice(t.length).replace(/^ /, ""); again = true }
    }
    for (i = 0; i < TAILS.length && !again; i++) {
      t = TAILS[i]
      if (low.length > t.length && low.slice(-t.length) === t) { s = s.slice(0, -t.length).replace(/,$/, ""); again = true }
    }
  }
  return s
}

function order(text, here, plain) {
  try { var line = strip(String(text)); return line === "" ? null : core(line, here, plain ? lower(strip(String(plain))) : "") }
  catch (e) { return null }                          // never throws
}
