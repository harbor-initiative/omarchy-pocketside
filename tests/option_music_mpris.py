# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's music as an MPRIS player on a private session bus: a player named Phone while the phone plays on an
unlocked computer; its properties, its keys going to the phone's own player (never a key event), the media command
and its three refusals, a phone refusal logged once with no pop-up, names and titles never in the state or the log,
nothing on the bus while locked or at rest, the 1 s pace of PropertiesChanged, the 10 minute pause and the retry steps,
an older app, a lost app and the documented sentence when the app is left out."""
import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import bus  # noqa: E402

if not Path("/usr/bin/dbus-daemon").exists():
    print("skipped: dbus-daemon is not installed here")
    sys.exit(0)

NAME = "org.mpris.MediaPlayer2.pocketside"
PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"
DBUS_IFACE, DBUS_PATH = "org.freedesktop.DBus", "/org/freedesktop/DBus"
TITLE, ARTIST, APP = "Example Song", "Example Artist", "Example Player"
TITLE2 = "Example Second"
OLD = "Your phone's copy of Pocketside needs an update. Run pocketside update."
LEFT_OUT = "Phone music here needs Pocketside's app on your phone. Put it in with: pocketside setup app"


class MusicApp(L.Peer):
    """The alerts app with the media messages and the media ask."""

    def __init__(self, box):
        super().__init__(box, who="app")
        self.key_ok = True
        self.asks = []
        self.lock = threading.Lock()

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "media":
            with self.lock:
                self.asks.append(m.get("key"))
            ok = self.key_ok
            return {"re": m["id"], "ok": ok} if ok else {"re": m["id"], "ok": False, "error": "failed"}
        return super().answer(m)

    def hello(self, can=("share", "media")):
        self.send({"type": "hello", "can": list(can), "battery": 80, "charging": False})

    def media(self, state="playing", title=TITLE, artist=ARTIST, app=APP,
              can=("play", "pause", "next", "previous")):
        self.send({"type": "media", "title": title, "artist": artist, "app": app, "state": state,
                   "can": list(can)})

    def keys(self):
        with self.lock:
            return list(self.asks)

    def clear_keys(self):
        with self.lock:
            self.asks.clear()


async def _dbus(address, dest, path, iface, member, sig="", *args):
    b = bus.Bus(address)
    await b.connect()
    try:
        return await b.call(dest, path, iface, member, sig, *args)
    finally:
        b.close()


def dbus(address, dest, path, iface, member, sig="", *args):
    return asyncio.run(_dbus(address, dest, path, iface, member, sig, *args))


def owned(address, name=NAME):
    try:
        return bool(dbus(address, DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "NameHasOwner", "s", name)[0])
    except Exception:
        return False


def unique_count(address):
    b = None

    async def run():
        nonlocal b
        b = bus.Bus(address)
        await b.connect()
        names = (await b.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "ListNames"))[0]
        return sum(1 for n in names if n.startswith(":"))
    try:
        return asyncio.run(run())
    finally:
        if b is not None:
            b.close()


def get(address, iface, prop):
    return dbus(address, NAME, PATH, PROPS, "Get", "ss", iface, prop)[0]


def get_all(address, iface):
    return dbus(address, NAME, PATH, PROPS, "GetAll", "s", iface)[0]


def player_call(address, member):
    try:
        dbus(address, NAME, PATH, PLAYER, member)
        return None
    except bus.DBusError as e:
        return e.name


def owner_of(address, name=NAME):
    try:
        return dbus(address, DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "GetNameOwner", "s", name)[0]
    except bus.DBusError:
        return None


def wait_owned(address, want, limit=5):
    return bool(L.until(limit, lambda: owned(address) is want))


def player_state(address):
    props = get_all(address, PLAYER)
    meta = props.get("Metadata", {})
    return props, meta


work = Path(tempfile.mkdtemp(prefix="pk-music-mpris-"))
address = f"unix:path={work}/bus"
(work / "home").mkdir(parents=True)
env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=address, FAKE_DIR=str(work), HOME=str(work / "home"))
daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--nopidfile", f"--address={address}"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
notifyd = None
box = None
app = None
try:
    L.until(10, lambda: (work / "bus").exists())
    notifyd = subprocess.Popen([sys.executable, "-I", str(HERE / "_alerts_notifyd.py")], env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    L.check("the private session bus is up with a notification stand-in",
            bool(L.until(10, lambda: (work / "ready").exists())))

    box = L.Box(settings={"on": {"music": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")})
    box.env["DBUS_SESSION_BUS_ADDRESS"] = address
    box.start()
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    L.check("music is on and loaded", bool(s) and s["on"]["music"] is True
            and "option_music" in box.command(["modules"])[1], s and s["on"])
    L.check("without the app, music is not ready", bool(s) and "music" not in s["ready"], s and s["ready"])

    app = MusicApp(box)
    app.dial()
    app.hello()
    s = box.wait_state(lambda s: s["phone"]["app"] and "music" in (s.get("ready") or []), 8)
    L.check("with the app that offers media, music is ready", bool(s), s and s.get("ready"))

    # at rest: no name, no bus connection, no timer; a media state none changes neither
    base_names = unique_count(address)
    L.check("at rest nothing owns the player's name", owned(address) is False)
    app.media(state="none", title="", artist="", app="", can=())
    time.sleep(0.3)
    L.check("with nothing playing there is no player and no bus connection",
            owned(address) is False and unique_count(address) == base_names,
            (owned(address), unique_count(address), base_names))

    # name taken: tried again after 1 s
    hold_ready, hold_stop = threading.Event(), threading.Event()
    held = []

    def hold_name():
        async def run():
            b = bus.Bus(address)
            await b.connect()
            got = await b.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "RequestName", "su", NAME, 4)
            held.append(got[0])
            hold_ready.set()
            while not hold_stop.is_set():
                await asyncio.sleep(0.05)
            await b.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "ReleaseName", "s", NAME)
            b.close()
        asyncio.run(run())

    holder = threading.Thread(target=hold_name, daemon=True)
    holder.start()
    L.check("the test holds the name first", bool(hold_ready.wait(5)) and held and held[0] in (1, 4), held)
    held_by = owner_of(address)
    app.media()
    time.sleep(0.4)
    L.check("the name taken by another program stays theirs, though the phone plays",
            held_by is not None and owner_of(address) == held_by, (held_by, owner_of(address)))
    hold_stop.set()
    holder.join(5)
    t_retry = time.monotonic()
    L.check("the player is tried again and the name is ours after the wait",
            wait_owned(address, True, 4), owned(address))
    L.check("taking the name again waited the first step, not a busy loop", time.monotonic() - t_retry >= 0.4,
            time.monotonic() - t_retry)
    L.check("the name is owned now", owned(address) is True)
    L.check("playing opened one bus connection for the player",
            unique_count(address) == base_names + 1, (unique_count(address), base_names))

    # properties and titles
    props, meta = player_state(address)
    L.check("the media controls show PlaybackStatus Playing and Metadata with title, artist and app",
            props.get("PlaybackStatus") == "Playing" and meta.get("xesam:title") == TITLE
            and meta.get("xesam:artist") == [ARTIST] and meta.get("xesam:album") == APP
            and str(meta.get("mpris:trackid", "")).startswith(PATH + "/phone/track/"),
            (props, meta))
    L.check("the player offers can controls from the phone and cannot seek",
            props.get("CanPlay") is True and props.get("CanPause") is True and props.get("CanGoNext") is True
            and props.get("CanGoPrevious") is True and props.get("CanSeek") is False, props)
    root = get_all(address, ROOT)
    L.check("the root identity is Phone and it cannot quit, raise or list tracks",
            root.get("Identity") == "Phone" and root.get("CanQuit") is False
            and root.get("CanRaise") is False and root.get("HasTrackList") is False, root)
    state_text = json.dumps(box.state())
    log_text = box.log()
    L.check("titles, artists and app names are never in the state file or the log",
            TITLE not in state_text and ARTIST not in state_text and APP not in state_text
            and TITLE not in log_text and ARTIST not in log_text and APP not in log_text
            and "music" not in box.state(), (state_text[-200:], log_text[-200:]))

    # MPRIS keys go to the phone's own player; none is sent that the player did not offer
    app.clear_keys()
    for member, key in (("Play", "play"), ("Pause", "pause"), ("Next", "next"), ("Previous", "previous"),
                        ("Stop", "pause")):
        app.clear_keys()
        player_call(address, member)
        L.check(f"MPRIS {member} asks the phone's own player for {key}",
                L.until(3, lambda: app.keys() == [key]), app.keys())
    app.clear_keys()
    player_call(address, "PlayPause")
    L.check("MPRIS PlayPause while playing sends pause", L.until(3, lambda: app.keys() == ["pause"]), app.keys())
    try:
        dbus(address, NAME, PATH, PROPS, "Set", "ssv", PLAYER, "Volume", bus.Variant("d", 0.5))
        denied = None
    except bus.DBusError as e:
        denied = e.name
    L.check("MPRIS properties are read-only", denied == "org.freedesktop.DBus.Error.AccessDenied", denied)

    # the media command and its sentences
    for key in ("play", "pause", "next", "previous"):
        app.clear_keys()
        r = box.cli("media", key)
        L.check(f"media {key} is accepted and steers the phone's player",
                r.returncode == 0 and L.until(3, lambda: app.keys() == [key]), (r.returncode, r.stdout, app.keys()))
    app.clear_keys()
    app.key_ok = False
    before_notes = box.log().count("option music: key refused")
    before_cards = len((work / "notifyd.log").read_text().splitlines()) \
        if (work / "notifyd.log").exists() else 0
    r = box.cli("media", "next")
    L.check("a phone refusal is accepted here and logs one line, with no pop-up",
            r.returncode == 0 and L.until(3, lambda: box.log().count("option music: key refused") == before_notes + 1)
            and (len((work / "notifyd.log").read_text().splitlines())
                 if (work / "notifyd.log").exists() else 0) == before_cards,
            (r.returncode, r.stdout, box.log()[-200:]))
    app.key_ok = True

    # a key the player did not offer is never sent
    app.media(state="playing", title=TITLE2, artist="Example Artist", app=APP, can=("pause",))
    L.check("the player now offers only pause",
            L.until(3, lambda: owned(address) and get(address, PLAYER, "CanPlay") is False
                    and get(address, PLAYER, "CanPause") is True))
    app.clear_keys()
    player_call(address, "Play")
    player_call(address, "Next")
    time.sleep(0.3)
    L.check("MPRIS keys the player did not offer send nothing", app.keys() == [], app.keys())
    r = box.cli("media", "play")
    L.check("media play for a key the player did not offer says there is no music to control",
            r.returncode == 1 and r.stdout.strip() == "There's no music on your phone to control."
            and app.keys() == [], (r.returncode, r.stdout, app.keys()))
    app.clear_keys()
    player_call(address, "Pause")
    L.check("a key the player did offer is still sent", L.until(3, lambda: app.keys() == ["pause"]), app.keys())

    # pace: at most one PropertiesChanged signal a second, the last state still arrives
    async def paced():
        c = bus.Bus(address)
        await c.connect()
        got = []
        c.handlers.append(lambda p, i, m, a: got.append((time.monotonic(), a)))
        await c.add_match(f"type='signal',interface='{PROPS}',path='{PATH}',member='PropertiesChanged'")
        # let any pending paced update arrive first, then make three changes inside one second
        await asyncio.sleep(1.2)
        app.media(state="playing", title="Track A", artist="Example Artist", app=APP)
        await asyncio.sleep(0.05)
        app.media(state="playing", title="Track B", artist="Example Artist", app=APP)
        await asyncio.sleep(0.05)
        app.media(state="playing", title="Track C", artist="Example Artist", app=APP)
        await asyncio.sleep(2.1)
        c.close()
        return [(t, dict(a[1])) for t, a in got]

    signals = asyncio.run(paced())
    times = [t for t, _ in signals]
    gaps = [b - a for a, b in zip(times, times[1:])]
    titles = [props.get("Metadata", {}).get("xesam:title") for _, props in signals]
    final_title = get(address, PLAYER, "Metadata").get("xesam:title")
    L.check("PropertiesChanged came, the last title arrived, and no two came within a second",
            bool(signals) and final_title == "Track C" and (not gaps or min(gaps) >= 0.85),
            (len(signals), [round(g, 2) for g in gaps], titles, final_title))

    # paused keeps the name for the 10 minutes; none takes it down
    app.media(state="paused", title=TITLE, artist=ARTIST, app=APP)
    time.sleep(0.4)
    L.check("paused keeps the player for its ten minutes", owned(address) is True)
    app.media(state="none", title="", artist="", app="", can=())
    L.check("none takes the player away", wait_owned(address, False, 3), owned(address))
    r = box.cli("media", "play")
    L.check("with nothing playing a media key says there is no music to control",
            r.returncode == 1 and r.stdout.strip() == "There's no music on your phone to control.",
            (r.returncode, r.stdout))

    # locked: no name, no properties, command refused; unlocked it comes back
    app.media()
    L.check("playing brings the player back", wait_owned(address, True, 4))
    box.cli("locked", "yes")
    L.check("locking the computer takes the name away", wait_owned(address, False, 4), owned(address))
    r = box.cli("media", "play")
    L.check("a media key while locked says Unlock this computer first.",
            r.returncode == 1 and r.stdout.strip() == "Unlock this computer first.", (r.returncode, r.stdout))
    try:
        get(address, PLAYER, "PlaybackStatus")
        locked_err = None
    except bus.DBusError as e:
        locked_err = e.name
    L.check("while locked no name and no property is on the bus",
            owned(address) is False and locked_err == "org.freedesktop.DBus.Error.ServiceUnknown",
            (owned(address), locked_err))
    box.cli("locked", "no")
    L.check("unlocking brings the player back without a new word from the phone", wait_owned(address, True, 4))

    # the app going away takes the player down; a new app without media is not ready
    app.close()
    L.check("the app gone takes the player away", wait_owned(address, False, 4))
    app = MusicApp(box)
    app.dial()
    app.hello(can=("share",))
    s = box.wait_state(lambda s: s["phone"]["app"] and "music" not in (s.get("ready") or []), 8)
    L.check("an older app without media is not ready", bool(s) and "music" not in s["ready"],
            s and s.get("ready"))
    app.media()
    time.sleep(0.4)
    L.check("a media word from an app that does not offer media is ignored", owned(address) is False)
    r = box.cli("media", "play")
    L.check("older app: the media command says the core phone_old sentence",
            r.returncode == 1 and r.stdout.strip() == OLD, (r.returncode, r.stdout))

    # titles never stand in the state or the log after all of this
    L.check("no title or artist is in the state or the log",
            TITLE not in json.dumps(box.state()) and TITLE2 not in json.dumps(box.state())
            and "Track C" not in json.dumps(box.state()) and TITLE not in box.log() and "Track C" not in box.log())

    # app left out: documented sentence on the switch, no ready name even with the app connected, same on the command
    other = L.Box(settings={"alerts": False})
    try:
        other.start()
        other.wait_state(lambda s: s["ready"] is not None, 8)
        r = other.cli("option", "music", "on")
        L.check("with the app left out, switching music on gives the documented sentence",
                r.returncode == 1 and r.stdout.strip() == LEFT_OUT, (r.returncode, r.stdout))
    finally:
        other.close()

    left = L.Box(settings={"alerts": False, "on": {"music": True}},
                 stand_ins={"screen": str(L.FAKE / "stand_in.py")})
    left.env["DBUS_SESSION_BUS_ADDRESS"] = address
    left_app = None
    try:
        left.start()
        left.cli("locked", "no")
        s = left.wait_state(lambda s: s.get("on", {}).get("music") is True
                            and "music" not in s.get("broken", []), 8)
        left_app = MusicApp(left)
        left_app.dial()
        left_app.hello()
        s = left.wait_state(lambda s: s["phone"]["app"] and s.get("ready") is not None, 8)
        L.check("with the app left out, music stays on and is not ready even with the app connected",
                bool(s) and "music" not in s["ready"], s and s.get("ready"))
        left_app.media()
        time.sleep(0.4)
        L.check("with the app left out, no player is on the session bus", owned(address) is False)
        r = left.cli("media", "play")
        L.check("with the app left out, a media key answers the documented sentence",
                r.returncode == 1 and r.stdout.strip() == LEFT_OUT, (r.returncode, r.stdout))
    finally:
        if left_app is not None:
            left_app.close()
        left.close()

    # unit: the 10 minute fall, the retry steps, an unknown state and a missing bus
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent/pk-music-test-bus"
    spec = importlib.util.spec_from_file_location("option_music_unit", L.SRC / "options" / "music" / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["option_music_unit"] = mod
    spec.loader.exec_module(mod)
    L.check("the pause keeps the name for 600 s and the retry steps are 1, 2, 5, 15, 30, 60",
            mod.KEEP == 600 and mod.STEPS == (1, 2, 5, 15, 30, 60), (mod.KEEP, mod.STEPS))
    L.check("the player name and the ready word are the public ones",
            mod.NAME == NAME and mod.Option.COMMANDS == ("media",), (mod.NAME, mod.Option.COMMANDS))

    class FakeBus:
        def __init__(self):
            self.sock = object()
            self.released = []
            self.on_lost = None

        async def call(self, dest, path, iface, member, sig="", *args):
            self.released.append((member, args))
            return [True]

        def close(self):
            self.sock = None

        def signal(self, *args):
            pass

    class Alerting:
        def __init__(self):
            self.asked = []

        def connected(self):
            return True

        async def ask(self, do, **kw):
            self.asked.append((do, kw))
            return {"ok": True}

    class Link:
        def __init__(self, can):
            self.can = can

    class Svc:
        def __init__(self, opt_on=True):
            self.on = opt_on
            self.lock = False
            self.can = {"app": frozenset(["media"]), "bridge": frozenset()}
            self.link = Link(self.can)
            self.alerting = Alerting()

        def option(self, name):
            return self.on if name == "music" else False

        def setting(self, key):
            return True

        def locked(self):
            return self.lock

        def spawn(self, coro):
            return asyncio.get_running_loop().create_task(coro)

        def part(self, name):
            return self.alerting if name == "alerting" else None

    async def unit():
        svc = Svc()
        opt = mod.Option(svc)
        fb = FakeBus()
        opt.bus, opt.held = fb, True
        opt.message("app", {"type": "media", "title": TITLE, "artist": ARTIST, "app": APP, "state": "playing",
                            "can": ["play", "pause", "next", "previous"]})
        paused_now = opt._why() is None
        opt.now["state"] = "paused"
        opt.last_playing = time.monotonic() - mod.KEEP + 60
        kept = opt._why() is None
        opt.last_playing = time.monotonic() - mod.KEEP - 1
        fell = opt._why() == "over"
        opt._sync()
        await asyncio.sleep(0.05)
        released = ("ReleaseName", (mod.NAME,)) in fb.released
        svc.on = False
        off = opt._why() == "over"
        return paused_now, kept, fell, released, off

    paused_now, kept, fell, released, off = asyncio.run(unit())
    L.check("playing wants the name; paused keeps it for 600 s; older paused goes; going releases the name",
            paused_now and kept and fell and released and off, (paused_now, kept, fell, released, off))

    async def unknown():
        svc = Svc()
        opt = mod.Option(svc)
        opt.message("app", {"type": "media", "state": "weird", "title": TITLE})
        return opt.now is None, opt.track[1]
    is_none, track0 = asyncio.run(unknown())
    L.check("an unknown state is ignored", is_none and track0 == 0, (is_none, track0))

    async def retry_steps():
        svc = Svc()
        opt = mod.Option(svc)
        waits = []

        def capture(name, delay, fn):
            waits.append((name, round(delay, 3)))

        opt._timer = capture
        opt._cancel = lambda name: None
        for _ in range(len(mod.STEPS) + 2):
            opt._later()
        return [w for n, w in waits if n == "retry"]

    steps = asyncio.run(retry_steps())
    L.check("a failed try waits 1, 2, 5, 15, 30, then every 60 s",
            steps == [1, 2, 5, 15, 30, 60, 60, 60], steps)

    async def no_bus():
        svc = Svc()
        opt = mod.Option(svc)
        delays = []
        opt._timer = lambda name, delay, fn: delays.append((name, delay))
        opt._sync = lambda: None
        await opt._open()
        return delays
    delays = asyncio.run(no_bus())
    L.check("a missing session bus is tried again later, not looped", delays and delays[0][0] == "retry",
            delays)

finally:
    if app is not None:
        app.close()
    if box is not None:
        box.close()
    for p in (notifyd, daemon):
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
