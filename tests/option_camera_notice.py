#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera's notice on both sides: the start order sign -> phone notice -> camera-start, the undo order dark ->
camera-stop -> notice off, no camera-start until the sign and the phone's notice are confirmed, a refused
notice ends it, and a sign that vanishes while the camera runs ends it after three looks."""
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

work = Path(tempfile.mkdtemp(prefix="option-camera-notice-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(work / sub)
    (work / "run").mkdir(parents=True, exist_ok=True)
    (work / "look").write_text("1")
    order_file = work / "order.log"
    bin_dir = work / "bin"
    bin_dir.mkdir()
    decoder = bin_dir / "decoder"
    decoder.write_text('''#!/usr/bin/env python3
import json, os, select, sys
log = os.environ["PK_CAM_DECODER_LOG"]
def note(x):
    with open(log, "a") as f: f.write(json.dumps(x) + "\\n")
with open(os.environ["PK_CAM_ORDER"], "a") as f: f.write("decoder-start\\n")
print("looked 1", flush=True)
print("dark", flush=True)
buf, live = b"", False
while True:
    r, _, _ = select.select([0], [], [], 0.02)
    if not r: continue
    data = os.read(0, 65536)
    if not data:
        note({"eof": True}); break
    buf += data
    while len(buf) >= 5:
        kind, n = buf[0:1], int.from_bytes(buf[1:5], "big")
        if len(buf) < 5 + n: break
        buf = buf[5 + n:]
        if kind == b"D":
            note({"D": True})
            if live: live = False; print("dark", flush=True)
        elif kind == b"N":
            if live: live = False; print("dark", flush=True)
        elif kind == b"V" and n > 0 and not live:
            live = True; print("live", flush=True)
''')
    decoder.chmod(0o755)
    bwrap = bin_dir / "bwrap"
    bwrap.write_text('''#!/usr/bin/env python3
import os, subprocess, sys
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--proc": 1, "--dev": 1, "--dev-bind": 2, "--tmpfs": 1,
         "--setenv": 2}
flags = {"--unshare-all", "--new-session", "--clearenv"}
i = 0
while i < len(args):
    if args[i] in flags: i += 1
    elif args[i] in pairs: i += 1 + pairs[args[i]]
    elif args[i].startswith("--"): sys.exit(2)
    else: break
cmd = args[i:]
with open(os.environ["PK_CAM_ORDER"], "a") as f:
    f.write("bwrap --check\\n" if cmd and cmd[-1] == "--check" else "bwrap decoder\\n")
if cmd and cmd[-1] == "--check":
    print("chip ok", flush=True); sys.exit(0)
sys.exit(subprocess.run([os.environ["PK_CAM_DECODER"]], stdin=sys.stdin, stdout=sys.stdout).returncode)
''')
    bwrap.chmod(0o755)
    os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    os.environ["PK_CAM_DECODER"] = str(decoder)
    os.environ["PK_CAM_DECODER_LOG"] = str(work / "decoder.log")
    os.environ["PK_CAM_ORDER"] = str(order_file)
    sys.path.insert(0, str(L.SERVICE))
    import common  # noqa: E402
    spec = importlib.util.spec_from_file_location("option_camera_notice_unit",
                                                  L.SRC / "options" / "camera" / "__init__.py")
    cam = importlib.util.module_from_spec(spec)
    sys.modules["option_camera_notice_unit"] = cam
    spec.loader.exec_module(cam)
    cam.PROGRAM = work / "data" / "camera" / "pocketside-camera"
    cam.HASH = cam.PROGRAM.parent / "source.sha256"
    cam.PROGRAM.parent.mkdir(parents=True, exist_ok=True)
    cam.PROGRAM.write_text("#!/bin/sh\n")
    cam.HASH.write_text(cam.source_hash())
    cam.TIMES.update({"ping": 0.1, "notice": 0.1, "mark": 0.12, "look": 0.02, "build": 2, "chip": 1, "start": 0.1,
                      "ticket": 0.2, "picture": 0.25, "pipe": 0.2, "beat": 0.05, "beat_wait": 0.1, "watch": 0.06,
                      "nobody": 5, "link": 5, "app": 5, "two": 5, "ask": 5, "twice": 5, "linger": 0.2,
                      "after_look": 0.08, "stop": 0.25, "cause": 0.05, "again": 0.02, "stall": 5,
                      "taken": (5, 5, 5), "held": 5})

    def stream_bytes():
        session = bytes([0x80, 0, 0, 0]) + struct.pack(">II", 1280, 720)
        body = b"\x00\x00\x00\x01\x65data"
        return b"h264" + session + bytes(8) + struct.pack(">I", len(body)) + body

    class FeedReader:
        def __init__(self):
            self.buf, self.done, self.wake = stream_bytes(), False, asyncio.Event()

        async def readexactly(self, n):
            while len(self.buf) < n:
                if self.done:
                    raise asyncio.IncompleteReadError(self.buf, n)
                self.wake.clear()
                await self.wake.wait()
            out, self.buf = self.buf[:n], self.buf[n:]
            return out

    class FakeWriter:
        def close(self): pass

    def dark_seen():
        p = work / "decoder.log"
        return p.exists() and any(json.loads(x).get("D") for x in p.read_text().splitlines())

    class Link:
        def __init__(self, svc):
            self.svc = svc
            self.bridge = object()
            self.can = {"bridge": frozenset({"camera"}), "app": frozenset({"camera"})}
            self.phone = {"net": "wifi"}
            self.tickets = {}
            self.events = svc.events

        def at_home(self): return True

        def ticket(self, side, life=None):
            t = secrets.token_hex(16)
            fut = asyncio.get_running_loop().create_future()
            self.tickets[t] = fut
            return t, fut

        async def request(self, do, limit=None, **kw):
            if do == "camera-stop":
                end = time.monotonic() + 0.5
                while not dark_seen() and time.monotonic() < end:
                    await asyncio.sleep(0.01)
                self.svc.stops += 1
            self.svc.mark(do)
            self.events.append((do, {"dark": dark_seen(), "facing": kw.get("facing"), "stops": self.svc.stops}))
            if do == "ping": return {"ok": True}
            if do == "camera-start":
                fut = self.tickets.get(kw.get("ticket"))
                if fut and not fut.done():
                    fut.set_result((FeedReader(), FakeWriter()))
                return {"ok": True}
            if do == "camera-beat": return {"ok": True, "open": True}
            if do == "camera-stop": return {"ok": True}
            return {"ok": False, "error": "unknown_verb"}

        def heard(self, m): return False

    class Alerting:
        def __init__(self, svc): self.svc = svc

        def connected(self): return True

        async def ask(self, do, limit=None, **kw):
            self.svc.mark("app-on" if kw.get("on") is True else "app-off")
            self.svc.events.append(("app-on" if kw.get("on") is True else "app-off",
                                    {"dark": dark_seen(), "stops": self.svc.stops}))
            if kw.get("on") is True:
                return {"ok": True} if self.svc.notice_ok else {"ok": False, "error": "no_notice"}
            self.svc.notice_offs += 1
            return {"ok": True}

    class Svc:
        def __init__(self):
            self.events = []
            self.link = Link(self)
            self.alerting = Alerting(self)
            self.tells = []
            self.sign = True
            self.notice_ok = True
            self.notice_offs = 0
            self.stops = 0
            self.tasks = set()
            self.errors = []

        def part(self, name): return self.alerting if name == "alerting" else None

        def locked(self): return False

        def publish(self): pass

        def tell(self, text): self.tells.append(text)

        def mark(self, line):
            with open(order_file, "a") as f:
                f.write(line + "\n")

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
                self.mark("sign-ok")
                self.events.append(("sign-ok", {}))
                return json.dumps({"DP-1": {"levels": {"3": [
                    {"namespace": "pocketside-camera", "w": 200, "h": 28}]}}})
            self.mark("sign-no")
            self.events.append(("sign-no", {}))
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
        return svc, cam.Option(svc)

    def names(svc):
        return [e[0] for e in svc.events]

    def order_log():
        return order_file.read_text().splitlines() if order_file.exists() else []

    async def main():
        # 1. order: sign seen, then program built/checked/started, then notice, then camera-start
        order_file.write_text("")
        svc, o = fresh()
        o.command(["camera", "on"], "")
        L.check("the camera comes live", await wait_until(
            lambda: (o.state().get("camera") or {}).get("live") is True), o.state())
        ev = svc.events
        order = names(svc)
        i_sign = order.index("sign-ok")
        i_notice = order.index("app-on")
        i_start = order.index("camera-start")
        L.check("start order: sign on screen, then phone notice, then camera-start",
                i_sign < i_notice < i_start, ev[:10])
        lines = order_log()
        i_sign_ev = lines.index("sign-ok")
        i_check_ev = lines.index("bwrap --check")
        i_dec_ev = lines.index("decoder-start")
        i_notice_ev = lines.index("app-on")
        i_start_ev = lines.index("camera-start")
        L.check("start order includes program: sign -> bwrap check -> decoder -> notice -> camera-start",
                i_sign_ev < i_check_ev < i_dec_ev < i_notice_ev < i_start_ev, lines[:16])
        L.check("no camera-start came before the sign was seen",
                all(e[0] != "camera-start" for e in ev[:i_sign]), ev[:i_sign])
        L.check("camera-start came after the notice was confirmed", ev[i_notice][1]["stops"] == 0
                and ev[i_start][0] == "camera-start", ev[i_notice:i_start + 1])
        # 2. undo order: dark -> camera-stop -> notice off
        ev.clear()
        o.command(["camera", "off"], "")
        L.check("the camera turns off", await wait_until(
            lambda: (o.state().get("camera") or {}).get("on") is False and svc.notice_offs >= 1), o.state())
        order = names(svc)
        i_stop = order.index("camera-stop")
        i_off = order.index("app-off")
        L.check("undo order: camera-stop before the notice goes", i_stop < i_off, ev)
        L.check("the program went dark before camera-stop", ev[i_stop][1]["dark"] is True, ev[i_stop])
        L.check("the notice goes after the camera is stopped", ev[i_off][1]["stops"] >= 1, ev[i_off])
        await cleanup(o, svc)
        L.check("no task raised", not svc.errors, svc.errors)

        # 3. no sign, no build, no decoder, no notice ask and no camera-start
        order_file.write_text("")
        old_hash = cam.HASH.read_text()
        cam.HASH.unlink()
        fake_build = work / "fake-build.sh"
        fake_build.write_text('#!/bin/sh\necho build >> "$PK_CAM_ORDER"\nexit 1\n')
        fake_build.chmod(0o755)
        old_build = cam.BUILD
        cam.BUILD = fake_build
        svc, o = fresh()
        svc.sign = False
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["sign"] in svc.tells, 2)
        lines = order_log()
        L.check("with no sign seen the sign sentence comes and no notice or camera starts",
                ok and not any(x in names(svc) for x in ("app-on", "camera-start")), (svc.tells, svc.events))
        L.check("no camera-start is present in any request", all(e[0] != "camera-start" for e in svc.events),
                svc.events)
        L.check("no build, bwrap check or decoder start happens before the sign is confirmed",
                not any(x == "build" or x.startswith("bwrap") or x == "decoder-start" for x in lines), lines)
        cam.BUILD = old_build
        cam.HASH.write_text(old_hash)
        await cleanup(o, svc)

        # 4. notice refused, no camera-start
        svc, o = fresh()
        svc.notice_ok = False
        o.command(["camera", "on"], "")
        ok = await wait_until(lambda: cam.TEXT["notice"] in svc.tells, 2)
        L.check("with the phone notice refused no camera starts",
                ok and not any(e[0] == "camera-start" for e in svc.events), (svc.tells, svc.events))
        L.check("the notice off is asked to clear a possible earlier notice", svc.notice_offs >= 1, svc.notice_offs)
        await cleanup(o, svc)

        # 5. sign vanishes while live: three looks apart ends it
        svc, o = fresh()
        o.command(["camera", "on"], "")
        await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True)
        svc.sign = False
        ok = await wait_until(lambda: cam.TEXT["sign"] in svc.tells, 2)
        L.check("a sign that vanishes for three looks ends the camera with the sign sentence",
                ok and (o.state().get("camera") or {}).get("on") is False, svc.tells)
        L.check("the vanished sign also takes the camera and notice back",
                any(e[0] == "camera-stop" for e in svc.events) and svc.notice_offs >= 1, svc.events[-6:])
        await cleanup(o, svc)
        L.check("no task raised at the end", not svc.errors, svc.errors)

    asyncio.run(main())
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
