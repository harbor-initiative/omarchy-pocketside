# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Switched off while it runs, and the service stopped while it runs: the player's name is let go on the session bus
(also checked directly while that bus connection is still open), the timers are gone, and a new run with music off
loads nothing and holds no state key."""
import asyncio
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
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
DBUS_IFACE, DBUS_PATH = "org.freedesktop.DBus", "/org/freedesktop/DBus"
TITLE, ARTIST, APP = "Example Song", "Example Artist", "Example Player"


class MusicApp(L.Peer):
    def __init__(self, box):
        super().__init__(box, who="app")

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "media":
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def hello(self):
        self.send({"type": "hello", "can": ["share", "media"], "battery": 80, "charging": False})

    def media(self):
        self.send({"type": "media", "title": TITLE, "artist": ARTIST, "app": APP, "state": "playing",
                   "can": ["play", "pause", "next", "previous"]})


work = Path(tempfile.mkdtemp(prefix="pk-music-stop-"))
address = f"unix:path={work}/bus"
daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--nopidfile", f"--address={address}"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
boxes = []
try:
    L.until(10, lambda: (work / "bus").exists())

    def name_has_owner():
        async def run():
            b = bus.Bus(address)
            await b.connect()
            try:
                return (await b.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "NameHasOwner", "s", NAME))[0]
            finally:
                b.close()
        return asyncio.run(run())

    # direct: stop lets the name go while the bus connection itself stays open in the bus daemon
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = address
    spec = importlib.util.spec_from_file_location("option_music_stop_unit", L.SRC / "options" / "music" / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["option_music_stop_unit"] = mod
    spec.loader.exec_module(mod)

    class Alerting:
        async def ask(self, do, **kw):
            return {"ok": True}

    class Link:
        def __init__(self, can):
            self.can = can

    class Svc:
        def __init__(self):
            self.can = {"app": frozenset(["media"]), "bridge": frozenset()}
            self.link = Link(self.can)
            self.alerting = Alerting()

        def option(self, name):
            return name == "music"

        def setting(self, key):
            return True

        def locked(self):
            return False

        def spawn(self, coro):
            return asyncio.get_running_loop().create_task(coro)

        def part(self, name):
            return self.alerting if name == "alerting" else None

    async def unit():
        svc = Svc()
        opt = mod.Option(svc)
        opt.message("app", {"type": "media", "title": TITLE, "artist": ARTIST, "app": APP, "state": "playing",
                            "can": ["play", "pause", "next", "previous"]})
        for _ in range(100):
            if opt.held and opt.bus is not None:
                break
            await asyncio.sleep(0.03)
        held = opt.held and opt.bus is not None
        check_bus = bus.Bus(address)
        await check_bus.connect()
        before = (await check_bus.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "NameHasOwner", "s", NAME))[0]
        await opt.stop()
        after = (await check_bus.call(DBUS_IFACE, DBUS_PATH, DBUS_IFACE, "NameHasOwner", "s", NAME))[0]
        check_bus.close()
        return held, before, after, opt.bus, opt.timers, opt.held

    held, before, after, left_bus, left_timers, still_held = asyncio.run(unit())
    L.check("before stop the option holds the name on the session bus", held and before is True,
            (held, before))
    L.check("break: stop leaves no name on the bus, no connection and no timer",
            after is False and left_bus is None and left_timers == {} and still_held is False,
            (after, left_bus, left_timers, still_held))

    def new_box():
        b = L.Box(settings={"on": {"music": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")})
        b.env["DBUS_SESSION_BUS_ADDRESS"] = address
        b.start()
        boxes.append(b)
        b.cli("locked", "no")
        app = MusicApp(b)
        app.dial()
        app.hello()
        b.wait_state(lambda s: s["phone"]["app"] and "music" in (s.get("ready") or []), 8)
        app.media()
        L.check("the player holds its name while the phone plays", bool(L.until(5, lambda: name_has_owner())))
        return b, app

    # switched off while it runs, then the service stops for the restart
    box, app = new_box()
    r = box.cli("option", "music", "off")
    L.check("switching music off while it runs is accepted and asks for a restart",
            r.returncode == 0 and "restarting" in r.stdout, (r.returncode, r.stdout))
    t0 = time.monotonic()
    box.stop()
    box.proc = None
    took = time.monotonic() - t0
    L.check("stopping after the switch ends the service within 5 s and lets the name go",
            took < 5 and name_has_owner() is False, (took, name_has_owner()))
    app.close()
    box.start()
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    ok, mods = box.command(["modules"])
    L.check("a new run with music off loads nothing, names nothing, and holds no state key",
            bool(s) and "option_music" not in mods and "music" not in s["ready"] and "music" not in s
            and s["on"]["music"] is False, (mods, s and s.get("ready")))
    L.check("with music off no name is on the bus", name_has_owner() is False)
    box.close()
    boxes.remove(box)

    # the service is stopped while it runs
    box2, app2 = new_box()
    t0 = time.monotonic()
    box2.stop()
    took = time.monotonic() - t0
    L.check("the service stopped while it runs ends within 5 s and lets the name go",
            took < 5 and box2.proc.poll() is not None and name_has_owner() is False,
            (took, box2.proc.poll(), name_has_owner()))
    app2.close()
    box2.close()
    boxes.remove(box2)
finally:
    for b in boxes:
        b.close()
    if daemon.poll() is None:
        daemon.terminate()
        try:
            daemon.wait(5)
        except subprocess.TimeoutExpired:
            daemon.kill()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
