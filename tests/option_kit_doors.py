#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The local web pages (doors) on the computer: check_local's names and ports; refused ports and the remote-control
probe; another user's listener and root only from the page in front; nothing listening and a non-web port; the state
and sentences of door PORT, stop, idle/long/lock closes and the phone closing a door; a page of this computer opens
a door and the phone's page; and a door never opens without a press."""
import asyncio
import http.server
import json
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

folder = L.SRC / "options" / "kit"
parts.load_file("option_kit_doors", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_kit_doors"]
D = sys.modules["option_kit_doors.doors"]


class Server:
    """A local HTTP server; remote=True answers /json/version and /json/list as a browser debugger does."""
    def __init__(self, remote=False, not_web=False):
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_HEAD(self):
                if not_web:
                    self.wfile.write(b"SMTP ready\r\n")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json" if remote else "text/html")
                self.end_headers()
                if remote and self.path in ("/json/version", "/json/list"):
                    self.wfile.write(b'{"webSocketDebuggerUrl":"ws://127.0.0.1/devtools"}')
                else:
                    self.wfile.write(b"<html><body>hello node.js</body></html>")

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


# check_local: names, ports and schemes
GOOD = [
    ("http://localhost:8080/a?b=1", "http://localhost:8080/a?b=1", 8080, "localhost", False),
    ("http://127.0.0.1:8080/x", "http://127.0.0.1:8080/x", 8080, "127.0.0.1", False),
    ("http://[::1]:8080/", "http://[::1]:8080/", 8080, "::1", False),
    ("https://localhost:8443/p", "https://localhost:8443/p", 8443, "localhost", True),
    ("http://0.0.0.0:9000/p", "http://localhost:9000/p", 9000, "localhost", False),
    ("http://[::]:9001/", "http://localhost:9001/", 9001, "localhost", False),
    ("http://app.localhost:9100/", "http://app.localhost:9100/", 9100, "app.localhost", False),
    ("http://localhost:9101/a%20b?c", "http://localhost:9101/a%20b?c", 9101, "localhost", False),
]
bad = []
for text, url, port, host, https in GOOD:
    got = D.check_local(text)
    if got != (url, port, host, https, None):
        bad.append((text, got))
L.check("check_local takes localhost, 127.0.0.1, ::1, *.localhost, 0.0.0.0 and [::]", not bad, bad)
BAD = [
    ("http://localhost/", "port"), ("http://localhost:80/", "port"), ("http://localhost:70000/", "not_web"),
    ("http://192.0.2.5:8080/", "local"), ("http://user@localhost:8080/", "user"),
    ("ftp://localhost:8080/", "not_web"), ("http://localhost:8080/a\nb", "not_web"),
    ("http://127.1:8080/", "local"), (None, "not_web"), ("http://localhost:8080/" + "x" * 8001, "long"),
]
wrong = [(t, D.check_local(t)[4]) for t, want in BAD if D.check_local(t)[4] != want]
L.check("check_local refuses bad ports, other users and other addresses", not wrong, wrong)
L.check("kit has one TEXT dict with the door sentences",
        isinstance(mod.TEXT, dict) and mod.TEXT["doors"] is D.TEXT["doors"]
        and isinstance(mod.TEXT["doors"], dict) and not hasattr(D, "WORDS"), type(mod.TEXT))
L.check("range sentence is as documented", D.TEXT["doors"]["range"] == "Give a port from 1024 to 65535.")
L.check("remote sentence is as documented",
        D.TEXT["doors"]["remote"] == "That port controls a browser or a program, so it stays here.")
L.check("old sentence is the core's phone_old",
        D.TEXT["doors"]["old"] == "Your phone's copy of Pocketside needs an update. Run pocketside update.",
        D.TEXT["doors"]["old"])

# listeners table parsing, both address families
TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:0BB8 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 12345 1 0
   1: 0100007F:0BB9 00000000:0000 01 00000000:00000000 00:00000000 00000000  1000        0 12346
   2: bad line
"""
TCP6 = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000000000000:1F90 00000000000000000000000000000000:0000 0A 0:0 00:0 0  0 0 54321
   1: 00000000000000000000000001000000:1F91 00000000000000000000000000000000:0000 0A 0:0 00:0 0  1000 0 54322
"""
rows = D.listeners(TCP, False)
L.check("tcp LISTEN rows are read; other states and bad rows left out",
        rows == [D.Row(D.V4("127.0.0.1"), 3000, 1000, 12345)], rows)
rows6 = D.listeners(TCP6, True)
L.check("tcp6 LISTEN rows are read (:: and ::1)",
        rows6 == [D.Row(D.V6("::"), 8080, 0, 54321), D.Row(D.V6("::1"), 8081, 1000, 54322)], rows6)

# remote-control probe: HTML pages that mention node.js are not a debugger
L.check("is_remote sees webSocketDebuggerUrl",
        D.is_remote(b'HTTP/1.1 200 OK\r\ncontent-type: application/json\r\n\r\n{"webSocketDebuggerUrl":"ws://x"}', b""))
L.check("is_remote sees node.js in a JSON version answer",
        D.is_remote(b'HTTP/1.1 200 OK\r\ncontent-type: application/json\r\n\r\n{"Browser":"node.js"}', b""))
L.check("is_remote ignores an HTML page served for every path",
        not D.is_remote(b'HTTP/1.1 200 OK\r\ncontent-type: text/html\r\n\r\n<html>node.js</html>',
                        b'HTTP/1.1 200 OK\r\ncontent-type: text/html\r\n\r\n<html>node.js</html>'))


class Kick:
    def set(self):
        pass


class FakeLink:
    def __init__(self):
        self.bridge = type("Bridge", (), {"kick": Kick()})()
        self.can = {"bridge": frozenset({"kit", "doors"})}
        self.requests = []
        self.answer = {"door-open": {"ok": True}, "door-close": {"ok": True}, "look": {
            "ok": True, "dark": False, "held": False, "base": "light", "mine": {"dark": None, "text": False}},
            "open-link": {"ok": True, "locked": False}}

    def connected(self):
        return True

    async def request(self, do, limit=None, **kw):
        self.requests.append((do, kw))
        ans = self.answer.get(do)
        return ans(kw) if callable(ans) else ans


class FakeSvc:
    def __init__(self):
        self.link = FakeLink()
        self.setting_port = 45678
        self.locked_value = False
        self.tasks = []
        self.published = 0
        self.files = None

    def setting(self, key):
        return self.setting_port if key == "port" else None

    def locked(self):
        return self.locked_value

    def spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self.tasks.append(t)
        return t

    def publish(self):
        self.published += 1

    def part(self, name):
        return None

    def do(self, cmd, said=None):
        return True, ""


svc = FakeSvc()
opt = mod.Option(svc)
L.check("no door is open before any press, and the bridge is asked nothing",
        opt.state()["kit"]["doors"] == [] and svc.link.requests == [], (opt.state(), svc.link.requests))


async def rules():
    # refused ports including our own port and the settings port; break: a refused port opens nothing
    for port in (47561, 5037, 5041, 5555, 9222, 9229, 2375, 2376, 2379, 5984, 6443, 9200, 10250, 11434, 15672, 8384,
                 45678):
        code = await opt.doors.open(port, "localhost", None, True)
        if code != "remote" or opt.doors.doors or any(r[0] == "door-open" for r in svc.link.requests):
            return ("refused", port, code, opt.doors.doors, svc.link.requests)
    return None


rr = asyncio.run(rules())
L.check("break: a refused port opens: refused ports and the settings port stay here, no door, no phone request",
        rr is None, rr)

# a real local page: opens on the phone; another user's row; root from the front only
srv = Server()
remote = Server(remote=True)
not_web = Server(not_web=True)
try:
    real_rows = D.read_listeners

    def rows_for(*extra):
        return [D.Row(D.V4("127.0.0.1"), srv.port, os.getuid(), 9001),
                D.Row(D.V4("127.0.0.1"), remote.port, os.getuid(), 9002),
                D.Row(D.V4("127.0.0.1"), not_web.port, os.getuid(), 9003)] + list(extra)

    D.read_listeners = rows_for
    try:
        async def page_rows():
            code = await opt.doors.open(srv.port, "localhost", None, False)
            if code is not None or srv.port not in opt.doors.doors:
                return ("open", code, srv.port)
            if opt.doors.sentence("open", srv.port) != f"localhost:{srv.port} is on your phone.":
                return ("sentence",)
            code = await opt.doors.open(remote.port, "localhost", None, True)
            if code != "remote" or remote.port in opt.doors.doors:
                return ("remote-probe", code)
            code = await opt.doors.open(not_web.port, "localhost", None, True)
            if code != "http":
                return ("http", code)
            # another user's listener: owner, unless root and the page in front
            D.read_listeners = lambda: [D.Row(D.V4("127.0.0.1"), srv.port, 4242, 9100)]
            code = await opt.doors.open(srv.port, "localhost", None, False)
            if code != "owner":
                return ("owner", code)
            D.read_listeners = lambda: [D.Row(D.V4("127.0.0.1"), srv.port, 0, 9200)]
            if await opt.doors.open(srv.port, "localhost", None, False) != "owner":
                return ("root-no-front",)
            code = await opt.doors.open(srv.port, "localhost", None, True)
            if code is not None:
                return ("root-front", code)
            # nothing listens
            D.read_listeners = lambda: []
            if await opt.doors.open(srv.port, "localhost", None, True) != "nothing":
                return ("nothing",)
            D.read_listeners = rows_for
            return None

        result = asyncio.run(page_rows())
        L.check("break: a refused port opens / remote-control probe / owner / root-only-from-front / nothing",
                result is None, result)
        # first returns slow for a silent port
        silent = L.free_port()
        w = asyncio.run(opt.doors.first("127.0.0.1", silent, False, 0.2))
        L.check("a port that says nothing for the whole wait is slow", w == "slow", w)
    finally:
        D.read_listeners = real_rows
finally:
    srv.close()
    remote.close()
    not_web.close()

# timers and closes: idle, 8 hours, locked, phone closes it
async def timer_case():
    E = D.Door(2000, ["localhost"], False, False, "127.0.0.1", 1)
    now = D.boottime()
    E.start, E.last = now - 2000, now - 2000
    opt.doors.doors = {2000: E}
    opt.doors.check()
    await asyncio.sleep(0)
    return opt.doors.said

said = asyncio.run(timer_case())
L.check("a door 30 minutes unused closes with the half-hour sentence",
        not opt.doors.doors and said and said["text"] == "localhost:2000 was closed: nothing used it for half an hour.", said)

async def long_case():
    E = D.Door(2001, ["localhost"], False, False, "127.0.0.1", 1)
    now = D.boottime()
    E.start, E.last = now - D.MOST - 1, now
    opt.doors.doors = {2001: E}
    opt.doors.check()
    await asyncio.sleep(0)
    return opt.doors.said

said = asyncio.run(long_case())
L.check("a door open 8 hours closes with the 8-hour sentence",
        not opt.doors.doors and said and said["text"] == "localhost:2001 was closed after 8 hours.", said)

async def lock_case():
    E = D.Door(2002, ["localhost"], False, False, "127.0.0.1", 1)
    now = D.boottime()
    E.start, E.last = now, now - D.LOCKED - 1
    opt.doors.doors = {2002: E}
    svc.locked_value = True
    opt.doors.locked_changed()
    svc.locked_value = False
    await asyncio.sleep(0)
    return opt.doors.said

said = asyncio.run(lock_case())
L.check("a locked computer 10 minutes with no use closes the door with the lock sentence",
        not opt.doors.doors and said and said["text"] == "localhost:2002 was closed: this computer is locked.", said)

async def phone_case():
    E = D.Door(2003, ["localhost"], False, False, "127.0.0.1", 1)
    opt.doors.doors = {2003: E}
    opt.doors.message("bridge", {"type": "door-closed", "port": 2003, "why": "failed"})
    await asyncio.sleep(0)
    return opt.doors.said

said = asyncio.run(phone_case())
L.check("the phone closing a door says to send it again",
        not opt.doors.doors and said and said["text"] == "Your phone closed localhost:2003. Send it again.", said)

# lock during a press: a door does not open after the lock, and the command answers locked
press_srv = Server()
try:
    D.read_listeners = lambda: [D.Row(D.V4("127.0.0.1"), press_srv.port, os.getuid(), 9901)]

    async def stopped_before_case():
        started, release = asyncio.Event(), asyncio.Event()
        original = opt.doors.find
        async def slow(*a, **kw):
            started.set()
            await release.wait()
            return "localhost", 9901, None
        opt.doors.find = slow
        opt.doors.doors = {}
        opt.doors.said = None
        svc.link.requests.clear()
        try:
            task = asyncio.ensure_future(opt.doors.say_of(press_srv.port))
            await started.wait()
            opt.doors.halt(press_srv.port)
            release.set()
            await task
            return dict(opt.doors.doors), opt.doors.said, list(svc.link.requests)
        finally:
            opt.doors.find = original

    doors, said, calls = asyncio.run(stopped_before_case())
    L.check("a door stopped before it opened says so and sends no door-open",
            not doors and said and said["ok"] is False
            and said["text"] == f"localhost:{press_srv.port} was stopped before it opened."
            and not any(r[0] == "door-open" for r in calls), (doors, said, calls))

    async def lock_during_case():
        started, release = asyncio.Event(), asyncio.Event()
        original = opt.doors.find
        async def slow(*a, **kw):
            started.set()
            await release.wait()
            return "localhost", 9901, None
        opt.doors.find = slow
        opt.doors.doors = {}
        opt.doors.said = None
        svc.locked_value = False
        svc.link.requests.clear()
        try:
            task = asyncio.ensure_future(opt.doors.say_of(press_srv.port))
            await started.wait()
            svc.locked_value = True
            opt.doors.locked_changed()
            release.set()
            await task
            out = (dict(opt.doors.doors), opt.doors.said, list(svc.link.requests))
        finally:
            opt.doors.find = original
            svc.locked_value = False
        return out

    doors, said, calls = asyncio.run(lock_during_case())
    L.check("break: a lock during a press: no door opens and door PORT says Unlock this computer first.",
            not doors and said and said["ok"] is False
            and said["text"] == "Unlock this computer first."
            and not any(r[0] == "door-open" for r in calls), (doors, said, calls))

    async def lock_after_phone_case():
        original = opt.doors.find
        original_answer = svc.link.answer["door-open"]
        async def instant(*a, **kw):
            return "localhost", 9901, None
        def answered(kw):
            svc.locked_value = True
            return {"ok": True}
        opt.doors.find = instant
        svc.link.answer["door-open"] = answered
        opt.doors.doors = {}
        opt.doors.said = None
        svc.locked_value = False
        svc.link.requests.clear()
        try:
            await opt.doors.say_of(press_srv.port)
            await asyncio.sleep(0.05)
            return dict(opt.doors.doors), opt.doors.said, list(svc.link.requests)
        finally:
            opt.doors.find = original
            svc.link.answer["door-open"] = original_answer
            svc.locked_value = False

    doors, said, calls = asyncio.run(lock_after_phone_case())
    L.check("a lock while the phone opened the door closes it again and says locked",
            not doors and said and said["text"] == "Unlock this computer first."
            and any(r[0] == "door-close" and r[1].get("port") == press_srv.port for r in calls)
            and not any(r[0] == "door-open" and r[1].get("port") == press_srv.port
                        for r in calls[1:]), (doors, said, calls))

    async def link_loss_case(age):
        E = D.Door(press_srv.port, ["localhost"], False, False, "127.0.0.1", 9901)
        opt.doors.doors = {press_srv.port: E}
        opt.doors.said = None
        opt.doors.lost_at = D.boottime() - age
        svc.link.requests.clear()
        opt.doors.connected("bridge")
        await asyncio.sleep(0.08)
        return dict(opt.doors.doors), opt.doors.said, list(svc.link.requests)

    doors, said, calls = asyncio.run(link_loss_case(10))
    L.check("within 75 s a returning link asks the phone again for the door",
            press_srv.port in doors and said is None
            and any(r[0] == "door-open" and r[1].get("port") == press_srv.port for r in calls), (doors, said, calls))
    doors, said, calls = asyncio.run(link_loss_case(76))
    L.check("break: after 75 s a returning link closes the door with the lost sentence and opens nothing",
            not doors and said and said["ok"] is False
            and said["text"] == f"Your phone closed localhost:{press_srv.port}. Send it again."
            and not any(r[0] == "door-open" for r in calls), (doors, said, calls))
    opt.doors.lost_at = None
    opt.doors.disconnected("bridge")
    L.check("Option link loss marks when the bridge went",
            opt.doors.lost_at is not None, opt.doors.lost_at)
    opt.doors.lost_at = None
finally:
    D.read_listeners = real_rows
    press_srv.close()

# busy while a door is open, a log runs, or the look is held
E = D.Door(2004, ["localhost"], False, False, "127.0.0.1", 1)
opt.doors.doors = {2004: E}
busy_door = opt.busy()
opt.doors.doors = {}
opt.logging = True
busy_log = opt.busy()
opt.logging = False
opt.look = {"held": True, "dark": True, "text": False, "base": "light"}
busy_look = opt.busy()
opt.look = None
L.check("busy() is true with a door open, a log running, or the look held",
        busy_door and busy_log and busy_look and not opt.busy(), (busy_door, busy_log, busy_look, opt.busy()))
L.check("doors buffer is 32 KB", D.BUF == 32768, D.BUF)

# service integration: door PORT, page sent, no door without a press, refused port, locked refusal, card
class Phone(L.Peer):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.opened = []

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = L.Peer.answer(self, m)
            r["can"] = ["screen", "kit", "doors", "open-link"]
            return r
        if do == "look":
            return {"re": m["id"], "ok": True, "dark": False, "held": False, "base": "light",
                    "mine": {"dark": None, "text": False}}
        if do in ("door-open", "door-close"):
            return {"re": m["id"], "ok": True}
        if do == "open-link":
            self.opened.append(m.get("url"))
            return {"re": m["id"], "ok": True, "locked": False}
        return super().answer(m)


SCREEN2 = '''import parts
class Part(parts.Part):
    def __init__(self, svc):
        super().__init__(svc)
    def names(self):
        return ["screen", "sound"]
    def state(self):
        return {"screen": {"state": "closed", "error": None, "ratio": None, "corner": None}, "sound": True}
    async def leave_app(self):
        pass
'''
box = L.Box(settings={"on": {"kit": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py")})
(box.dir / "screen_stand.py").write_text(SCREEN2)
box.stand_ins["screen"] = str(box.dir / "screen_stand.py")
box.start()
web = Server()
try:
    box.command(["locked", "no"])
    phone = Phone(box).dial()
    L.check("kit is ready with the bridge's kit and doors",
            bool(box.wait_state(lambda s: "kit" in s.get("ready", []), 8)), box.state() and box.state().get("ready"))
    s = box.state()
    L.check("at rest no door is open and the bridge was never asked for one",
            s["kit"]["doors"] == [] and not any(m.get("do") == "door-open" for m in phone.seen),
            (s.get("kit"), [m for m in phone.seen if m.get("do") == "door-open"]))
    r = box.cli("door", str(web.port))
    s = box.wait_state(lambda s: any(d["port"] == web.port for d in s.get("kit", {}).get("doors", [])), 8)
    L.check("door PORT opens after checking the local web page and says localhost:PORT is on your phone.",
            r.returncode == 0 and r.stdout.strip() == f"localhost:{web.port} is on your phone." and bool(s),
            (r.returncode, r.stdout, s and s.get("kit")))
    L.check("the bridge was asked to open the door",
            any(m.get("do") == "door-open" and m.get("port") == web.port for m in phone.seen),
            [m for m in phone.seen if m.get("do") == "door-open"])
    r = box.cli("door", "stop", str(web.port))
    s = box.wait_state(lambda s: s.get("kit", {}).get("doors") == [], 5)
    L.check("door stop closes the door and asks the bridge to close it",
            r.returncode == 0 and bool(s)
            and any(m.get("do") == "door-close" and m.get("port") == web.port for m in phone.seen),
            (r.returncode, s and s.get("kit"), [m for m in phone.seen if m.get("do") == "door-close"]))

    # refused port: no door, sentence, no door-open
    before = sum(1 for m in phone.seen if m.get("do") == "door-open")
    r = box.cli("door", "47561")
    s = box.state()
    L.check("break: a refused port opens: 47561 is refused with its sentence and no door opens",
            r.returncode == 1 and r.stdout.strip() == D.TEXT["doors"]["remote"]
            and s["kit"]["doors"] == [] and sum(1 for m in phone.seen if m.get("do") == "door-open") == before,
            (r.returncode, r.stdout, s.get("kit")))

    # a local page sent from the computer opens the door, opens the link and shows a card
    r = box.cli("page", "-", text=f"http://localhost:{web.port}/start\n")
    s = box.wait_state(lambda s: any(d["port"] == web.port for d in s.get("kit", {}).get("doors", [])), 8)
    card = L.until(6, lambda: next((
        x for x in ([json.loads(l) for l in (box.fake_dir / "notify.log").read_text().splitlines()]
                    if (box.fake_dir / "notify.log").exists() else [])
        if x.get("summary") == f"localhost:{web.port} is on your phone"), None))
    L.check("a page of this computer opens a door, opens the link and shows the card",
            r.returncode == 0 and bool(s) and f"http://localhost:{web.port}/start" in phone.opened and bool(card),
            (r.returncode, r.stdout, s and s.get("kit"), phone.opened, card))
    r = box.cli("door", "stop", str(web.port))
    box.wait_state(lambda s: s.get("kit", {}).get("doors") == [], 5)

    # no port or one under 1024 in a sent page
    r = box.cli("page", "-", text="http://localhost:80/\n")
    L.check("a page with no port or under 1024 says Give a port from 1024 to 65535.",
            r.returncode == 1 and r.stdout.strip() == D.TEXT["doors"]["range"], (r.returncode, r.stdout))

    # locked computer: door PORT refuses, state says null
    box.command(["locked", "yes"])
    ok, text = box.command(["door", str(web.port)])
    L.check("while locked a door cannot be opened",
            not ok and text == "Unlock this computer first.", (ok, text))
    s = box.state()
    L.check("while locked the state's apps are empty and said is null",
            s["kit"]["said"] is None and s["kit"]["apps"] == [], s.get("kit"))
    box.command(["locked", "no"])
finally:
    web.close()
    box.close()
L.finish()
