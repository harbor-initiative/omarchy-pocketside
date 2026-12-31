#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera stopped, switched off or the service stopped, while on and while starting: the picture goes dark, the
phone gets camera-stop, the notice goes, the program's input is closed and never killed, and nothing comes back by
itself."""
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

work = Path(tempfile.mkdtemp(prefix="option-camera-stop-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(work / sub)
    (work / "run").mkdir(parents=True, exist_ok=True)
    (work / "look").write_text("1")
    bin_dir = work / "bin"
    bin_dir.mkdir()
    decoder = bin_dir / "decoder"
    decoder.write_text('''#!/usr/bin/env python3
import json, os, select, sys
log = os.environ["PK_CAM_DECODER_LOG"]
def note(x):
    with open(log, "a") as f: f.write(json.dumps(x) + "\\n")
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
        elif kind == b"V" and n > 0 and not live:
            live = True; print("live", flush=True)
        elif kind == b"N":
            if live: live = False; print("dark", flush=True)
note({"exit": 0})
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
if cmd and cmd[-1] == "--check":
    print("chip ok", flush=True); sys.exit(0)
sys.exit(subprocess.run([os.environ["PK_CAM_DECODER"]], stdin=sys.stdin, stdout=sys.stdout).returncode)
''')
    bwrap.chmod(0o755)
    os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    os.environ["PK_CAM_DECODER"] = str(decoder)
    os.environ["PK_CAM_DECODER_LOG"] = str(work / "decoder.log")
    sys.path.insert(0, str(L.SERVICE))
    import common  # noqa: E402
    spec = importlib.util.spec_from_file_location("option_camera_stop_unit",
                                                  L.SRC / "options" / "camera" / "__init__.py")
    cam = importlib.util.module_from_spec(spec)
    sys.modules["option_camera_stop_unit"] = cam
    spec.loader.exec_module(cam)
    cam.PROGRAM = work / "data" / "camera" / "pocketside-camera"
    cam.HASH = cam.PROGRAM.parent / "source.sha256"
    cam.PROGRAM.parent.mkdir(parents=True, exist_ok=True)
    cam.PROGRAM.write_text("#!/bin/sh\n")
    cam.HASH.write_text(cam.source_hash())
    cam.TIMES.update({"ping": 0.1, "notice": 0.1, "mark": 0.1, "look": 0.02, "build": 2, "chip": 1, "start": 0.1,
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

    class Link:
        def __init__(self, svc):
            self.svc = svc
            self.bridge = object()
            self.can = {"bridge": frozenset({"camera"}), "app": frozenset({"camera"})}
            self.phone = {"net": "wifi"}
            self.tickets = {}
            self.requests = []
            self.gate = None
            self.cancelled = 0

        def at_home(self): return True

        def ticket(self, side, life=None):
            t = secrets.token_hex(16)
            fut = asyncio.get_running_loop().create_future()
            self.tickets[t] = fut
            return t, fut

        async def request(self, do, limit=None, **kw):
            if do == "camera-stop":
                self.svc.stops += 1
            self.requests.append((do, dict(kw)))
            if do == "ping": return {"ok": True}
            if do == "camera-start":
                if self.gate is not None:
                    try:
                        await self.gate.wait()
                    except asyncio.CancelledError:
                        self.cancelled += 1
                        raise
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
            self.svc.app_asks.append((do, dict(kw)))
            if kw.get("on") is True:
                return {"ok": True}
            self.svc.notice_offs += 1
            return {"ok": True}

    class Svc:
        def __init__(self):
            self.link = Link(self)
            self.alerting = Alerting(self)
            self.app_asks = []
            self.tasks = set()
            self.errors = []
            self.stops = 0
            self.notice_offs = 0

        def part(self, name): return self.alerting if name == "alerting" else None

        def locked(self): return False

        def publish(self): pass

        def tell(self, text): pass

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
            return json.dumps({"DP-1": {"levels": {"3": [
                {"namespace": "pocketside-camera", "w": 200, "h": 28}]}}})

    async def wait_until(pred, limit=3.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if pred():
                return True
            await asyncio.sleep(0.01)
        return pred()

    def dlog():
        p = work / "decoder.log"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    async def cancel_tasks(svc):
        for t in list(svc.tasks):
            t.cancel()
        if svc.tasks:
            await asyncio.gather(*svc.tasks, return_exceptions=True)

    async def main():
        # 1. stopped while the camera is on
        (work / "decoder.log").unlink(missing_ok=True)
        svc = Svc()
        o = cam.Option(svc)
        o.command(["camera", "on"], "")
        L.check("the camera is live before the stop",
                await wait_until(lambda: (o.state().get("camera") or {}).get("live") is True), o.state())
        proc = o.proc
        starts_before = len([1 for do, _ in svc.link.requests if do == "camera-start"])
        await o.stop()
        L.check("service stop: the camera state is off and dark", (o.state().get("camera") or {}).get("on") is False)
        L.check("service stop: camera-stop and the notice off went to the phone",
                svc.stops >= 1 and svc.notice_offs >= 1, (svc.stops, svc.notice_offs))
        L.check("service stop: the program received dark then its input closed, never killed",
                await wait_until(lambda: proc is not None and proc.returncode == 0
                                 and any(x.get("D") for x in dlog()) and any(x.get("eof") for x in dlog()), 2),
                (proc.returncode if proc else None, dlog()[-5:]))
        await asyncio.sleep(0.2)
        L.check("service stop: nothing starts again by itself",
                len([1 for do, _ in svc.link.requests if do == "camera-start"]) == starts_before
                and (o.state().get("camera") or {}).get("on") is False, svc.link.requests)
        await cancel_tasks(svc)
        L.check("no task raised while on", not svc.errors, svc.errors)

        # 2. stopped while starting, in camera-start
        (work / "decoder.log").unlink(missing_ok=True)
        svc = Svc()
        svc.link.gate = asyncio.Event()
        o = cam.Option(svc)
        o.command(["camera", "on"], "")
        L.check("starting: the phone notice was asked before camera-start",
                await wait_until(lambda: any(do == "camera-start" for do, _ in svc.link.requests), 2), svc.link.requests)
        L.check("starting: camera-start is still waiting for its answer", svc.link.cancelled == 0)
        proc = o.proc
        await o.stop()
        L.check("stopping while starting: camera-stop and notice off went to the phone",
                svc.stops >= 1 and svc.notice_offs >= 1, (svc.stops, svc.notice_offs))
        L.check("stopping while starting: the pending start was cancelled and no start came again",
                await wait_until(lambda: svc.link.cancelled >= 1, 2)
                and len([1 for do, _ in svc.link.requests if do == "camera-start"]) == 1,
                (svc.link.cancelled, svc.link.requests))
        L.check("stopping while starting: the program is dark and its input closed",
                await wait_until(lambda: proc is None or proc.returncode is not None, 2)
                and (proc is None or proc.returncode == 0), (proc.returncode if proc else None, dlog()[-5:]))
        await cancel_tasks(svc)
        L.check("no task raised while starting", not svc.errors, svc.errors)

    asyncio.run(main())
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
