#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera's life on the computer side: refusals (locked, no link, old part, not on the same network), a start only
on a press, the order ping -> sign -> program -> notice -> camera, state shape, told/facing/turn, VA-API refusal,
program failure, sign and notice failures, phone ended reasons, taken ladder, stall breaks, lost link and app away,
nobody looking, the two hour question and keep, computer lock and sleep, camera off, and browser answers.
Uses a fake bridge, app, bwrap and boxed program with shortened times."""
import asyncio
import importlib.util
import json
import os
import secrets
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="option-camera-life-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(work / sub)
    (work / "run").mkdir(parents=True, exist_ok=True)
    bin_dir = work / "bin"
    bin_dir.mkdir()
    logs = work / "logs"
    logs.mkdir()
    decoder = bin_dir / "decoder"
    decoder.write_text('''#!/usr/bin/env python3
import json, os, select, sys
log = os.environ["PK_CAM_DECODER_LOG"]
marker = os.environ.get("PK_CAM_LOOK", "")
def note(s):
    with open(log, "a") as f: f.write(json.dumps(s) + "\\n")
print("looked 0", flush=True)
print("dark", flush=True)
buf, live, last = b"", False, None
while True:
    r, _, _ = select.select([0], [], [], 0.02)
    if r:
        data = os.read(0, 65536)
        if not data:
            note({"eof": True}); break
        buf += data
        while len(buf) >= 5:
            kind, n = buf[0:1], int.from_bytes(buf[1:5], "big")
            if len(buf) < 5 + n: break
            body, buf = buf[5:5 + n], buf[5 + n:]
            if kind == b"T": note({"T": body[0] if body else -1})
            elif kind == b"N":
                if live: live = False; print("dark", flush=True)
            elif kind == b"D":
                note({"D": True})
                if live: live = False; print("dark", flush=True)
            elif kind == b"V" and n > 0 and not live:
                live = True; print("live", flush=True)
    if marker:
        try: want = open(marker).read().strip()
        except OSError: want = "0"
        if want != last:
            last = want
            print("looked " + ("1" if want == "1" else "0"), flush=True)
''')
    decoder.chmod(0o755)
    bwrap = bin_dir / "bwrap"
    bwrap.write_text('''#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--proc": 1, "--dev": 1, "--dev-bind": 2, "--tmpfs": 1,
         "--setenv": 2}
flags = {"--unshare-all", "--new-session", "--clearenv"}
i = 0
while i < len(args):
    a = args[i]
    if a in flags: i += 1
    elif a in pairs: i += 1 + pairs[a]
    elif a.startswith("--"): sys.exit(2)
    else: break
cmd = args[i:]
with open(os.environ["PK_CAM_BWRAP_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "cmd": cmd}) + "\\n")
if cmd and cmd[-1] == "--check":
    chip = "ok"
    p = os.environ.get("PK_CAM_CHIP", "")
    if p and os.path.exists(p): chip = open(p).read().strip() or "ok"
    print("chip " + chip, flush=True)
    sys.exit(0)
if os.environ.get("PK_CAM_BWRAP_FAIL") == "1": sys.exit(1)
p = subprocess.run([os.environ["PK_CAM_DECODER"]], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)
sys.exit(p.returncode)
''')
    bwrap.chmod(0o755)
    os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    os.environ["PK_CAM_DECODER"] = str(decoder)
    os.environ["PK_CAM_DECODER_LOG"] = str(logs / "decoder.log")
    os.environ["PK_CAM_BWRAP_LOG"] = str(logs / "bwrap.log")
    os.environ["PK_CAM_CHIP"] = str(work / "chip")
    os.environ["PK_CAM_LOOK"] = str(work / "look")
    sys.path.insert(0, str(L.SERVICE))
    import common  # noqa: E402
    spec = importlib.util.spec_from_file_location("option_camera_life_unit",
                                                  L.SRC / "options" / "camera" / "__init__.py")
    cam = importlib.util.module_from_spec(spec)
    sys.modules["option_camera_life_unit"] = cam
    spec.loader.exec_module(cam)

    cam.PROGRAM = work / "data" / "camera" / "pocketside-camera"
    cam.HASH = cam.PROGRAM.parent / "source.sha256"
    cam.PROGRAM.parent.mkdir(parents=True, exist_ok=True)
    cam.PROGRAM.write_text("#!/bin/sh\n")
    cam.HASH.write_text(cam.source_hash())
    (work / "look").write_text("1")
    cam.TIMES.update({"ping": 0.15, "notice": 0.15, "mark": 0.15, "look": 0.02, "build": 2, "chip": 1, "start": 0.15,
                      "ticket": 0.2, "picture": 0.25, "pipe": 0.2, "beat": 0.05, "beat_wait": 0.15, "watch": 0.08,
                      "nobody": 1.2, "link": 0.4, "app": 0.35, "two": 3.0, "ask": 0.2, "twice": 0.35,
                      "linger": 0.25, "after_look": 0.1, "stop": 0.25, "cause": 0.08, "again": 0.04, "stall": 5.0,
                      "taken": (0.03, 0.05, 0.07), "held": 0.2})

    def stream_bytes():
        session = bytes([0x80, 0, 0, 0]) + struct.pack(">II", 1280, 720)
        body = b"\x00\x00\x00\x01\x65data"
        head = bytes(8) + struct.pack(">I", len(body))
        return b"h264" + session + head + body

    class FeedReader:
        def __init__(self):
            self.buf, self.done, self.wake = b"", False, asyncio.Event()

        def feed(self, data):
            self.buf += data
            self.wake.set()

        async def readexactly(self, n):
            while len(self.buf) < n:
                if self.done:
                    raise asyncio.IncompleteReadError(self.buf, n)
                self.wake.clear()
                await self.wake.wait()
            out, self.buf = self.buf[:n], self.buf[n:]
            return out

    class FakeWriter:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class Link:
        def __init__(self, svc):
            self.svc = svc
            self.bridge = object()
            self.can = {"bridge": frozenset({"camera"}), "app": frozenset({"camera"})}
            self.phone = {"net": "wifi"}
            self.home = True
            self.requests = []
            self.tickets = {}
            self.up = True
            self.beat_open = True
            self.start_reply = {"ok": True}
            self.stop_reply = {"ok": True}
            self.stream_feed = True
            self.stream_error = None

        def at_home(self):
            return self.home

        def ticket(self, side, life=None):
            t = secrets.token_hex(16)
            fut = asyncio.get_running_loop().create_future()
            self.tickets[t] = fut
            return t, fut

        async def request(self, do, limit=None, **kw):
            self.svc.events.append((do,))
            self.requests.append((do, dict(kw)))
            if do == "ping":
                return {"ok": True} if self.up else None
            if do == "camera-start":
                if self.start_reply.get("ok") is True:
                    fut = self.tickets.get(kw.get("ticket"))
                    if fut is not None and not fut.done():
                        r, w = FeedReader(), FakeWriter()
                        if self.stream_feed:
                            r.feed(stream_bytes())
                        if self.stream_error:
                            r.feed(self.stream_error)
                            r.done = True
                        fut.set_result((r, w))
                        self.svc.last_writer = w
                return dict(self.start_reply)
            if do == "camera-beat":
                return {"ok": True, "open": self.beat_open}
            if do == "camera-stop":
                return dict(self.stop_reply) if self.stop_reply is not None else None
            return {"ok": False, "error": "unknown_verb"}

        def heard(self, m):
            return False

    class Alerting:
        def __init__(self, svc):
            self.svc = svc

        def connected(self):
            return self.svc.app_connected

        async def ask(self, do, limit=None, **kw):
            self.svc.events.append(("app", do, bool(kw.get("on"))))
            self.svc.app_asks.append((do, dict(kw)))
            if kw.get("on") is True:
                return {"ok": True} if self.svc.notice_ok else {"ok": False, "error": "no_notice"}
            self.svc.notice_offs += 1
            return {"ok": True}

    class Svc:
        def __init__(self):
            self.link = Link(self)
            self.alerting = Alerting(self)
            self.events = []
            self.app_asks = []
            self.tells = []
            self.published = 0
            self.lock = False
            self.sign = True
            self.notice_ok = True
            self.app_connected = True
            self.notice_offs = 0
            self.tasks = set()
            self.errors = []
            self.last_writer = None

        def part(self, name):
            return self.alerting if name == "alerting" else None

        def locked(self):
            return self.lock

        def publish(self):
            self.published += 1

        def tell(self, text):
            self.tells.append(text)

        def spawn(self, coro):
            t = asyncio.get_running_loop().create_task(coro)
            self.tasks.add(t)

            def done(task):
                self.tasks.discard(task)
                if not task.cancelled() and task.exception():
                    self.errors.append(task.exception())
            t.add_done_callback(done)
            return t

        async def hypr(self, *args):
            if self.sign:
                self.events.append(("sign-ok",))
                return json.dumps({"DP-1": {"levels": {"3": [
                    {"namespace": "pocketside-camera", "w": 200, "h": 28}]}}})
            self.events.append(("sign-no",))
            return json.dumps({"DP-1": {"levels": {}}})

    async def wait_until(pred, limit=3.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if pred():
                return True
            await asyncio.sleep(0.01)
        return pred()

    async def cleanup(o, svc):
        try:
            await o.stop()
        except Exception as e:
            svc.errors.append(e)
        for t in list(svc.tasks):
            t.cancel()
        if svc.tasks:
            await asyncio.gather(*svc.tasks, return_exceptions=True)

    def fresh():
        svc = Svc()
        o = cam.Option(svc)
        o.denied_now = o.denied_now           # keep
        return svc, o

    async def main():
        # A. refusals and a normal start, order and state
        svc, o = fresh()
        svc.lock = True
        L.check("locked: camera on is refused with the locked sentence",
                o.command(["camera", "on"], "") == (False, "Unlock this computer first."))
        svc.lock = False
        saved, svc.link.bridge = svc.link.bridge, None
        L.check("no link: camera on is refused with the reach sentence",
                o.command(["camera", "on"], "") == (False, "Can't reach your phone."))
        svc.link.bridge = saved
        svc.app_connected = False
        L.check("app away: camera on is refused with the reach sentence",
                o.command(["camera", "on"], "") == (False, "Can't reach your phone."))
        svc.app_connected = True
        svc.link.can["app"] = frozenset()
        L.check("old phone part: camera on gives the core update sentence",
                o.command(["camera", "on"], "") == (False, common.LINK_TEXT["phone_old"]))
        svc.link.can["app"] = frozenset({"camera"})
        svc.link.home = False
        L.check("not on the same network: camera on is refused with the Wi-Fi sentence",
                o.command(["camera", "on"], "") ==
                (False, "For the camera, put your phone and this computer on the same Wi-Fi."))
        svc.link.home = True
        svc.events.clear()
        r = o.command(["camera", "on"], "")
        L.check("a press starts the camera and answers ok", r == (True, ""), r)
        L.check("the life comes on live",
                await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True), o.state())
        st = o.state()["camera"]
        L.check("the camera state has exactly the documented keys",
                set(st) == {"on", "live", "used", "facing", "ask", "why", "since", "denied", "told"}, st)
        L.check("no name of the phone is in the camera state", "Example" not in json.dumps(st), st)
        order = [e[0] if e[0] not in ("app",) else ("app-on" if e[2] else "app-off") for e in svc.events
                 if e[0] != "sign-no"]
        first_sign = order.index("sign-ok")
        first_notice = order.index("app-on")
        first_start = order.index("camera-start")
        L.check("start order: sign seen, then the phone notice, then camera-start",
                first_sign < first_notice < first_start, svc.events[:12])
        starts = [kw for do, kw in svc.link.requests if do == "camera-start"]
        L.check("camera-start has facing back, a 32 hex ticket and version 5.0.1",
                len(starts) == 1 and starts[0].get("facing") == "back"
                and len(starts[0].get("ticket", "")) == 32 and starts[0].get("version") == "5.0.1", starts)
        L.check("camera on again while on starts nothing twice and answers ok",
                o.command(["camera", "on"], "") == (True, "") and len(
                    [1 for do, _ in svc.link.requests if do == "camera-start"]) == 1)
        # front and turn
        svc.events.clear()
        L.check("front changes the camera", o.command(["camera", "front"], "") == (True, ""))
        L.check("turn sends a quarter turn to the program", o.command(["camera", "turn"], "") == (True, ""))
        L.check("the memory keeps facing and told, at most 1 KB",
                (common.STATE / "camera.json").exists()
                and len((common.STATE / "camera.json").read_text()) <= 1024
                and json.loads((common.STATE / "camera.json").read_text()) == {"facing": "front", "told": False})
        L.check("front restarts the camera with facing front",
                await wait_until(lambda: any(do == "camera-start" and kw.get("facing") == "front"
                                             for do, kw in svc.link.requests), 4)
                and await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True, 4), o.state())
        await asyncio.sleep(0.1)
        dlog = [json.loads(x) for x in (logs / "decoder.log").read_text().splitlines()] \
            if (logs / "decoder.log").exists() else []
        L.check("the program received the turn frame and the dark frame",
                any(x.get("T") == 1 for x in dlog) and any(x.get("D") for x in dlog), dlog[-8:])
        starts = [kw for do, kw in svc.link.requests if do == "camera-start"]
        L.check("after front, camera-start used the front camera and camera-stop ended the old one",
                any(kw.get("facing") == "front" for kw in starts)
                and any(do == "camera-stop" for do, _ in svc.link.requests), starts)
        # told and browser denied/again
        svc.events.clear()
        L.check("camera told is accepted and clears told", o.command(["camera", "told"], "") == (True, ""))
        L.check("told is kept in the memory", json.loads((common.STATE / "camera.json").read_text())["told"] is True)
        svc.denied_calls = []
        async def fake_store(method, sig, *args):
            svc.denied_calls.append((method, args))
            if method == "Lookup":
                return [{"firefox": ["no"], "google-chrome": ["yes"]}]
            return None
        o.store = fake_store
        await o.denied_now()
        L.check("browser answers: firefox denied is listed under its store name",
                (o.state().get("camera") or {}).get("denied") == ["firefox"], o.state())
        o.store = lambda *a, **k: asyncio.sleep(0, result=None)
        await o.forget("firefox")
        L.check("Ask again that cannot reach the store says the sentence",
                "That didn't work. Try again." in svc.tells, svc.tells)
        await cleanup(o, svc)
        L.check("no task raised", not svc.errors, svc.errors)

        # B. VA-API no, program failure, box missing
        (work / "chip").write_text("no")
        svc, o = fresh()
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["chip"] in svc.tells, 2)
        L.check("chip no: camera stays off with the graphics chip sentence",
                ok and not any(do == "camera-start" for do, _ in svc.link.requests)
                and not any(e[0] == "app" and e[2] for e in svc.events), (svc.tells, svc.events))
        await cleanup(o, svc)
        (work / "chip").write_text("ok")
        old_build = cam.BUILD
        cam.BUILD = work / "missing-build.sh"
        if cam.HASH.exists(): cam.HASH.unlink()
        svc, o = fresh()
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["program"] in svc.tells, 2)
        L.check("program cannot be built: the program sentence, nothing started",
                ok and not any(do == "camera-start" for do, _ in svc.link.requests), svc.tells)
        await cleanup(o, svc)
        cam.BUILD = old_build
        cam.HASH.write_text(cam.source_hash())
        old_bwrap = cam.BWRAP
        cam.BWRAP = None
        svc, o = fresh()
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["program"] in svc.tells, 2)
        L.check("without bwrap the program cannot start and nothing runs",
                ok and not any(do == "camera-start" for do, _ in svc.link.requests), svc.tells)
        cam.BWRAP = old_bwrap
        await cleanup(o, svc)

        # C. sign missing and notice refused
        svc, o = fresh()
        svc.sign = False
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["sign"] in svc.tells, 2)
        L.check("sign cannot be shown: the sign sentence and no notice or camera-start",
                ok and not any(e[0] == "app" and e[2] for e in svc.events)
                and not any(do == "camera-start" for do, _ in svc.link.requests), (svc.tells, svc.events))
        await cleanup(o, svc)
        svc, o = fresh()
        svc.notice_ok = False
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["notice"] in svc.tells, 2)
        L.check("phone notice refused: the notice sentence and no camera-start",
                ok and not any(do == "camera-start" for do, _ in svc.link.requests), svc.tells)
        await cleanup(o, svc)

        # D. camera did not start
        svc, o = fresh()
        svc.link.start_reply = {"ok": False, "error": "failed"}
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["didnt"] in svc.tells, 2)
        L.check("phone camera does not start: the didnt sentence and the camera off",
                ok and (o.state().get("camera") or {}).get("on") is False, (svc.tells, o.state()))
        await cleanup(o, svc)

        # E. phone ended reasons: policy, hot, low; taken ladder; app Stop
        for why, sentence in (("off", cam.TEXT["policy"]), ("hot", cam.TEXT["hot"]), ("low", cam.TEXT["low"])):
            svc, o = fresh()
            o.command(["camera", "on"], "")
            await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
            o.message("bridge", {"type": "camera-ended", "why": why})
            ok = await wait_until(lambda: sentence in svc.tells, 1.5)
            L.check(f"camera-ended {why}: the camera turns off with its sentence",
                    ok and (o.state().get("camera") or {}).get("on") is False, svc.tells)
            await cleanup(o, svc)
        svc, o = fresh()
        o.command(["camera", "on"], "")
        for _ in range(4):
            await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True, 1.5)
            o.message("bridge", {"type": "camera-ended", "why": "taken"})
            await asyncio.sleep(0.01)
        ok = await wait_until(lambda: cam.TEXT["taken"] in svc.tells, 2)
        L.check("another app takes the camera: after the fourth taken try it gives the taken sentence",
                ok and (o.state().get("camera") or {}).get("on") is False, svc.tells)
        await cleanup(o, svc)
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        o.message("app", {"type": "camera", "stop": True})
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("on") is False, 1.5)
        L.check("Stop on the phone ends it with no sentence and takes down the notice",
                ok and svc.tells == [] and svc.notice_offs >= 1, (svc.tells, svc.notice_offs))
        await cleanup(o, svc)

        # F. stream breaks twice within 30 s -> broke
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        # end the current stream, wait for the one more try, then fail again
        o.pump_task.cancel()
        o.signal("break", "failed")
        L.check("the one more try starts the camera again",
                await wait_until(lambda: len([1 for do, _ in svc.link.requests if do == "camera-start"]) >= 2
                                 and (o.state().get("camera") or {}).get("live") is True, 2), svc.link.requests)
        o.signal("break", "failed")
        ok = await wait_until(lambda: cam.TEXT["broke"] in svc.tells, 2)
        L.check("twice a failed stream within 30 s ends with the broke sentence",
                ok and (o.state().get("camera") or {}).get("on") is False, svc.tells)
        await cleanup(o, svc)
        # no picture for 5 s also breaks and tries once more: twice ends with the broke sentence
        old_stall = cam.TIMES["stall"]
        cam.TIMES["stall"] = 0.12
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        ok = await wait_until(lambda: cam.TEXT["broke"] in svc.tells, 3)
        L.check("no picture twice ends with the broke sentence",
                ok and (o.state().get("camera") or {}).get("on") is False, svc.tells)
        await cleanup(o, svc)
        cam.TIMES["stall"] = old_stall

        # G. link lost then gone, and app away gone
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        old = svc.link.bridge
        svc.link.bridge = None
        o.disconnected("bridge")
        L.check("a lost link shows paused link while the camera stays on",
                await wait_until(lambda: (o.state().get("camera") or {}).get("why") == "link", 1),
                o.state())
        ok = await wait_until(lambda: cam.TEXT["gone"] in svc.tells, 2)
        L.check("link lost for 120 s ends with the gone sentence", ok, svc.tells)
        svc.link.bridge = old
        await cleanup(o, svc)
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        svc.app_connected = False
        o.disconnected("app")
        ok = await wait_until(lambda: cam.TEXT["gone"] in svc.tells, 2)
        L.check("app away 20 s ends with the gone sentence", ok, svc.tells)
        await cleanup(o, svc)

        # H. nobody looks, two hours ask/keep, lock/sleep, off
        (work / "look").write_text("0")
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        ok = await wait_until(lambda: cam.TEXT["nobody"] in svc.tells, 2.5)
        L.check("nothing looks for 120 s ends with the nobody sentence", ok, svc.tells)
        await cleanup(o, svc)
        (work / "look").write_text("1")
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("ask") is True, 5)
        L.check("after 2 hours the keep question stands in the state", ok, o.state())
        L.check("camera keep clears the question", o.command(["camera", "keep"], "") == (True, "")
                and (o.state().get("camera") or {}).get("ask") is False, o.state())
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("ask") is True, 5)
        ok2 = await wait_until(lambda: cam.TEXT["two"] in svc.tells, 2)
        L.check("no answer in 60 s ends with the two hour sentence", ok and ok2, svc.tells)
        await cleanup(o, svc)
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        svc.lock = True
        o.locked_changed()
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("on") is False, 1.5)
        L.check("computer lock: off at once, state on is false, no sentence yet",
                ok and cam.TEXT["lock"] not in svc.tells, (o.state(), svc.tells))
        svc.lock = False
        o.locked_changed()
        L.check("after unlocking the lock sentence is told", cam.TEXT["lock"] in svc.tells, svc.tells)
        await cleanup(o, svc)
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        o.woke()
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("on") is False, 1.5)
        L.check("sleep ends the camera at once and tells the lock sentence",
                ok and cam.TEXT["lock"] in svc.tells, svc.tells)
        await cleanup(o, svc)

        # I. camera off command
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        L.check("camera off is accepted", o.command(["camera", "off"], "") == (True, ""))
        ok = await wait_until(lambda: (o.state().get("camera") or {}).get("on") is False, 1.5)
        L.check("camera off turns off with no sentence, sends camera-stop and notice off",
                ok and svc.tells == []
                and any(do == "camera-stop" for do, _ in svc.link.requests) and svc.notice_offs >= 1,
                (svc.tells, svc.link.requests, svc.notice_offs))
        await cleanup(o, svc)
        L.check("no task raised in the whole run", not svc.errors, svc.errors)

    asyncio.run(main())
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
