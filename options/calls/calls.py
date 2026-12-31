# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Calls on the phone: what is ringing, what the person may do about it, and what the link says.

  CallRules  the rules. No network, no files, no programs run.
  Calls      the service makes one of: it listens to the hands-free link (org.pipewire.Telephony), carries out what
             the rules ask of that link, and hands every other decision to the option.

Decisions handed to the option:
  {"do": "popup", "key", "headline", "body", "app_name", "buttons", "timeout_ms", "replace", "bypass"}
  {"do": "close", "key"}      {"do": "publish"}      {"do": "say", "text"}      {"do": "panel"}

Answering here stays out: call sound is refused at all times (RejectSCO true), and no Answer, HoldAndAnswer,
Activate or mute call is ever made. Nothing here hangs up a call because a link, a lock or a program went away.
No caller name or number is ever logged.
"""
import asyncio
import contextlib
import re
import secrets
import time

import alerts
import common
from . import TEXT
from .guard import Bus, DBusError, Variant, session_address

PHONE_PACKAGES = {"com.samsung.android.dialer", "com.samsung.android.incallui", "com.google.android.dialer",
                  "com.android.dialer", "com.android.incallui", "com.android.server.telecom"}
PAIR = 10.0          # the app's call alert and the link's call are the same one if this close together
HOLD = 2.0           # with the link up, an alert waits this long for the link to name the call
REVIVE = 3.0         # an app's "ongoing call" alert right after its "incoming" one is the same call
CARD_MS = 30000
NAME_MAX = 80
ANSWER_HERE = False

RINGING = ("incoming", "waiting")
AUDIO = ("pending", "active")


def digits(text):
    """The digits of something that is a number and nothing else, else ""."""
    return re.sub(r"\D", "", text) if re.fullmatch(r"[+\d\s().\-]{3,}", text or "") else ""


def same_number(a, b):
    a, b = digits(a), digits(b)
    return bool(a and b) and (a == b or min(len(a), len(b)) >= 7 and a[-7:] == b[-7:])


class Call:
    def __init__(self, cid, now):
        self.id, self.since = cid, now
        self.path = self.hfp = None         # the link's call object and its state
        self.number = self.name = ""
        self.apps = {}                      # the app's alert number -> title
        self.title = self.app = ""
        self.chat = False                   # a chat app's call: never paired with the link
        self.answered = False               # app only: the phone replaced "incoming" with "ongoing"
        self.pending = None                 # until when it waits, unshown, for the link
        self.dismissed = False              # "Answer on phone": no more pop-up
        self.popped = None                  # what the pop-up last said

    def ringing(self):
        if self.path:
            return self.hfp in RINGING
        return not self.answered

    def shown_name(self):
        return self.title or self.name or self.number


class CallRules:
    def __init__(self, locked=True, note=None):
        self.locked = locked is not False
        self.calls = {}                     # id -> Call, oldest first
        self.up = False                     # the hands-free link
        self.spent = set()                  # alert numbers that belonged to a call that is over
        self.ended = (-1e9, "")             # when an app-only call last went away, and whose it was
        self.unclean = -1e9                 # when a call vanished without having ended
        self.published = None
        self.closing = []
        self.note = note or (lambda event, code: common.log("option_note", "calls", event, code))

    def _note(self, code):
        self.note("call", code)

    # ---------- inputs

    def set_locked(self, locked, now=None):
        self.locked = locked is not False
        return self._sync()

    def link(self, up, now=None):
        now = time.monotonic() if now is None else now
        out = []
        if up == self.up:
            return out
        self.up = up
        if not up:
            for c in [c for c in self.calls.values() if c.path]:
                self._end(c, now)
            self.unclean = -1e9
        return out + self._sync()

    def hfp(self, path, props, now=None):
        """One call object of the link: its properties (all of them), or None when it is gone."""
        now = time.monotonic() if now is None else now
        call = next((c for c in self.calls.values() if c.path == path), None)
        if props is None:
            if call:
                if call.hfp != "disconnected":
                    self.unclean = now
                self._end(call, now)
            return self._sync()
        state = str(props.get("State", ""))
        number = alerts.clean(props.get("LineIdentification"), 40)
        name = alerts.clean(props.get("Name"), NAME_MAX)
        if not call:
            if state == "disconnected":
                return []
            call = next((c for c in reversed(list(self.calls.values()))
                         if not c.path and not c.chat and now - c.since <= PAIR and self._fits(c.title, number)), None)
            if not call:
                call = self._new(now)
            call.path, call.pending = path, None
        call.hfp, call.number, call.name = state, number, name
        # an alert that arrived before the number can be matched now
        for other in [c for c in self.calls.values() if c.pending and same_number(c.title, number)]:
            self._merge(other, call)
        return self._sync()

    def app(self, message, now=None):
        """One message of the phone's app: an alert, or `gone`."""
        now = time.monotonic() if now is None else now
        if not isinstance(message, dict):
            return []
        n = message.get("n")
        if not isinstance(n, int) or isinstance(n, bool):
            return []
        if message.get("type") == "gone":
            self.spent.discard(n)
            call = next((c for c in self.calls.values() if n in c.apps), None)
            if call:
                del call.apps[n]
                if not call.apps and not call.path:
                    self._end(call, now)
            return self._sync()
        if message.get("type") != "alert" or message.get("category") != "call" or n in self.spent:
            return []
        pkg = alerts.clean(message.get("pkg"), alerts.PKG_MAX)
        title = alerts.clean(message.get("title"), NAME_MAX)
        chat = pkg not in PHONE_PACKAGES
        call = next((c for c in self.calls.values() if n in c.apps), None)
        if call:
            if title and call.title == call.apps[n]:
                call.title = title
            call.apps[n] = title
            return self._sync()
        if not chat:
            linked = [c for c in self.calls.values() if c.path]
            target = next((c for c in reversed(linked) if same_number(title, c.number)), None) or next(
                (c for c in reversed(linked) if not c.title and now - c.since <= PAIR and self._fits(title, c.number)),
                None)
            if target:
                target.apps[n] = title
                target.title = target.title or title
                return self._sync()
        call = self._new(now)
        call.apps[n], call.title, call.chat = title, title, chat
        call.app = alerts.clean(message.get("app"), alerts.APP_MAX)
        call.answered = now - self.ended[0] <= REVIVE and self.ended[1] == pkg
        call.pkg = pkg
        if self.up and not chat:
            call.pending = now + HOLD
        return self._sync()

    def app_lost(self, now=None):
        """The app's connection is gone: alerts can no longer say that a call ended."""
        now = time.monotonic() if now is None else now
        for c in list(self.calls.values()):
            c.apps.clear()
            if not c.path:
                self._end(c, now)
        self.spent.clear()
        return self._sync()

    def tick(self, now=None):
        now = time.monotonic() if now is None else now
        for c in [c for c in self.calls.values() if c.pending is not None and now >= c.pending]:
            linked = [x for x in self.calls.values() if x.path]
            if linked:                     # the "ongoing call" alert of a call the link already has
                self._merge(c, linked[-1])
            else:
                c.pending = None
        return self._sync()

    def next_tick(self):
        times = [c.pending for c in self.calls.values() if c.pending is not None]
        return min(times) if times else None

    # ---------- the person's commands: (decisions, sentence); "" means accepted

    def command(self, cid, verb, now=None):
        if self.locked:
            self._note("locked")
            return [], TEXT["locked"]
        if verb == "answer-here":
            return [], TEXT["no_answer"]
        if verb in ("mute", "unmute"):
            return [], TEXT["on_phone"]
        if verb not in ("show", "answer-phone", "decline", "hangup"):
            return [], "That command wasn't understood."
        call = self.calls.get(cid)
        if not call or call.pending is not None:
            return [], TEXT["ended"]
        ringing = call.ringing()
        linked = bool(call.path) and self.up

        def hfp(op, **more):
            return {"do": "hfp", "op": op, "call": cid, **more}

        if verb == "show":
            return [{"do": "panel"}], ""
        if verb == "answer-phone":
            if not ringing:
                return [], ""
            call.dismissed = True           # the phone goes on ringing; nothing is done to the call
            self._note("answer")
            return self._sync(), ""
        if verb == "decline":
            if not ringing:
                return [], TEXT["not_ringing"]
            if not linked:
                return [], TEXT["no_decline"]
            call.dismissed = True
            self._note("decline")
            return [hfp("decline")] + self._sync(), ""
        if verb == "hangup":
            if not linked:
                return [], TEXT["no_hangup"]
            self._note("hangup")
            return [hfp("decline" if ringing else "hangup")], ""
        return [], "That command wasn't understood."

    # ---------- for the state file

    def current(self):
        seen = [c for c in self.calls.values() if c.pending is None]
        ringing = [c for c in seen if c.ringing()]
        if ringing:
            return ringing[-1]
        return next((c for c in seen if c.hfp == "active"), seen[-1] if seen else None)

    def state(self):
        """The `calls` key of state.json. While locked there is none."""
        c = None if self.locked else self.current()
        if not c:
            return None
        number = digits(c.number)
        return {"id": c.id, "name": c.shown_name() or number, "number": number,
                "state": "ringing" if c.ringing() else "active", "where": "phone",
                "muted": False, "can_answer_here": ANSWER_HERE,
                "answered_on_phone": bool(c.dismissed),
                "second": bool(c.path and c.hfp == "waiting")}

    def live(self):
        return any(c.path for c in self.calls.values())

    # ---------- inside

    def _fits(self, title, number):
        """An alert title can belong to a call with this number (a name always can)."""
        return not digits(title) or not digits(number) or same_number(title, number)

    def _new(self, now):
        c = Call(secrets.token_hex(4), now)
        self.calls[c.id] = c
        while len(self.calls) > 8:
            self._end(next(iter(self.calls.values())), now)
        self._note("ring")
        return c

    def _merge(self, src, dst):
        dst.apps.update(src.apps)
        dst.title = dst.title or src.title
        self.calls.pop(src.id, None)

    def _end(self, call, now):
        self.calls.pop(call.id, None)
        if call.path:
            self.spent.update(call.apps)     # its alert may linger; it is not a new call
        else:
            self.ended = (now, getattr(call, "pkg", ""))
        if call.popped:
            self.closing.append({"do": "close", "key": "call:" + call.id})
        self._note("end")

    def _card(self, c):
        name = c.shown_name() or TEXT["unknown"]
        if c.path:
            body = TEXT["second"] if c.hfp == "waiting" else TEXT["incoming"]
            if c.number and c.number != name:
                body += " \u00b7 " + c.number
        else:
            body = f"{c.app} call on your phone" if c.chat and c.app else TEXT["call_phone"]
        buttons = [(TEXT["open"], "show")]         # first: a stray click only opens the panel
        if c.path and self.up:
            if c.ringing():
                buttons += [(TEXT["answer_phone"], "answer-phone"), (TEXT["decline"], "decline")]
            else:
                buttons += [(TEXT["hangup"], "hangup")]
        elif c.ringing():
            buttons += [(TEXT["answer_phone"], "answer-phone")]
        return (alerts.argument(name), alerts.card_text(body), tuple(buttons))

    def _sync(self):
        """The pop-ups to raise or take down, and whether the state file must be written again."""
        out, self.closing = self.closing, []
        for c in self.calls.values():
            want = c.pending is None and c.ringing() and not c.dismissed and not self.locked
            if want:
                card = self._card(c)
                if card != c.popped:
                    head, body, buttons = card
                    out.append({"do": "popup", "key": "call:" + c.id, "headline": head, "body": body,
                                "app_name": None, "timeout_ms": CARD_MS, "replace": c.popped is not None,
                                "bypass": True,
                                "buttons": [{"label": label, "cmd": ["call", c.id, verb]} for label, verb in buttons]})
                    c.popped = card
            elif c.popped:
                out.append({"do": "close", "key": "call:" + c.id})
                c.popped = None
        state = self.state()
        if state != self.published:
            self.published = state
            out.append({"do": "publish"})
        return out


# ------------------------------------------------------------------------------------- the hands-free link

SERVICE, ROOT = "org.pipewire.Telephony", "/org/pipewire/Telephony"
AG = "org.pipewire.Telephony.AudioGateway1"
TRANSPORT = "org.pipewire.Telephony.AudioGatewayTransport1"
CALL = "org.pipewire.Telephony.Call1"
PROPS, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"


class Calls:
    """The option makes one and calls start(), set_locked(), app(), app_disconnected(), command(), state(),
    needs() and stop().

    deliver(list)  the decisions for the option
    address        the phone, "AA:BB:..": no other device's calls are touched
    linked(up)     optional: told when the hands-free link comes and goes (Guard.link)
    """

    def __init__(self, deliver, address=None, session=None, locked=True, linked=None, note=None, log=None,
                 times=None):
        self.note = note or (lambda event, code: common.log("option_note", "calls", event, code))
        self.rules = CallRules(locked, note=self.note)
        self.deliver, self.linked = deliver, linked
        self.address = address.upper() if address else None
        self.session = session or session_address()
        self.bus = None
        self.ag = None                  # the link's object path
        self.ag_address = ""
        self.transport = "idle"
        self.props = {}                 # call path -> properties
        self.rule_missing = False
        self.opened = asyncio.Event()
        self.busy = asyncio.Lock()      # one action on the link at a time
        self.tasks = set()
        self.timer = None

    # ---------- the option's side

    async def start(self):
        self.bus = await Bus(self.session).connect()
        self.bus.handlers.append(self._signal)
        await self.bus.add_match(f"type='signal',sender='{SERVICE}'")
        await self.bus.add_match(f"type='signal',sender='org.freedesktop.DBus',member='NameOwnerChanged',"
                                 f"arg0='{SERVICE}'")
        await self._snapshot()

    async def stop(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        for t in list(self.tasks):
            t.cancel()
        await self._release()
        if self.bus:
            self.bus.close()
            self.bus = None

    def set_locked(self, locked):
        self._apply(self.rules.set_locked(locked))
        if locked is not False:
            self._spawn(self._release())

    def app(self, message):
        self._apply(self.rules.app(message))

    def app_disconnected(self):
        self._apply(self.rules.app_lost())

    def command(self, cmd):
        """["call", id, verb] -> (ok, sentence), at once."""
        if len(cmd) != 3 or cmd[0] != "call":
            return False, "That command wasn't understood."
        decisions, sentence = self.rules.command(cmd[1], cmd[2])
        self._apply(decisions)
        return not sentence, sentence

    def state(self):
        return self.rules.state()

    def needs(self):
        if self.rule_missing:
            return {"code": "sound_rule_missing", "text": TEXT["rule_missing"], "action": "setup",
                    "label": "Set up"}
        return None

    # ---------- carrying out

    def _spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self._done)
        return t

    def _done(self, t):
        self.tasks.discard(t)
        if not t.cancelled() and t.exception():
            self.note("call", "failed")

    def _apply(self, decisions):
        rest = []
        for d in decisions:
            if d["do"] == "hfp":
                self._spawn(self._act(d))
            else:
                rest.append(d)
        if rest:
            try:
                self.deliver(rest)
            except Exception:
                self.note("call", "failed")
        if self.timer:
            self.timer.cancel()
            self.timer = None
        at = self.rules.next_tick()
        if at is not None:
            self.timer = asyncio.get_running_loop().call_later(max(0, at - time.monotonic()) + 0.01,
                                                               lambda: self._apply(self.rules.tick()))

    def _say(self, text):
        if not self.rules.locked:
            self._apply([{"do": "say", "text": text}])

    async def _call(self, path, interface, member, signature="", *args):
        return await self.bus.call(SERVICE, path, interface, member, signature, *args, timeout=6)

    async def _reject(self, value=True):
        if self.ag and self.bus:
            with contextlib.suppress(DBusError, OSError):
                await self._call(self.ag, PROPS, "Set", "ssv", TRANSPORT, "RejectSCO", Variant("b", value))

    async def _release(self):
        """Back to how things are without a call here: call sound refused."""
        await self._reject(True)

    async def _act(self, d):
        async with self.busy:
            call = self.rules.calls.get(d["call"])
            if not call or not call.path or not self.ag or self.rules.locked:
                return
            op, path = d["op"], call.path
            try:
                if op == "decline":
                    # asked again just before: "decline" must never cut a call that was answered meanwhile
                    state = (await self._call(path, PROPS, "Get", "ss", CALL, "State"))[0]
                    if state not in RINGING:
                        return
                    await self._call(path, CALL, "Hangup")
                elif op == "hangup":
                    await self._call(path, CALL, "Hangup")
            except DBusError:
                self.note("call", "failed")
                if d["call"] in self.rules.calls:
                    self._say(TEXT["no_decline"] if op == "decline" else TEXT["no_hangup"])

    # ---------- the link's signals

    async def _snapshot(self):
        try:
            objects = (await self._call(ROOT, OBJECTS, "GetManagedObjects"))[0]
        except DBusError:
            return                      # nobody there yet: NameOwnerChanged will say when
        for path, interfaces in objects.items():
            self._ag_added(path, interfaces)

    async def _ag_calls(self, ag):
        try:
            objects = (await self._call(ag, OBJECTS, "GetManagedObjects"))[0]
        except DBusError:
            return
        for path, interfaces in objects.items():
            if self.ag == ag and CALL in interfaces:
                self._call_changed(path, interfaces[CALL])

    def _ag_added(self, path, interfaces):
        props = interfaces.get(AG)
        if props is None:
            return
        address = str(props.get("Address", "")).upper()
        if self.address and address != self.address:
            return
        if self.ag == path:
            return
        self.ag, self.ag_address, self.props = path, address, {}
        transport = interfaces.get(TRANSPORT, {})
        self.transport = transport.get("State", "idle")
        was = self.rule_missing
        self.rule_missing = transport.get("RejectSCO") is not True
        self._spawn(self._reject(True))
        decisions = self.rules.link(True)
        if self.rule_missing != was:
            decisions = decisions + [{"do": "publish"}]
        self._apply(decisions)
        if self.linked:
            self.linked(True)
        self._spawn(self._ag_calls(path))

    def _ag_gone(self):
        self.ag, self.props, self.transport = None, {}, "idle"
        self.opened.set()
        self._apply(self.rules.link(False))
        self._spawn(self._release())
        if self.linked:
            self.linked(False)

    def _call_changed(self, path, changed):
        props = self.props.setdefault(path, {})
        props.update(changed)
        if "State" in props:
            self._apply(self.rules.hfp(path, props))

    def _audio(self, state):
        self.transport = state
        if state in AUDIO:
            self.opened.set()
        self._spawn(self._reject(True))

    def _rule_prop(self, changed):
        if "RejectSCO" in changed:
            was = self.rule_missing
            self.rule_missing = changed["RejectSCO"] is not True
            if self.rule_missing != was:
                self._apply([{"do": "publish"}])

    def _signal(self, path, interface, member, args):
        if member == "NameOwnerChanged":
            if args[0] == SERVICE:
                if args[1] and self.ag:
                    self._ag_gone()
                if args[2]:
                    self._spawn(self._snapshot())
            return
        if not path.startswith(ROOT):
            return
        if interface == OBJECTS and member == "InterfacesAdded":
            obj, interfaces = args
            if AG in interfaces:
                self._ag_added(obj, interfaces)
            elif CALL in interfaces and self.ag and (path in (ROOT, self.ag) or obj.startswith(self.ag + "/")):
                self._call_changed(obj, interfaces[CALL])
        elif interface == OBJECTS and member == "InterfacesRemoved":
            obj = args[0]
            if obj == self.ag:
                self._ag_gone()
            elif obj in self.props and (path in (ROOT, self.ag) or obj.startswith(self.ag + "/")):
                del self.props[obj]
                self._apply(self.rules.hfp(obj, None))
                if not self.rules.live():
                    self._spawn(self._release())
        elif interface == PROPS and member == "PropertiesChanged":
            name, changed = args[0], args[1]
            if name == TRANSPORT and path == self.ag:
                if "State" in changed:
                    self._audio(changed["State"])
                self._rule_prop(changed)
            elif name == CALL and self.ag and path.startswith(self.ag + "/"):
                self._call_changed(path, changed)
