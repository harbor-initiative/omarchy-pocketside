# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Checks on the alerts package's rules, each on the real code: calls through a pause, a told record without words,
the sentences of a locked computer, a call's sound with a time limit, a card closed by its mark whatever its age,
full screen seen on the focused monitor only, a copy's clipboard time, a copy's child ended at once, the bus's size
cap and descriptors, and the bus's one retry. Makes no bus, network or shell access: the constructors that start
tasks are skipped and the queries are answered here."""
import asyncio
import json
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import alerting  # noqa: E402
import alerts  # noqa: E402
from _alerts_key import with_key  # noqa: E402

BOOT = "boot-a"


def fresh(codes_on=False):
    m = alerts.Alerts(None, locked=False, codes_on=codes_on, replies=False)
    m.can = frozenset(("share",))
    m.connected(BOOT)
    return m


def alert(n, title="Ana", text="Lunch at noon?", pkg="com.example.chat", when=None, **more):
    return with_key({"type": "alert", "n": n, "pkg": pkg, "app": "App", "title": title, "text": text,
            "when": 1_800_000_000 + n if when is None else when, "ver": 1, "chat": "c1", "reply": False,
            "clear": True, "open": False, **more})


def popups(decisions):
    return [d for d in decisions if d.get("do") == "popup"]


# a call shows through a pause, three a minute per app, then the ordinary rules
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.pause(3600, 600.0)
shown = []
for n in range(41, 45):
    shown.append(len(popups(m.feed(alert(n, title="Mum", text="Ringing", pkg="com.example.dialer",
                                         category="call"), 601.0 + n / 10))))
L.check("a fourth call in a minute, through a pause, is not shown (three are)", shown == [1, 1, 1, 0], shown)
later = popups(m.feed(alert(50, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), 700.0))
L.check("after a minute the calls of that app show through the pause again", len(later) == 1, later)

# two codes in the same second with codes off: told by their k alone, never their words
m = fresh(codes_on=False)
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(61, title="Bank", text="Your login code is 482913", pkg="com.example.bank", when=1_800_000_000), 601.0)
m.feed(alert(62, title="Bank", text="Your login code is 519204", pkg="com.example.bank", when=1_800_000_000), 601.0)
k61, k62 = m.items[f"{BOOT}:61"]["k"], m.items[f"{BOOT}:62"]["k"]
L.check("two codes at the same second have different k", k61 != k62)
L.check("the told record holds no words of the codes", "482913" not in str(m.told_record())
        and "Bank" not in str(m.told_record()))
# an earlier version's record (salted hashes) is ignored; of this one only the k's are taken
old = fresh(codes_on=False)
old.recall({"salt": "00" * 16, "told": ["0123456789abcdef0123456789abcdef"]})
L.check("an earlier told record, with its salt and hashes, is ignored", old.told == {}, old.told)
mixed = fresh(codes_on=False)
mixed.recall({"told": [k61, "0123456789abcdef0123456789abcdef", "xyz"]})
L.check("a told record keeps only the k's of what was told", list(mixed.told) == [k61], list(mixed.told))
# the service and the app restart: the same two codes are not told again, another alert with the same words is
m2 = fresh(codes_on=False)
m2.recall({"told": [k61]})
m2.connected("boot-b")
m2.feed(alert(61, title="Bank", text="Your login code is 482913", pkg="com.example.bank", when=1_800_000_000), 601.0)
m2.feed(alert(62, title="Bank", text="Your login code is 519204", pkg="com.example.bank", when=1_800_000_000), 601.0)
again = [d for d in m2.feed({"type": "synced", "ids": [61, 62]}, 602.0) if d.get("do") == "popup"]
L.check("after a restart of both, the code told before is not told again and the other one still is",
        len(again) == 1 and again[0]["headline"].startswith("1 "), again)
later = popups(m2.feed(alert(63, text="Lunch at one?"), 603.0))
L.check("the same words with another k are told", len(later) == 1, later)

# 11 and 24: a locked computer names what it cannot do for the verb asked
m = fresh(codes_on=True)
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(71, title="Bank", text="Your login code is 482913", pkg="com.example.bank", reply=False), 601.0)
m.set_locked(True)
sentence = m.copy(f"{BOOT}:71")[1]
L.check("copying a code while locked says so, not that there is no code", sentence == alerts.UNLOCK_VERB["copy"],
        sentence)
p = alerts.Part.__new__(alerts.Part)
stand_in = types.SimpleNamespace(model=m, out=lambda: False)     # the setting is on: nothing is left out
p.svc = types.SimpleNamespace(part=lambda name: stand_in if name == "alerting" else None)
ok, text = p.command(["alert", "open", f"{BOOT}:71", "x"], None)
L.check("opening while locked says to unlock to open it", not ok and text == alerts.UNLOCK_VERB["open"], text)
ok, text = p.command(["alert", "code", f"{BOOT}:71"], None)
L.check("copying from a locked computer says to unlock to copy it", not ok and text == alerts.UNLOCK_VERB["copy"], text)
m.set_locked(False)
L.check("unlocked, the code can be copied", m.copy(f"{BOOT}:71")[0][0]["do"] == "copy")

# a call's sound is silent for CALL_SOUND after it came, and no longer
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
part = alerting.Part.__new__(alerting.Part)
part.model = m
part.connected = lambda side=None: True
m.feed(alert(81, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), time.time() - 3000)
L.check("a call that came long ago does not silence the sound", part.in_call() is False)
m.feed(alert(82, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), time.time())
L.check("a call that is ringing now silences the sound", part.in_call() is True)

# a card drawn long ago is still dismissed by its mark
pops = alerting.Popups.__new__(alerting.Popups)
pops.queue, pops.drawn, pops.flying = {}, {"card": time.monotonic() - 500}, None
pops.wake = lambda: None
pops.close("card")
L.check("a card drawn long ago is dismissed by its mark, whatever its age", "card" in pops.queue
        and pops.queue["card"] is None, pops.queue)
pops.close("never-drawn")
L.check("a card not drawn is not dismissed", "never-drawn" not in pops.queue, pops.queue)

# a window in full screen counts on the focused monitor only, where the pop-ups land
quiet = alerting.Quiet.__new__(alerting.Quiet)
quiet.dnd, quiet.soon, quiet.outputs, quiet.focused, quiet.deck, quiet.up = False, None, {}, None, None, []
changes = []
quiet.changed = lambda: changes.append(1)
monitors = [{"name": "DP-1", "focused": True, "activeWorkspace": {"id": 1}, "specialWorkspace": {}},
            {"name": "DP-2", "focused": False, "activeWorkspace": {"id": 2}, "specialWorkspace": {}}]
windows = {"full_elsewhere": [{"workspace": {"id": 2}, "fullscreen": 2}],
           "full_here": [{"workspace": {"id": 1}, "fullscreen": 2}],
           "maximized_here": [{"workspace": {"id": 1}, "fullscreen": 1}]}


def answer_for(clients):
    async def ask(folder, question):
        return monitors if question == b"j/monitors" else clients
    return ask


results = {}
for name, clients in windows.items():
    quiet.outputs = {}
    quiet.ask = answer_for(clients)
    asyncio.run(quiet.look(Path("/unused")))
    results[name] = quiet.now()
L.check("full screen on another monitor does not hold the pop-ups", results["full_elsewhere"] is False, results)
L.check("full screen on the focused monitor holds them", results["full_here"] is True, results)
L.check("a maximized window does not hold them (the bar and pop-ups stay in view)",
        results["maximized_here"] is False, results)

# a message the user wrote is never offered as a code, whatever it says
own = fresh(codes_on=True)
own.feed({"type": "synced", "ids": []}, 600.0)
own.feed(alert(101, title="Me", text="Your login code is 482913", own=True), 601.0)
L.check("a message the user wrote is never a code: no copy, nothing kept", not own.items[f"{BOOT}:101"]["secret"])

# a code's card goes in thirty seconds, as the shell keeps it
m = fresh(codes_on=True)
m.feed({"type": "synced", "ids": []}, 600.0)
code_pops = popups(m.feed(alert(111, title="Bank", text="Your login code is 482913", pkg="com.example.bank"), 601.0))
L.check("a code's card times out in at most thirty seconds", code_pops and code_pops[0]["timeout_ms"] <= 30000,
        code_pops and code_pops[0]["timeout_ms"])

# a lock closes the pop-ups on the screen
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
popups(m.feed(alert(121), 601.0))
closes = [d for d in m.set_locked(True) if d.get("do") == "close"]
L.check("locking the computer closes the pop-ups on the screen", bool(closes), closes)

# a changed alert is a new version, so it has a new told mark
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(131, text="Lunch at noon?"), 601.0)
k_first = m.items[f"{BOOT}:131"]["k"]
m.feed(alert(131, text="Lunch at noon?", ver=2), 602.0)
L.check("a changed alert has a new k (its version is part of it)", m.items[f"{BOOT}:131"]["k"] != k_first)

# while Do Not Disturb holds the pop-ups, a waiting card is not let go
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.set_quiet(True)
m.feed(alert(141, text="Waiting for you"), 601.0)
released = popups(m.set_quiet(True)) + popups(m.tick(700.0))
L.check("a card waiting for Do Not Disturb to end is not let go while it is on", released == [], released)

# while the computer is locked, a new alert is not shown
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.set_locked(True)
L.check("an alert that arrives while locked shows nothing", popups(m.feed(alert(151), 601.0)) == [])

# a copied code is off the clipboard within a minute
m = fresh(codes_on=True)
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(161, title="Bank", text="Your login code is 482913", pkg="com.example.bank"), 601.0)
copied = m.copy(f"{BOOT}:161")[0]
L.check("a copied code leaves the clipboard within a minute", copied and copied[0]["clear_after"] <= 60, copied)

# ending a copy's child ends all of its group, at once
import common  # noqa: E402
import subprocess  # noqa: E402
child = subprocess.Popen(["sh", "-c", "trap '' TERM; sleep 30"], start_new_session=True)
try:
    common.end_group(child)
    try:
        ended = child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        ended = None
    L.check("a copy's child, even one that ignores TERM, is ended at once", ended == -9, ended)
finally:
    if child.poll() is None:
        child.kill()
        child.wait()

# a message that claims more than the bus cap ends the connection
import bus  # noqa: E402
import socket  # noqa: E402
import struct  # noqa: E402
near, far = socket.socketpair()
b = bus.Bus("unix:path=/unused")
b.sock = near
far.sendall(struct.pack("<cBBBIII", b"l", 1, 0, 1, 40_000_000, 1, 0))
b._read()
L.check("a message over the size cap ends the connection", b.sock is None)
far.close()

# a call that never left is tried once more on a fresh connection; a reply lost after it is not
class FakeBus:
    def __init__(self, error):
        self.error = error

    async def call(self, *args, **kw):
        if self.error:
            raise bus.DBusError(self.error)
        return [7]

    def close(self):
        pass


tries = []


async def fake_notifier(address):
    tries.append(1)
    if len(tries) == 1:
        return FakeBus("unsent"), False
    return FakeBus(None), True


saved = bus._notifier
bus._notifier = fake_notifier
try:
    got = asyncio.run(bus.notify("unix:path=/unused", "Hi"))
    L.check("a call that never left is tried again, and its pop-up comes", got == 7 and len(tries) == 2, (got, tries))
    tries.clear()

    async def lost_after_send(address):
        tries.append(1)
        return FakeBus("closed"), False

    bus._notifier = lost_after_send
    got = asyncio.run(bus.notify("unix:path=/unused", "Hi"))
    L.check("a reply lost after the call was sent is not tried again", got is None and len(tries) == 1, (got, tries))
finally:
    bus._notifier = saved

# A message whose descriptor count is not a count is read as carrying none; the reader goes on
import os  # noqa: E402
fields = [(1, bus.Variant("o", "/x")), (5, bus.Variant("u", 1)), (9, bus.Variant("s", "lots"))]
msg = bytearray(struct.pack("<cBBBII", b"l", 2, 0, 1, 0, 1))
bus._pack(msg, "a(yv)", fields)
bus._pad(msg, 8)
reader = bus.Bus("unix:path=/unused")
try:
    reader._message(bytes(msg), "<", len(msg))
    survived = True
except TypeError:
    survived = False
L.check("a descriptor count that is a string does not stop the reader", survived)

# A descriptor that came with a message naming none is closed, not kept for a later message
near2, far2 = socket.socketpair()
r_fd, w_fd = os.pipe()
b2 = bus.Bus("unix:path=/unused")
b2.sock = near2
far2.sendall(struct.pack("<cBBBIII", b"l", 1, 0, 1, 0, 1, 0))
socket.send_fds(far2, [b""], [r_fd])
b2._read()
L.check("a descriptor that no message names is closed, not kept", b2.fds == [] and b2.claimed == 0, b2.fds)
for fd in (r_fd, w_fd):
    os.close(fd)
far2.close()

# a card names its app's package, for its icon, and its Open button names the version it shows
m = fresh()
m.feed({"type": "synced", "ids": []}, 800.0)
card = popups(m.feed(alert(60, open=True), 801.0))
L.check("a card names its app's package, for its icon", bool(card) and card[0].get("pkg") == "com.example.chat",
        card[:1])
btn = next((b for b in card[0]["buttons"] if b["label"] == "Open"), None) if card else None
L.check("the Open button names the version its card shows", btn is not None and btn["cmd"][-1] == "1.c1", btn)
m.feed(alert(60, text="Lunch at one?", ver=2, open=True), 802.0)
asked = m.open(f"{BOOT}:60", 803.0, btn["cmd"][-1]) if btn else ([], "")
sent = [d for d in asked[0] if isinstance(d, dict) and "ver" in json.dumps(d)]
L.check("Open of a card that has since changed asks the phone for the version the card showed, not the newer one",
        bool(sent) and '"ver": 1' in json.dumps(sent) and '"ver": 2' not in json.dumps(sent), asked)

# a boot id that starts with a dash is not used: it would be read as an option of the command line
m = fresh()
m.connected("-abc")
L.check("a boot id with a leading dash is replaced", m.boot == "x", m.boot)
m.connected("test-boot")
L.check("a boot id with a dash inside is kept", m.boot == "test-boot", m.boot)

# a card that keeps changing: six messages in ten seconds, the newest words on the card, and the burst is not used
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
drawn = []
for i in range(6):
    drawn += popups(m.feed(alert(201, text=f"message {i + 1}"), 601.0 + i * 0.2))
drawn += popups(m.tick(602.0))
L.check("six messages in one chat within ten seconds: the last one's words are on the card",
        drawn and drawn[-1]["body"] == "message 6" and len(drawn) == 2, [d["body"] for d in drawn])
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
spaced = []
for i in range(6):
    spaced += popups(m.feed(alert(202, text=f"again {i + 1}"), 601.0 + i * 1.5))
L.check("six messages a second and a half apart: each one is drawn, the last one last",
        [d["body"] for d in spaced] == [f"again {i + 1}" for i in range(6)], [d["body"] for d in spaced])

# one alert changed a hundred times in a second: at most two draws in that second, and the last words always
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
hundred = []
for i in range(100):
    hundred += popups(m.feed(alert(203, text=f"version {i}"), 610.0 + i * 0.01))
hundred += popups(m.tick(611.0))
L.check("one alert changed a hundred times in a second: at most two draws, the last words last",
        len(hundred) == 2 and hundred[-1]["body"] == "version 99", [d["body"] for d in hundred])

# a hundred alerts that come and then change, in turns: no more than the burst and the changes allow, the rest a summary
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
turns = []
for n in range(100):
    turns += popups(m.feed(alert(400 + n, text="new"), 620.0 + n * 0.05))
for n in range(100):
    turns += popups(m.feed(alert(400 + n, text="changed"), 625.0 + n * 0.05))
summaries = []
for n in range(10):
    decided = m.tick(630.0 + n * 0.5)
    summaries += [d for d in decided if d.get("key") == "summary"]
    turns += popups(decided)
cards = [d for d in turns if d.get("key") != "summary"]
L.check("a hundred alerts new and then changed, in turns: at most five new and twenty changes are drawn",
        len(cards) <= 25, len(cards))
L.check("and the rest of them is one summary, once it is calm", len(summaries) == 1,
        [d.get("key") for d in summaries])

# a call that changes four times in a minute takes no slot: the second caller is shown
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.pause(3600, 600.0)
shown = popups(m.feed(alert(501, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), 601.0))
for t in (615.0, 630.0, 645.0, 660.0):
    shown += popups(m.feed(alert(501, title="Mum", text=f"Ringing {t}", pkg="com.example.dialer",
                                 category="call"), t))
second = popups(m.feed(alert(502, title="Dad", text="Ringing", pkg="com.example.dialer", category="call"), 661.0))
L.check("a call that changes four times in a minute, then a second caller: all of them are shown",
        len(shown) == 5 and len(second) == 1, (len(shown), len(second)))

# the fourth caller in a pause is in the summary after it
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.pause(3600, 600.0)
callers = []
for n in range(4):
    callers += popups(m.feed(alert(510 + n, title=f"Caller {n}", text="Ringing", pkg="com.example.dialer",
                                 category="call"), 601.0 + n))
L.check("the first three callers in a pause show, the fourth does not", [len(callers)] == [3], len(callers))
after = [d for d in m.resume() if d.get("key") == "summary"]
L.check("the fourth caller is in the summary after the pause", len(after) == 1
        and after[0]["headline"].startswith("1 "), after)

# a silenced app's call leaves the sound alone
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.silence("com.example.dialer", True)
m.feed(alert(601, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), 700.0)
L.check("a silenced app's call does not silence the sound", m.calling(700.0) is False)
m.silence("com.example.dialer", False)
shown_call = popups(m.feed(alert(602, title="Mum", text="Ringing", pkg="com.example.dialer", category="call"), 701.0))
L.check("a call that is shown silences the sound for CALL_SOUND", len(shown_call) == 1 and m.calling(701.0) is True)
L.check("and no longer after CALL_SOUND", m.calling(701.0 + alerts.CALL_SOUND) is False)

# the display rule: the shell's cards go to the output their deck was pinned to, as the shell does, not to the focused one
q = alerting.Quiet.__new__(alerting.Quiet)
q.dnd, q.outputs, q.focused, q.deck, q.up = False, {"A": False, "B": True}, "A", None, []
L.check("no deck yet: the focused output decides, and it is not full", q.now() is False)
q.card(8000)
q.outputs, q.focused = {"A": False, "B": True}, "B"
L.check("the focus moves to a full screen, but the deck stays on its output, which is not full", q.now() is False,
        (q.target(), q.deck))
q.up = [time.monotonic() + 5]
q.card(8000)
L.check("a card that joins a live deck does not move the pin", q.deck == "A", q.deck)
q.up = [time.monotonic() - 1]
q.card(8000)
L.check("a new deck is pinned to the focused output", q.deck == "B" and q.now() is True, (q.deck, q.now()))
q.outputs = {"A": False}
L.check("a pinned output that has gone: the focused one decides", q.target() == "B" and q.now() is False, q.target())

# a flood past the keeping limit: the summary says there were more than that many, not the number kept
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
for n in range(1000):
    m.feed(alert(700 + n, text=f"flood {n}"), 650.0 + n * 0.001)
flood = [d for d in m.tick(700.0) if d.get("key") == "summary"]
L.check("a thousand alerts in a second: the summary says more than 500, not the 500 kept",
        len(flood) == 1 and flood[0]["headline"].startswith("More than 500 alerts"), [d.get("headline") for d in flood])

# the sentences a person reads: the word is "alert" everywhere, nothing sends them to a log, and a long reply says its limit
words = {k: v for k, v in vars(alerts).items() if k.isupper() and isinstance(v, str)}
bad = [k for k, v in words.items() if any(w in v.lower() for w in ("notification", " card", "the log"))]
L.check("the sentences say alert, not notification or card, and never send anyone to the log", not bad, bad)
L.check("a reply that is too long says how long it may be", str(alerts.TEXT_MAX) in alerts.TOO_LONG, alerts.TOO_LONG)

# a call's window is a minute: three calls in a pause fill it, and a fourth well after six seconds still waits
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
m.pause(3600, 600.0)
for n, when in enumerate((601.0, 602.0, 603.0)):
    popups(m.feed(alert(560 + n, title=f"Caller {n}", text="Ringing", pkg="com.example.dialer", category="call"), when))
late = popups(m.feed(alert(570, title="Caller 3", text="Ringing", pkg="com.example.dialer", category="call"), 620.0))
L.check("a fourth call seventeen seconds later, within the minute, still waits", late == [], late)
later = popups(m.feed(alert(571, title="Caller 4", text="Ringing", pkg="com.example.dialer", category="call"), 661.0))
L.check("after the minute, the next call is shown", len(later) == 1, later)

# a card that could not be drawn is not drawn again during a pause
m = fresh()
m.feed({"type": "synced", "ids": []}, 600.0)
card = popups(m.feed(alert(580, text="Lunch?"), 601.0))[0]
m.pause(3600, 602.0)
L.check("a card that could not be drawn is not drawn again during a pause", m.again(card) is None, m.again(card))

# an open of a chat while the computer is locked is not sent to the phone
m = fresh(codes_on=False)
m.feed({"type": "synced", "ids": []}, 600.0)
m.feed(alert(590, open=True), 601.0)
m.set_locked(True)
decided, sentence = m.open(f"{BOOT}:590", 602.0)
L.check("an open while the computer is locked is not sent, and it says to unlock",
        not any(d.get("do") == "send" for d in decided) and sentence == alerts.UNLOCK_VERB["open"], (decided, sentence))


# a card on its way at a lock: its answer comes after the lock, and the card is taken down once the answer is in
class Svc:
    def spawn(self, coro):
        try:
            return asyncio.get_running_loop().create_task(coro)
        except RuntimeError:                              # no loop here: the work is not needed for this look
            coro.close()


async def card_answered_after_lock():
    release, dismissed, told, unseen = asyncio.Event(), [], [], None

    async def slow_notify(address, summary, body="", **more):
        await release.wait()
        return 7

    async def record(*cmd, limit=5):
        dismissed.append(cmd[-1])

    saved_bus, saved_run, saved_shell, saved_which = alerting.bus, alerting.run, alerting.shell, alerting.shutil.which
    alerting.bus = types.SimpleNamespace(session_address=lambda: "unix:path=/unused", notify=slow_notify)
    alerting.run = record
    alerting.shell, alerting.shutil.which = (lambda: "omarchy-shell"), (lambda name: "/usr/bin/omarchy-shell")
    try:
        pops = alerting.Popups(Svc(), told=told.append)
        pops.show({"key": "card", "headline": "Text", "body": "b", "buttons": [], "timeout_ms": 8000,
                   "replace": False, "tell": {"a1": "k1"}})
        await asyncio.sleep(0.05)
        unseen = pops.close_all()                          # the computer locks while the card is on its way
        await asyncio.sleep(0.05)
        before = len(dismissed)
        release.set()                                      # the answer comes in after the lock
        await asyncio.sleep(0.1)
        return len(dismissed) > before, told, unseen
    finally:
        alerting.bus, alerting.run, alerting.shell, alerting.shutil.which = saved_bus, saved_run, saved_shell, saved_which


taken_down, told_after_lock, unseen_at_lock = asyncio.run(card_answered_after_lock())
L.check("a card whose answer comes after the lock is taken down, and its alert is unseen, not told",
        taken_down is True and told_after_lock == [] and "a1" in unseen_at_lock,
        (taken_down, told_after_lock, unseen_at_lock))

# a card on its way at a lock is handed to the model as unseen and held for after the unlock, not lost
async def card_held_at_lock():
    release = asyncio.Event()

    async def slow(address, summary, body="", **more):
        await release.wait()
        return 7

    saved_bus = alerting.bus
    alerting.bus = types.SimpleNamespace(session_address=lambda: "unix:path=/unused", notify=slow)
    try:
        model = alerts.Alerts(None, locked=False)
        model.connected(BOOT)
        model.feed({"type": "synced", "ids": []}, 600.0)
        model.feed(alert(1), 601.0)
        key = f"{BOOT}:1"
        part = alerting.Part.__new__(alerting.Part)
        part.svc = types.SimpleNamespace(locked=lambda: True, publish=lambda: None, spawn=Svc().spawn,
                                         option=lambda name: False, setting=lambda name: True)
        part.model, part.show, part.generation = model, None, 0
        part.popups = alerting.Popups(part.svc)
        part.timer = part.pub = part.late = None
        part.told_file, part.file = Path("/unused/told.json"), Path("/unused/alerts.json")
        part.popups.show({"key": key, "headline": "Chat \u00b7 Ana", "body": "Lunch?", "buttons": [],
                          "timeout_ms": 8000, "replace": False, "tell": {key: model.items[key]["k"]}})
        await asyncio.sleep(0.05)
        part.locked_changed()
        release.set()
        await asyncio.sleep(0.05)
        return model.waiting.get(key), model.told, part.popups.drawn
    finally:
        alerting.bus = saved_bus


held_at, told_at, drawn_at = asyncio.run(card_held_at_lock())
L.check("a card on its way at a lock is held for the summary after the unlock, not told or lost",
        held_at == "away" and told_at == {} and drawn_at == {}, (held_at, told_at, drawn_at))

# a slow Notify answer that comes after a newer card for the same key takes the older card down
async def late_answer_case():
    calls, closed, releases = [], [], (asyncio.Event(), asyncio.Event())

    async def slow(address, summary, body="", **more):
        calls.append(summary)
        if len(calls) == 1:                                # first card for "a": slow answer
            await releases[0].wait()
            return 11
        if len(calls) == 2:                                # second card for "a": answers at once
            return 22
        await releases[1].wait()                           # only card for "b": slow answer, no newer card
        return 33

    async def close(address, note_id):
        closed.append(note_id)

    saved_bus, saved_limit = alerting.bus, alerting.common.NOTIFY_LIMIT
    alerting.bus = types.SimpleNamespace(session_address=lambda: "unix:path=/unused", notify=slow,
                                         close_notification=close)
    alerting.common.NOTIFY_LIMIT = 0.05
    try:
        pops = alerting.Popups(Svc())
        card = {"key": "a", "headline": "H", "body": "one", "buttons": [], "timeout_ms": 8000,
                "replace": False, "tell": {"x": "k"}}
        pops.show(card)
        await asyncio.sleep(0.15)                          # the first Notify timed out
        pops.show({**card, "body": "two", "replace": True})
        await asyncio.sleep(0.1)                           # the newer Notify went out and answered
        releases[0].set()
        await asyncio.sleep(0.05)
        pops.show({"key": "b", "headline": "H", "body": "only", "buttons": [], "timeout_ms": 8000,
                   "replace": False, "tell": {"y": "k"}})
        await asyncio.sleep(0.15)
        releases[1].set()
        await asyncio.sleep(0.05)
        return calls, closed
    finally:
        alerting.bus, alerting.common.NOTIFY_LIMIT = saved_bus, saved_limit


late_calls, late_closed = asyncio.run(late_answer_case())
L.check("a slow Notify answer closes the older card once a newer card for the same key went out",
        len(late_calls) == 3 and late_closed == [11], (len(late_calls), late_closed))

# covering: true only while one of our cards is really shown: not held, not taken down
held, shown = alerting.Popups(Svc()), alerting.Popups(Svc())
held.queue["held"] = {"key": "held", "headline": "h", "body": "", "buttons": [], "timeout_ms": 8000, "replace": False}
shown.drawn["card"] = time.monotonic()
cover = alerts.Part.__new__(alerts.Part)
stand_pops = types.SimpleNamespace(popups=held)
cover.svc = types.SimpleNamespace(part=lambda name: stand_pops if name == "alerting" else None)
only_held = cover.covering()
stand_pops.popups = shown
on_screen = cover.covering()
shown.close("card")
taken = cover.covering()
L.check("covering is true only while a card of ours is really shown", (only_held, on_screen, taken) == (False, True, False),
        (only_held, on_screen, taken))

L.finish()
