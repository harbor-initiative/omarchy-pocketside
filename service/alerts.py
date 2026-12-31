# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The alert rules, and the alerts' commands. No network, no files, no programs run.

`Alerts` takes the app's messages and what this computer knows about itself (locked, Do Not Disturb or a full-screen
window). Every call returns a list of decisions for alerting.py to carry out, and a sentence for the user ("" when
accepted):

  {"do": "send", "message": {...}}     write this line to the app
  {"do": "popup", "key", "headline", "body", "buttons", "timeout_ms", "replace", "tell", ...}
  {"do": "close", "key"}               take that pop-up down
  {"do": "publish"}                    write the state file again (use state())
  {"do": "save"}                       settings() changed, keep them
  {"do": "say", "text"}                one plain sentence for the user
  {"do": "power" | "trouble", ...}     passed on from the app
  {"do": "copy", "text", "clear_after"}  a login code to the clipboard, marked as a password

The alert's text is data from the phone: it is cleaned here, never put in a shell string, and never written down:
the state keeps no login code, and with the switch `codes` off, nothing of a code's words is kept at all.
"""
import json
import re
import secrets
import time
import unicodedata

import codes
import common
import parts

TRACKED_MAX = 500            # the phone keeps at most 500 alerts: the oldest go with `gone`; more here is not kept
LISTED_MAX = 50
STATE_MAX = 120_000            # characters of JSON; the panel refuses a state file over 262,144
APP_MAX, TITLE_MAX, TEXT_MAX, PKG_MAX = 80, 200, 2000, 200
POPUP_BODY = 500
PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+"   # what the bridge takes as a package name
REPLY_LIMIT = 5.0              # seconds without a confirmation
CODE_LIFE = 60                 # seconds a copied code stays on the clipboard
REPEAT_LIMIT = 8             # seconds in which the same words are not sent to the same chat again
CALL_SHOWN = 3                      # calls that show through a pause or Do Not Disturb: per app, per minute
BURST_MAX, BURST_WINDOW = 5, 10   # pop-ups for live alerts in a window of seconds; the rest wait for one summary
CHANGE_GAP = 1                    # seconds between the draws of one alert's changes; the newest words follow the gap
CHANGE_MAX, CHANGE_WINDOW = 20, 10   # changes drawn in a window of seconds, over all alerts; the rest wait for the summary
CALL_SOUND = 600                  # a call's sound stays silent on this computer this long after it was shown, at most
HELD_LIFE = 600              # seconds a row with an unsent reply stays after its alert has left the phone
BACK = 60                    # seconds in which an alert that went and comes with the same k counts as "back"
TOLD_MAX = 200               # alerts that have gone and are remembered as dealt with, beside all that are there
KEY = re.compile(r"[0-9a-f]{16}")   # an alert's k: the phone's mark of it, which the computer cannot check
TIMEOUT_MS = {"plain": 8000, "reply": 12000, "code": 30000, "summary": 8000}
LOGIN_CODE = "A login code. Look at your phone."     # what a login code's alert reads with `codes` off

SENT_Q = "Sent? Check the phone."
NOT_SENT = "That reply wasn't sent. Send it from the phone."
NO_PHONE = "Can't reach your phone. Check that it's on and nearby."
GONE = "That alert is no longer on your phone."
CHANGED = "That alert changed. Your reply wasn't sent."
LOOK_AGAIN = "That alert changed. Look at it again."
REPEATED = "That reply was already sent. It was not sent again."
NO_OPEN = "Your phone can't open this chat."
NO_ANSWER = "Your phone didn't answer. Try again."
PAUSE_LONG = "Pause for 24 hours at most."
PAUSE_PAST = "That time has passed."
UNLOCK_PHONE = "Unlock your phone to see the chat."
BLOCKED_OPEN = "Your phone wouldn't let it open from here. Open it there."
OPEN_LIMIT, OPEN_AGAIN = 5, 2          # seconds to answer an "open"; a second press this soon is the same one
CANNOT = "This one can't be answered from here. Open it on your phone."
OLD_APP = "The app on your phone is out of date. Choose Set up again."
STOPPED = "Your phone stopped sharing alerts. Choose Set up again."
UNLOCK = "Unlock the computer first."
UNLOCK_VERB = {"reply": "Unlock the computer to reply.", "open": "Unlock the computer to open it.",
               "clear": "Unlock the computer to clear it.", "copy": "Unlock the computer to copy it."}
NO_CODE = "This alert has no login code to copy."
WRITE_FIRST = "Write something first."
TOO_LONG = f"That reply is too long ({TEXT_MAX} characters at most)."
PAUSE_WORDS = ("1h", "tomorrow", "always")
LEFT_OUT = "Alerts are left out. Put them in with: pocketside setup app"

# Direction overrides, and the invisible marks our own pop-ups are told apart by
_DROPPED = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
               "\u2060\u2061\u2062\u2063\u2064\ufeff")
# The shell's own words for a login code (its Detect.js, CODE_WORDS; tests/codes_shell.py checks this copy against
# the installed file). It offers its Copy button for a card whose words have one of them next to a number: each such
# word gets a joiner after its first letter, so it reads the same to a person and is nothing to the shell.
# ASCII, as the shell's JavaScript \b is: "éverify" has a boundary before the "v", so the shell finds the word there.
# Between the parts of "one time" and "two factor": every character JavaScript's \s matches (written out, since
# Python's \s is another set), and the hyphen. The shell's own text is the same with [\s-] in its place.
SEPARATOR = common.SEPARATOR
SHELL_WORDS = common.SHELL_WORDS


def clean(value, limit, lines=False):
    """Plain text: no control characters, no direction overrides, no broken characters; cut to limit."""
    if not isinstance(value, str):
        return ""
    out = []
    for c in value[:limit * 2]:
        cat = unicodedata.category(c)
        if c == "\n" and lines:
            out.append(c)
        elif c in "\t\n\r\u2028\u2029" or cat == "Cc":
            out.append(" ")
        elif cat != "Cs" and c not in _DROPPED:
            out.append(c)
    return "".join(out).strip()[:limit]


def card_text(text):
    """For a pop-up's body, which the shell draws as markup with links: neither can form."""
    return common.escape_markup(text) if isinstance(text, str) else ""


def no_shell_code(text):
    """The shell's own code words, each with a joiner after its first letter: the card reads the same."""
    return common.no_shell_code(text) if isinstance(text, str) else ""


def argument(text):
    """A headline or body is never mistaken for an option of a program: a leading dash becomes a dash that is not one."""
    return "\u2010" + text[1:] if text.startswith("-") else text


def plural(n, what):
    return f"{n} alert{'' if n == 1 else 's'} {what}"


def tomorrow_morning(now):
    t = time.localtime(now)
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, 7, 0, 0, 0, 0, -1)))


def _number(v, top=2 ** 53):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= top else None


class Alerts:
    def __init__(self, settings=None, locked=None, quiet=False, codes_on=False, replies=False, open_command=None):
        s = settings if isinstance(settings, dict) else {}
        until = s.get("paused_until")
        self.paused_until = until if until == "resume" or _number(until) is not None else None
        self.silenced = {}                  # package -> app name
        for row in s.get("silenced") or []:
            if isinstance(row, dict) and clean(row.get("pkg"), PKG_MAX):
                self.silenced[clean(row["pkg"], PKG_MAX)] = clean(row.get("app"), APP_MAX)
        self.locked = locked is not False   # unknown counts as locked
        self.quiet = bool(quiet)            # Do Not Disturb, or a full-screen window
        self.codes = bool(codes_on)         # login codes may be kept and copied
        self.replies = bool(replies)        # the switch `replies`
        self.open_command = open_command    # (alert id, seen) -> command instead of "open on phone", or None
        self.can = frozenset()              # what the app has said it can do (its hello)
        self.items = {}                     # id "boot:n" -> alert, oldest first
        self.boot = None                    # the app's start id while connected
        self.syncing = False
        self.away = set()                   # new while we were not connected
        self.waiting = {}                   # id -> "away" or "busy": to come as one pop-up
        self.shown = set()                  # keys with a pop-up we raised
        self.left = {}                      # what went lately, k -> when: only for counting what comes back
        self.pending = {}                   # request id -> [alert id, deadline or None, verb, reply slot, content]
        self.recent = {}                    # (chat, text) of a reply -> until when the same is refused
        self.published = None               # id -> "version.chat" of each row last handed out by state()
        self.opening = {}                   # id -> until when another "open" of it is the same press
        self.burst = []                     # when each pop-up for a live alert was given, within the window
        self.changes = []                   # when each changed card was drawn, within CHANGE_WINDOW
        self.drawn = {}                     # id -> when its card was last drawn
        self.redraw = {}                    # id -> when the newest words of a changed card are drawn
        self.call_at = None                 # when a call was last shown: its sound is silent for CALL_SOUND
        self.overflow = 0                   # waiting alerts that went past TRACKED_MAX: the summary says there were more
        self.calls_shown = {}               # per app: when its calls were shown through a pause or Do Not Disturb
        self.calm = None                    # when the waiting ones may go, as one summary
        self.now = 0.0                      # the clock of the message being handled
        # what has been told, or is not to be: the k of each alert, nothing else that can be read
        self.told = {}
        self.told_new = False               # there is something here that the service has not written down

    # ---------- what has been told, over a restart of the service

    def recall(self, record):
        """What told_record() gave before the restart: the k of each alert told. Anything else, such as the salted
        hashes an earlier version kept, is as good as nothing."""
        try:
            told = record["told"]
            if isinstance(told, list):
                self.told = dict.fromkeys(k for k in told[-TRACKED_MAX:] if isinstance(k, str) and KEY.fullmatch(k))
        except (KeyError, TypeError):
            pass

    def told_record(self):
        return {"told": list(self.told)}

    def _marks(self, ids):
        """What a pop-up stands for: each alert, by its k."""
        return {i: self.items[i]["k"] for i in ids if i in self.items}

    def note(self, marks):
        """These have been told: the service calls it once the card is up."""
        for h in marks.values():
            if h not in self.told:
                self.told[h], self.told_new = None, True
        spare = len(self.told) - TOLD_MAX - len(self.items)
        if spare > 0:                           # the oldest go, but none whose alert is still there: it would be told again
            here = {a["k"] for a in self.items.values()}
            for h in [h for h in self.told if h not in here][:spare]:
                del self.told[h]

    def _tell(self, ids):
        """These alerts are dealt with without a card: held back for good (paused, silenced, never listed)."""
        self.note(self._marks(ids))

    def again(self, d):
        """A card that could not be drawn, or a summary whose turn has come: what to draw now, or None."""
        left = [i for i, h in d.get("tell", {}).items()
                if i in self.items and self.items[i]["k"] == h and h not in self.told
                and self.items[i]["pkg"] not in self.silenced]
        if not left:
            return None
        if self.locked or (not d.get("bypass") and (self._paused() or self.quiet)):
            if not self._paused():              # nobody saw it: it is told with the others that wait
                for i in left:
                    self.waiting.setdefault(i, "away" if self.locked else "busy")
            return None
        if d["key"] == "summary":
            d = {**d, **next(iter(self._summary(left, d["what"])), {"headline": None})}
            d = d if d["headline"] else None
        elif d["key"] == "more":
            d = {**d, "headline": f"{len(left)} more alerts", "tell": self._marks(left)}
        return d and {**d, "again": True}

    # ---------- the connection

    def connected(self, boot):
        """The app's first line has arrived: what follows until `synced` is from before."""
        # it becomes part of every alert id, which is an argument to the buttons' command: never a leading dash,
        # which the command line would read as an option
        self.boot = boot if isinstance(boot, str) and re.fullmatch("[0-9A-Za-z][0-9A-Za-z-]{0,63}", boot) else "x"
        # `away` stays: when the last connection ended before its `synced`, what came then is still untold
        self.syncing = True
        return []

    def disconnected(self):
        self.boot, self.syncing = None, False
        self.can = frozenset()
        return [{"do": "publish"}]

    def feed(self, message, now=None):
        """One message from the app. Never raises on a bad one."""
        now = time.time() if now is None else now
        self.now = now
        if not isinstance(message, dict) or self.boot is None:
            return []
        if isinstance(message.get("re"), str):
            return self.answer(message, now)
        kind, out = message.get("type"), []
        if kind == "alert":
            out = self._alert(message)
        elif kind == "gone":
            out = self._gone(message.get("n"), now)
        elif kind == "synced":
            out = self._synced(message.get("ids"), now)
        elif kind == "power":
            level = _number(message.get("battery"), 100)
            return [{"do": "power", "battery": level, "charging": message.get("charging") is True}]
        elif kind == "trouble":
            return [{"do": "trouble", "code": clean(message.get("code"), 40)}]
        seq = _number(message.get("seq"))
        if seq is not None:
            out.append({"do": "send", "message": {"do": "ack", "seq": seq}})
        return out

    def _alert(self, m):
        n, pkg = _number(m.get("n"), 2 ** 31), clean(m.get("pkg"), PKG_MAX)
        k = m.get("k")
        if n is None or not pkg or not isinstance(k, str) or not KEY.fullmatch(k):    # without its k: a broken line
            return []
        key = f"{self.boot}:{n}"
        title, text = clean(m.get("title"), TITLE_MAX), clean(m.get("text"), TEXT_MAX, lines=True)
        old = self.items.get(key)
        own = m.get("own") is True                  # the newest message is the user's own
        found = None if own else codes.find(title, text)
        code = found is not None
        secret = found if code and self.codes else None
        if code and not self.codes:                 # nothing of a code's words is kept with the switch off
            title, text = LOGIN_CODE, ""
        a = {"id": key, "k": k, "n": n, "pkg": pkg, "app": clean(m.get("app"), APP_MAX) or pkg, "title": title, "text": text,
             "when": _number(m.get("when")), "code": code, "secret": secret,
             "reply": self.replies and "reply" in self.can and m.get("reply") is True,
             "clear": m.get("clear") is True, "open": m.get("open") is True,
             "ongoing": m.get("ongoing") is True, "call": m.get("category") == "call", "at": self.now,
             # which chat this is and how far it has got, as the phone says: a reply carries both back
             "chat": clean(m.get("chat"), 64), "ver": _number(m.get("ver")), "own": own,
             # which version of the app's icon goes with it (icons.py)
             "icon": m["icon"] if isinstance(m.get("icon"), str) and re.fullmatch("[0-9a-f]{8,64}", m["icon"]) else None,
             "status": old["status"] if old else None, "sent": old["sent"] if old else 0,
             "unsent": old["unsent"] if old else False, "held": None,
             # when it came to this computer: the age of an alert without its own time
             "came": old["came"] if old else int(time.time())}
        changed = old is None or old["k"] != k or self._content(old) != self._content(a)
        if changed and a["status"] != "sending":
            a["status"] = None                      # "Sent" was about what was there before
        self.items[key] = a
        while len(self.items) > TRACKED_MAX:
            oldest = next(iter(self.items))
            if oldest in self.waiting or oldest in self.away:    # not told yet: it is lost from the summary
                self.overflow += 1
            self._drop(oldest)
        if own:                                     # nothing to tell the user: they wrote it
            self.waiting.pop(key, None)
            self.away.discard(key)
        if self.syncing:
            if changed and not own:
                self.away.add(key)
            return []
        if own or not changed or (old and a["ongoing"]):
            return [{"do": "publish"}]
        return self._arrived(a, self._why(a, old), change=old is not None) + [{"do": "publish"}]

    @staticmethod
    def _content(a):
        """What makes an alert news: the same words a second time have another version."""
        return a["title"], a["text"], a["ver"] if a["ver"] is not None else a["when"]

    def _why(self, a, old):
        """What made this alert news, in one word, for the counts in the log."""
        if a["code"] or a["call"]:
            return "code" if a["code"] else "call"
        if old is None:
            return "back" if self.left.get(a["k"], 0) > time.monotonic() - BACK else "new"
        if (old["title"], old["text"]) == (a["title"], a["text"]):
            return "same words"
        bare = [re.sub(r"\d+", "0", x["title"] + "\n" + x["text"]) for x in (old, a)]
        return "numbers" if bare[0] == bare[1] else "changed"

    def hold(self, ids):
        """Cards that never came up because this computer was locked at that moment: told after the unlock."""
        ids = [i for i in ids if i in self.items and i not in self.away and self.items[i]["k"] not in self.told]
        if self._paused():
            self._tell(ids)
        else:
            for i in ids:
                self.waiting.setdefault(i, "away")
        return self._release()

    def _paused(self):
        return self.paused_until is not None

    def _arrived(self, a, why="new", change=False):
        """A new or changed alert, live: pop it up, hold it, or let it pass. A change of an alert that has its card
        replaces that card; a call takes no slot for a change."""
        if a["pkg"] in self.silenced:
            self._tell([a["id"]])
            return []
        if self.locked:
            if self._paused():
                self._tell([a["id"]])
            else:
                self.waiting[a["id"]] = "away"
            return []
        if change and a["id"] in self.shown:
            return self._changed(a, why)
        held_back = self._paused() or self.quiet            # a call shows through these, a few a minute per app
        if a["call"] and (not held_back or self._call_slot(a["pkg"])):
            return self._show(a, why)
        if self._paused():
            if a["call"]:                           # over the limit: it waits for the summary, after the pause
                self.waiting.setdefault(a["id"], "busy")
            else:
                self._tell([a["id"]])
            return []
        if self.quiet:
            self.waiting.setdefault(a["id"], "busy")
            return []
        self.burst = [t for t in self.burst if t > self.now - BURST_WINDOW]
        if len(self.burst) >= BURST_MAX:            # a flood: the rest of it is one summary, once it is calm
            self.waiting.setdefault(a["id"], "busy")
            self.calm = self._room_at(self.now)
            return []
        self.burst.append(self.now)
        return self._show(a, why)

    def _changed(self, a, why):
        """A change of an alert with its card: the card is replaced, at most once each CHANGE_GAP, and the newest words
        follow when the gap is over. It takes no place in the burst, and a call takes no slot for it."""
        if not a["call"] and (self._paused() or self.quiet):
            if self._paused():
                self._tell([a["id"]])
            else:
                self.waiting.setdefault(a["id"], "busy")
            return []
        last = self.drawn.get(a["id"])
        if last is not None and self.now - last < CHANGE_GAP:
            self.redraw[a["id"]] = last + CHANGE_GAP
            return []
        self.changes = [t for t in self.changes if t > self.now - CHANGE_WINDOW]
        if len(self.changes) >= CHANGE_MAX:         # too many changes at once: the rest is one summary, once it is calm
            self.waiting.setdefault(a["id"], "busy")
            self.calm = self._room_at(self.now)
            return []
        self.changes.append(self.now)
        return self._show(a, why)

    def _show(self, a, why):
        """A pop-up for an alert: its card is drawn now, with the newest words, so no redraw of it is still to come."""
        self.drawn[a["id"]] = self.now
        self.redraw.pop(a["id"], None)
        if a["call"]:
            self.call_at = self.now
        return [{**self._popup(a), "why": why}]

    def _room_at(self, now):
        """When a pop-up may go, as far as the limits of live pop-ups say: None when it may go now."""
        ends = []
        for times, limit, window in ((self.burst, BURST_MAX, BURST_WINDOW), (self.changes, CHANGE_MAX, CHANGE_WINDOW)):
            live = sorted(t for t in times if t > now - window)
            if len(live) >= limit:
                ends.append(live[len(live) - limit] + window)
        return max(ends) if ends else None

    def _redraws(self, now):
        """The newest words of a card that changed within its gap: drawn when the gap is over, if there is room."""
        out = []
        for key, due in list(self.redraw.items()):
            if now < due:
                continue
            a = self.items.get(key)
            if a is None or key not in self.shown:  # gone, or its card is down: there is nothing to replace
                del self.redraw[key]
                continue
            if self.locked or (not a["call"] and (self._paused() or self.quiet)):
                del self.redraw[key]
                self.waiting.setdefault(key, "busy")
                continue
            room = self._room_at(now)
            if room is not None:                    # later, when the limits have room
                self.redraw[key] = room
                continue
            del self.redraw[key]
            self.changes.append(now)
            self.drawn[key] = now
            out.append({**self._popup(a), "why": "changed"})
        return out

    def calling(self, now):
        """A call was shown within CALL_SOUND of `now`: the phone's sound is silent here while it is."""
        return self.call_at is not None and now - self.call_at < CALL_SOUND

    def _call_slot(self, pkg):
        """A call may show through a pause or Do Not Disturb: CALL_SHOWN a minute per app, then the ordinary rules."""
        shown = [t for t in self.calls_shown.get(pkg, []) if t > self.now - 60]
        if len(shown) >= CALL_SHOWN:
            self.calls_shown[pkg] = shown
            return False
        self.calls_shown[pkg] = shown + [self.now]
        while len(self.calls_shown) > 200:          # apps are few; a phone that names many is kept to the newest
            del self.calls_shown[next(iter(self.calls_shown))]
        return True

    def _popup(self, a):
        head = a["app"] if not a["title"] or a["title"] == a["app"] else f"{a['app']} \u00b7 {a['title']}"
        body = a["text"] if len(a["text"]) <= POPUP_BODY else a["text"][:POPUP_BODY - 1] + "\u2026"
        head, body = no_shell_code(card_text(head)), no_shell_code(card_text(body))
        mark = self._mark(a)
        app_cmd = None
        if a["open"] and not a["code"] and self.open_command is not None:
            app_cmd = self.open_command(a["id"], mark)
        buttons = []
        if a["secret"]:
            buttons.append({"label": "Copy code", "cmd": ["alert", "code", a["id"]]})
        if a["reply"]:
            buttons.append({"label": "Reply", "cmd": ["alert", "show", a["id"]]})
        elif a["open"]:
            # the version this card shows: a card of an older version says so instead of opening the newer one
            cmd = app_cmd or ["alert", "open", a["id"], *([mark] if mark else [])]
            buttons.append({"label": "Open", "cmd": cmd})
        kind = "code" if a["code"] else "reply" if a["reply"] else "plain"
        replace = a["id"] in self.shown
        self.shown.add(a["id"])
        # a card's own click: the panel on a reply, nothing for a code (its copy is a button only), else the first button
        if a["secret"]:
            click = False
        elif app_cmd is not None:
            click = app_cmd
        elif a["reply"]:
            click = ["alert", "show", a["id"]]
        else:
            click = True
        return {"do": "popup", "key": a["id"], "pkg": a["pkg"], "icon": a["icon"], "headline": head, "body": body,
                "buttons": buttons, "timeout_ms": TIMEOUT_MS[kind], "replace": replace, "bypass": a["call"],
                "tell": self._marks([a["id"]]), "click": click}

    def popup(self, key, body, buttons, app_name=None, headline=None, bypass=False, timeout_ms=None, replace=None,
              click=True):
        """A pop-up of a part (a file that waits, a shared folder, a call): its own text and buttons. Its headline
        is the phone's unless the part names another; `click` False makes a click on the card itself do nothing."""
        if replace is None:
            replace = key in self.shown
        self.shown.add(key)
        head = common.PHONE["name"] if headline is None else headline
        return {"do": "popup", "key": key, "icon": None, "headline": no_shell_code(card_text(head)),
                "body": no_shell_code(card_text(body)), "buttons": buttons,
                "timeout_ms": TIMEOUT_MS["plain"] if timeout_ms is None else timeout_ms,
                "replace": replace is True, "bypass": bypass is True, "transient": False, "tell": {},
                "app_name": app_name, "click": click}

    def _summary(self, ids, what):
        live = [self.items[i] for i in ids if i in self.items]
        live = [a for a in live if a["pkg"] not in self.silenced and not (a["ongoing"] or a["own"] or a["held"])]
        self._tell(set(ids) - {a["id"] for a in live})         # these are on no card, now or later
        if not live:
            return []
        apps = {}
        for a in live:
            apps[a["app"]] = apps.get(a["app"], 0) + 1
        body = ", ".join(f"{name} {n}" if n > 1 else name for name, n in sorted(apps.items(), key=lambda x: -x[1]))
        replace = "summary" in self.shown
        self.shown.add("summary")
        return [{"do": "popup", "key": "summary", "headline": plural(len(live), what),
                 "body": no_shell_code(card_text(body[:200])),
                 "buttons": [], "timeout_ms": TIMEOUT_MS["summary"], "replace": replace,
                 "what": what, "tell": self._marks([a["id"] for a in live])}]

    def _release(self):
        """One pop-up for everything that waited, once nothing holds it back."""
        if not self.waiting or self.locked or self.quiet or self._paused():
            return []
        ids, away = list(self.waiting), "away" in self.waiting.values()
        self.waiting = {}
        out = self._summary(ids, "while you were away" if away else "waiting")
        if self.overflow:                       # the ones that went past TRACKED_MAX are not counted, only known to be there
            out = [{**d, "headline": f"More than {TRACKED_MAX} alerts {'while you were away' if away else 'waiting'}"}
                   for d in out]
            self.overflow = 0
        return out

    def _drop(self, key):
        a = self.items.pop(key, None)
        if a:
            self.left[a["k"]] = time.monotonic()
            while len(self.left) > 50:
                del self.left[next(iter(self.left))]
        self.waiting.pop(key, None)
        self.away.discard(key)
        self.redraw.pop(key, None)
        self.drawn.pop(key, None)
        if key in self.shown:
            self.shown.discard(key)
            return [{"do": "close", "key": key}]
        return []

    def _leave(self, key, now):
        """The alert is no longer on the phone. A row with a reply on its way, or one that was not sent, stays
        for a while: the panel keeps the user's text only as long as there is a row for it."""
        a = self.items.get(key)
        if not a or not (a["held"] or a["unsent"] or a["status"] == "sending"):
            return self._drop(key)
        if a["held"]:
            return []
        a["held"], a["open"], a["clear"] = now + HELD_LIFE, False, True
        self.waiting.pop(key, None)
        self.away.discard(key)
        if key not in self.shown:
            return []
        self.shown.discard(key)
        return [{"do": "close", "key": key}]

    def _gone(self, n, now):
        if _number(n, 2 ** 31) is None:
            return []
        return self._leave(f"{self.boot}:{n}", now) + [{"do": "publish"}]

    def _synced(self, ids, now):
        self.syncing = False
        here = {f"{self.boot}:{n}" for n in ids if _number(n, 2 ** 31) is not None} if isinstance(ids, list) else None
        out = []
        if here is not None:
            stale = [k for k in self.items if k not in here]
            # after the app restarts its numbers start again: the same alert is not news, if it was told
            same = {self.items[k]["k"] for k in stale if self.items[k]["ongoing"] or self.items[k]["k"] in self.told}
            self.away = {k for k in self.away if k in self.items and self.items[k]["k"] not in same}
            # and what was waiting to be told of is still waiting, under its new number
            renumbered = {self.items[k]["k"]: k for k in self.items if k in here}
            for k in stale:
                if k in self.waiting and self.items[k]["k"] in renumbered:
                    self.waiting[renumbered[self.items[k]["k"]]] = self.waiting[k]
            for k in stale:
                out += self._leave(k, now)
        away, self.away = self.away, set()
        # after a restart of the service everything looks new: what was told before it is not
        away = {k for k in away if k in self.items and self.items[k]["k"] not in self.told}
        if away:
            if self._paused():
                self._tell(away)
            elif self.locked or self.quiet:
                self.waiting.update({k: "away" for k in away})
            else:
                out += self._summary(away, "while you were away")
        return out + [{"do": "publish"}]

    # ---------- what this computer is doing

    def set_locked(self, locked):
        was, self.locked = self.locked, locked is not False
        out = []
        if self.locked and not was:
            out = [{"do": "close", "key": k} for k in sorted(self.shown)]
            self.shown.clear()
        return out + self._release() + [{"do": "publish"}]

    def set_quiet(self, quiet):
        self.quiet = bool(quiet)
        return self._release()

    def set_codes(self, on):
        """The switch `codes`. Off: what is kept of a code's alert goes at once, and no code can be copied."""
        self.codes = bool(on)
        for a in self.items.values():
            if a["code"] and not self.codes:
                a["secret"], a["title"], a["text"] = None, LOGIN_CODE, ""
        return [{"do": "publish"}]

    def pause(self, how, now=None):
        now = time.time() if now is None else now
        if isinstance(how, int):                 # `alerts pause N`: the moment it ends, 30 s to 24 h 1 min ahead
            if not 30 <= how - now <= 86460:
                return [], PAUSE_LONG if how - now > 60 else PAUSE_PAST
            until = how
        else:
            until = {"1h": int(now) + 3600, "tomorrow": tomorrow_morning(now), "always": "resume"}.get(how)
        if until is None:
            return []
        self._tell(list(self.waiting))
        self.paused_until, self.waiting = until, {}
        return [{"do": "save"}, {"do": "publish"}]

    def resume(self):
        self.paused_until = None
        return [{"do": "save"}, {"do": "publish"}] + self._release()

    def silence(self, pkg, on):
        pkg = clean(pkg, PKG_MAX)
        out = []
        if on and pkg:
            names = [a["app"] for a in self.items.values() if a["pkg"] == pkg]
            self.silenced[pkg] = names[-1] if names else self.silenced.get(pkg, pkg)
            for key, a in self.items.items():
                if a["pkg"] == pkg:
                    self.waiting.pop(key, None)
                    if key in self.shown:
                        self.shown.discard(key)
                        out.append({"do": "close", "key": key})
        else:
            self.silenced.pop(pkg, None)
        return out + [{"do": "save"}, {"do": "publish"}]

    def tick(self, now=None):
        """Call at next_tick(): replies that got no confirmation, and a pause that ran out."""
        now = time.time() if now is None else now
        out = []
        for rid, waiting in list(self.pending.items()):
            alert, deadline, verb = waiting[:3]
            if verb == "open" and deadline is not None and now >= deadline:
                del self.pending[rid]       # a late answer opens nothing: the user has moved on
                self.opening.pop(alert, None)
                out.append({"do": "say", "text": NO_ANSWER})
            if verb == "reply" and deadline is not None and now >= deadline:
                waiting[1] = None           # a late confirmation still counts; nothing is sent again
                if alert in self.items:
                    self.items[alert]["status"] = "unconfirmed"
                out += [{"do": "say", "text": SENT_Q}, {"do": "publish"}]
        out += self._redraws(now)
        if self.waiting and not self.locked and not self.quiet and not self._paused():
            self.burst = [t for t in self.burst if t > now - BURST_WINDOW]
            self.changes = [t for t in self.changes if t > now - CHANGE_WINDOW]
            self.calm = self._room_at(now)
            if self.calm is None:
                out += self._release()
        for key in [k for k, a in self.items.items() if a["held"] and now >= a["held"]]:
            out += self._drop(key) + [{"do": "publish"}]
        if isinstance(self.paused_until, int) and now >= self.paused_until:
            self.paused_until = None
            out += [{"do": "save"}, {"do": "publish"}] + self._release()
        return out

    def next_tick(self):
        times = [p[1] for p in self.pending.values() if p[1] is not None]
        times += list(self.redraw.values())
        if self.waiting and self.calm is not None:
            times.append(self.calm)
        times += [a["held"] for a in self.items.values() if a["held"]]
        if isinstance(self.paused_until, int):
            times.append(self.paused_until)
        return min(times) if times else None

    # ---------- the user's commands: (decisions, sentence); the sentence is "" when accepted

    def _request(self, key, verb, now, deadline=None, boot=None, slot=None, content=None, **more):
        rid = secrets.token_hex(16)
        self.pending[rid] = [key, deadline, verb, slot, content]
        while len(self.pending) > 100:
            del self.pending[next(iter(self.pending))]
        # the start id of the alert itself, never the present one: after a restart the same number is another alert
        boot = boot or key.rsplit(":", 1)[0]
        return [{"do": "send", "message": {"id": rid, "do": verb, "boot": boot, **more}}]

    @staticmethod
    def _mark(a):
        """Which version of which chat a row shows. The panel hands it back with a command."""
        return None if a["ver"] is None else f"{a['ver']}.{a['chat']}"

    @staticmethod
    def _parse(seen):
        ver, dot, chat = seen.partition(".") if isinstance(seen, str) else ("", "", "")
        return (int(ver), chat) if dot and re.fullmatch("[0-9]{1,9}", ver) else None

    def _shown(self, a, seen=None):
        """(version, chat) as the user was shown the row: what they sent back, or else what was last
        handed out to be shown; None when it never was."""
        if seen is None:
            seen = self._mark(a) if self.published is None else self.published.get(a["id"])
        return self._parse(seen)

    def reply(self, alert, text, now=None, seen=None):
        """`seen` is the row's "seen" as it was when the reply field was opened. Without it nothing is sent: what
        is on the row now may be another chat than the one the user read."""
        now = time.time() if now is None else now
        a = self.items.get(alert)
        text = clean(text, TEXT_MAX)
        if a and a["held"]:
            return [], CHANGED
        if not a:
            return [], GONE
        if "reply" not in self.can:
            return [], OLD_APP
        if not a["reply"]:
            return [], CANNOT
        if not text:
            return [], WRITE_FIRST
        if self.boot is None:
            return [], NO_PHONE
        was = self._parse(seen)
        if was is None or a["ver"] is None or was[1] != a["chat"] or was[0] > a["ver"]:
            return [], CHANGED
        slot = (a["chat"] or alert, text)
        if self.recent.get(slot, 0) > now:
            return [], REPEATED
        if a["status"] == "sending":
            return [], "Still sending the last reply."
        self.recent = {k: t for k, t in self.recent.items() if t > now}
        self.recent[slot] = now + REPEAT_LIMIT
        a["status"] = "sending"
        return self._request(alert, "reply", now, now + REPLY_LIMIT, slot=slot, content=self._content(a),
                             alert=a["n"], text=text, chat=was[1], ver=was[0]) + [{"do": "publish"}], ""

    def clear(self, alert=None, now=None, seen=None):
        """One alert, or all with None. `seen` is what the panel showed when it was asked: the row's "seen", or
        for all, {id: seen} of the rows there; without it, what was last handed out to be shown. The list
        changes when the phone says `gone`."""
        now = time.time() if now is None else now
        a = self.items.get(alert)
        if alert is not None and a and a["held"]:           # it is not on the phone: only the row goes
            return self._drop(alert) + [{"do": "publish"}], ""
        if alert is not None and not (a and a["clear"]):
            return [], GONE
        held = []
        if alert is None:
            for key in [k for k, x in self.items.items() if x["held"] and (seen is None or k in seen)]:
                held += self._drop(key) + [{"do": "publish"}]
        if self.boot is None:
            return held, NO_PHONE
        boots = {}                                          # rows of an earlier start are still listed
        for key, x in self.items.items() if alert is None else [(alert, a)]:
            was = self._shown(x, seen if alert is not None or seen is None else seen.get(key, ""))
            if x["clear"] and was:                          # the phone clears only that version of it
                boots.setdefault(key.rsplit(":", 1)[0], []).append([x["n"], was[0]])
        if alert is not None and not boots:
            return [], LOOK_AGAIN
        for boot, pairs in boots.items():
            held += self._request(alert, "clear", now, boot=boot, alerts=pairs)
        return held, ""

    def open(self, alert, now=None, seen=None):
        now = time.time() if now is None else now
        a = self.items.get(alert)
        if not a or not a["open"]:
            return [], GONE
        if self.boot is None:
            return [], NO_PHONE
        if self.locked:                     # nothing is sent to the phone from a locked computer
            return [], UNLOCK_VERB["open"]
        was = self._shown(a, seen)
        if not was:
            return [], LOOK_AGAIN
        if self.opening.get(alert, 0) > now:
            return [], ""                   # a double click opens once
        self.opening = {k: t for k, t in self.opening.items() if t > now}
        self.opening[alert] = now + OPEN_AGAIN
        return self._request(alert, "open", now, now + OPEN_LIMIT, alert=a["n"], ver=was[0], chat=was[1]), ""

    def window(self, alert, seen=None):
        """The checks of open() for an app window: (what the bridge is asked to open, or None; sentence, "" if ok)."""
        a = self.items.get(alert)
        if self.locked:
            return None, UNLOCK
        if not a or not a["open"]:
            return None, GONE
        if self.boot is None:
            return None, NO_PHONE
        was = self._shown(a, seen)
        if not was or was[1] != a["chat"]:
            return None, LOOK_AGAIN
        if not re.fullmatch(PACKAGE, a["pkg"]):
            return None, NO_OPEN
        return {"alert": a["id"], "seen": f"{was[0]}.{was[1]}", "package": a["pkg"]}, ""

    def copy(self, alert):
        """The login code of an alert, for the clipboard: only while `codes` is on and the code is kept."""
        a = self.items.get(alert)
        if self.locked:
            return [], UNLOCK_VERB["copy"]
        if not a or not a["secret"]:
            return [], NO_CODE
        return [{"do": "copy", "text": a["secret"], "clear_after": CODE_LIFE}], ""

    def answer(self, message, now=None):
        """The app's {"re": id, "ok": ...}."""
        now = time.time() if now is None else now
        waiting = self.pending.pop(message.get("re"), None)
        if not waiting:
            return []
        alert, _, verb, slot, content = waiting
        ok, error = message.get("ok") is True, message.get("error")
        if verb == "open":
            if ok:                          # the phone was asked to open it: now its window
                # Whether it is open ("seen") the phone knows only from apps that take their alert away at once;
                # many keep it. Nothing is said then: the window that comes up shows it. A start that Android
                # blocked is an error, below, and a locked phone has its own sentence.
                return [{"do": "window", "locked": message.get("locked") is True}]
            self.opening.pop(alert, None)
            if error == "repeat":
                return []
            said = {"changed": LOOK_AGAIN, "gone": GONE, "blocked": BLOCKED_OPEN}.get(error, NO_OPEN)
            return [{"do": "say", "text": said}]
        if verb != "reply":
            return [] if ok else [{"do": "say", "text": LOOK_AGAIN if error == "changed" else GONE}]
        a = self.items.get(alert)
        if ok:
            self.recent[slot] = now + REPEAT_LIMIT
            if a:
                a["sent"] += 1              # the panel drops its copy of the text only now
                a["unsent"] = False
                a["status"] = "sent" if self._content(a) == content else None   # something newer is there to read
                if a["held"]:
                    return self._drop(alert) + [{"do": "publish"}]
            return [{"do": "publish"}]
        if error == "repeat":               # the phone had this one before: whether it went, it doesn't say
            if a:
                a["status"] = "unconfirmed"
            return [{"do": "say", "text": SENT_Q}, {"do": "publish"}]
        self.recent.pop(slot, None)         # not sent, so it may be tried again
        if a:
            a["status"] = None              # the phone says it did not send it
            a["unsent"] = True
        return [{"do": "say", "text": CHANGED if error == "changed" else NOT_SENT}, {"do": "publish"}]

    # ---------- for the state file

    def unread(self):
        return sum(1 for a in self.items.values()
                   if a["pkg"] not in self.silenced and not (a["ongoing"] or a["own"] or a["held"]))

    def state(self):
        """The alert keys of state.json. While locked, no alert and no silenced app name is in it at all; a login code
        is never in it."""
        rows = []
        if not self.locked:
            keep = ("id", "pkg", "app", "title", "text", "when", "code", "reply", "clear", "open", "status", "sent")
            newest = sorted(self.items.values(), key=lambda a: (a["when"] or 0, a["n"]), reverse=True)
            size = 0
            for a in newest[:LISTED_MAX]:
                row = {k: a[k] for k in keep}
                if a["code"]:
                    row["title"], row["text"] = (f"A login code from {a['app']}" if self.codes else LOGIN_CODE), ""
                row["seen"] = self._mark(a)
                length = len(json.dumps(row))
                if size + length > STATE_MAX:
                    row["text"] = row["text"][:120]
                    length = len(json.dumps(row))
                    if size + length > STATE_MAX:
                        break
                size += length
                rows.append(row)
        self.published = {row["id"]: row["seen"] for row in rows}
        return {"alerts": rows, "unread": self.unread(), "paused_until": self.paused_until,
                "silenced": [] if self.locked else self.settings()["silenced"]}

    def settings(self):
        """What must survive a restart. No alert content."""
        return {"paused_until": self.paused_until,
                "silenced": [{"pkg": p, "app": n} for p, n in sorted(self.silenced.items())]}


class Part(parts.Part):
    """The alerts' commands, and the pop-up that a part of the service asks for."""
    COMMANDS = ("alert", "alerts", "silence")

    def names(self):
        app = self.svc.part("alerting")
        if app is not None and app.out():             # left out at setup: nothing about alerts is offered
            return []
        return ["pause"] + (["replies"] if self.svc.option("replies") else [])

    def popup(self, key, body, buttons, app_name=None, headline=None, bypass=False, timeout_ms=None, replace=None,
              click=True):
        """A pop-up with its buttons, for a part (a file that waits, a call card): the alerts' card, drawn with the
        rest. Never while the computer is locked; `click` False makes a click on the card itself do nothing."""
        if self.svc.locked() is not False:
            return
        app = self.svc.part("alerting")
        if app is not None:
            app.show_card(app.model.popup(key, body, buttons, app_name=app_name, headline=headline, bypass=bypass,
                                          timeout_ms=timeout_ms, replace=replace, click=click))

    def close(self, key):
        """Take one card down. Nothing while locked, or when none of that key stands."""
        if self.svc.locked() is not False:
            return
        app = self.svc.part("alerting")
        if app is not None:
            app.popups.close(key)

    def show_panel(self):
        """Summon the bar's panel. False while locked."""
        if self.svc.locked() is not False:
            return False
        app = self.svc.part("alerting")
        if app is not None:
            app.summon()
        return True

    def covering(self):
        """True while one of our cards is on the screen: drawn, and not taken down."""
        app = self.svc.part("alerting")
        return app is not None and app.popups.showing()

    def command(self, cmd, said):
        app = self.svc.part("alerting")
        if app is None:
            return False, NO_PHONE
        if app.out() and (cmd[0] == "silence" or cmd[:2] in (["alerts", "pause"], ["alerts", "resume"])):
            return False, LEFT_OUT
        model, locked = app.model, app.model.locked
        match cmd:
            # a command may carry what the panel showed (the row's "seen"), taken from it, never from here
            case ["alert", ("reply" | "open" | "clear") as verb, _, *_] if locked:
                return False, UNLOCK_VERB[verb]
            case ["alert", "show", _, *_] | ["alerts", "clear", _, *_] if locked:
                return False, UNLOCK
            case ["alert", "code", _, *_] if locked:
                return False, UNLOCK_VERB["copy"]
            case ["alert", "reply", i, *seen] if len(seen) <= 1:
                if not isinstance(said, str):
                    return False, WRITE_FIRST
                if len(said) > TEXT_MAX:
                    return False, TOO_LONG
                sentence = app.apply(model.reply, i, said, None, *seen)
                if not sentence:
                    app.counts["replies"] += 1
                    app.tried[i] += 1
                    app.publish_soon()
            case ["alert", ("code" | "copy"), i]:
                sentence = app.apply(model.copy, i)
            case ["alert", "clear", i, *seen] if len(seen) <= 1:
                sentence = app.apply(model.clear, i, None, *seen)
            case ["alerts", "clear", *rows] if len(rows) % 2 == 0:       # ID SEEN of each row shown
                sentence = app.apply(model.clear, None, None, dict(zip(rows[::2], rows[1::2])) if rows else None)
            case ["alert", "open", i, *seen] if len(seen) <= 1:
                sentence = app.apply(model.open, i, None, *seen)
                if sentence:                # a refusal is said too: a pop-up's button has no panel to show it
                    app.say(sentence)
            case ["alert", "show", i]:
                if i not in model.items:
                    return False, GONE
                app.show_panel(i)
                return True, ""
            case ["alerts", "pause", ("1h" | "tomorrow" | "always") as how]:
                sentence = app.apply(model.pause, how)
            case ["alerts", "pause", n] if n.isascii() and n.isdigit() and 9 <= len(n) <= 11:
                sentence = app.apply(model.pause, int(n))
            case ["alerts", "resume"]:
                sentence = app.apply(model.resume)
            case ["silence", pkg, ("on" | "off") as v]:
                sentence = app.apply(model.silence, pkg, v == "on")
            case _:
                return False, "That command wasn't understood."
        return not sentence, sentence
