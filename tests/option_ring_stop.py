# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping ring: switched off while it rings stops the ringing (after the restart the app is no longer told to load
ring, and its hook stops the sound and disables .Ring); a service stop ends within 5 s and drops the app link, so the
phone's own 30 s timer ends the sound; Option.stop sends ring off and clears the state.
Breaks checked: the phone rings on (ring still loaded after switch-off, or no ring off from Option.stop)."""
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402


class App(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, who="app", **kw)
        self.rings = []

    def hello(self):
        self.dial()
        self.send({"type": "hello", "can": ["ring"], "battery": 80, "charging": False})
        L.until(5, lambda: any(m.get("do") == "hello" for m in self.seen))
        return self

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "ring":
            self.rings.append(m)
            return {"re": m["id"], "ok": True}
        return super().answer(m)


def connect(box, wait_ready=True):
    app = App(box).hello()
    if wait_ready and not box.wait_state(lambda s: "ring" in (s.get("ready") or []), 8):
        raise AssertionError(("ring not ready", box.state() and box.state().get("ready")))
    return app


def ring_on(box, app):
    r = box.cli("ring", "on")
    m = L.until(5, lambda: next((x for x in app.rings if x.get("on") is True), None))
    if not (r.returncode == 0 and m):
        raise AssertionError((r.returncode, r.stdout, app.rings))
    app.send({"type": "ringing", "on": True})
    if not box.wait_state(lambda s: s.get("ring") == {"ringing": True}, 5):
        raise AssertionError(("not ringing", box.state() and box.state().get("ring")))


box = L.Box(settings={"on": {"ring": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    app = connect(box)
    ring_on(box, app)

    # switched off while ringing: setting off, systemd restart asked, and after the restart the app is no longer
    # told to load ring (so its Ring option stops the ringing and its .Ring component is disabled)
    r = box.cli("option", "ring", "off")
    L.check("switched off while ringing: accepted and asks for a restart",
            r.returncode == 0 and "ring is off" in r.stdout and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("switched off while ringing: the setting is written off",
            json.loads((box.config / "settings.json").read_text())["on"]["ring"] is False)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switched off while ringing: systemd is asked to restart",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
    started = time.monotonic()
    box.stop()
    took = time.monotonic() - started
    L.check("switched off while ringing: the service ends within 5 s", took < 5.0, round(took, 2))
    L.check("switched off while ringing: the log says the option went off and why it restarts",
            "option ring is off" in box.log() and "restarting itself after a change of ring" in box.log(),
            box.log()[-300:])
    box.start()
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    ok, mods = box.command(["modules"])
    box.cli("locked", "no")
    app2 = connect(box, wait_ready=False)
    hello = L.until(5, lambda: next((m for m in app2.seen if m.get("do") == "hello" and "options" in m), None))
    L.check("break: the phone rings on: after the option is off and the service restarts, ring is not loaded and "
            "the hello to the app no longer names it",
            bool(s) and "ring" not in s.get("ready", []) and not (ok and "option_ring" in mods)
            and bool(hello) and "ring" not in hello.get("options", []),
            (s and s.get("ready"), mods, hello))
finally:
    box.close()

# service stopped while ringing (ring still on in settings)
box = L.Box(settings={"on": {"ring": True}},
            stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    app = connect(box)
    ring_on(box, app)
    started = time.monotonic()
    box.stop()
    took = time.monotonic() - started
    L.check("service stopped while ringing: it ends within 5 s", took < 5.0, round(took, 2))
    L.check("service stopped while ringing: the app link is gone, so the phone's own 30 s timer ends it "
            "(the timer is tested in option_ring_app)",
            bool(L.until(3, lambda: app.closed.is_set() and "service stopped" in box.log())),
            (app.closed.is_set(), box.log()[-200:]))
finally:
    box.close()

# Option.stop directly: sends ring off, clears the state, and does not wait when the app is away
sys.path.insert(0, str(L.SRC / "service"))
import parts  # noqa: E402
folder = L.SRC / "options" / "ring"
parts.load_file("option_ring_stopcheck", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_ring_stopcheck"]


class FakeLink:
    can = {"app": frozenset({"ring"})}

    def connected(self):
        return True


class FakeAlerting:
    def __init__(self):
        self.connected_up = True
        self.asked = []

    def connected(self):
        return self.connected_up

    def out(self):
        return False

    async def ask(self, do, limit=5, **kw):
        self.asked.append((do, kw))
        return {"ok": True}

    def say(self, text):
        pass


class FakeSvc:
    def __init__(self):
        self.alerting = FakeAlerting()
        self.link = FakeLink()
        self.published = 0

    def part(self, name):
        return self.alerting if name == "alerting" else None

    def setting(self, key):
        return None

    def spawn(self, coro):
        return asyncio.get_running_loop().create_task(coro)

    def publish(self):
        self.published += 1


async def stops():
    svc = FakeSvc()
    o = mod.Option(svc)
    o.message("app", {"type": "ringing", "on": True})
    before = svc.published
    await o.stop()
    sent = list(svc.alerting.asked)
    state = o.state()
    svc2 = FakeSvc()
    svc2.alerting.connected_up = False
    o2 = mod.Option(svc2)
    o2.message("app", {"type": "ringing", "on": True})
    started = time.monotonic()
    await o2.stop()
    quiet_time = time.monotonic() - started
    return sent, state, svc.published > before, svc2.alerting.asked, o2.state(), quiet_time


sent, state, published, asked2, state2, quiet_time = asyncio.run(stops())
L.check("Option.stop sends ring off and clears ringing in the state",
        sent == [("ring", {"on": False})] and state == {"ring": {"ringing": False}}
        and published, (sent, state, published))
L.check("break: the phone rings on: Option.stop with the app away still clears the state and ends at once",
        asked2 == [] and state2 == {"ring": {"ringing": False}} and quiet_time < 0.5, (asked2, state2, quiet_time))
L.finish()
