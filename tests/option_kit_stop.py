#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Switched off, and the service stopped, with a door open, a log running, an install asked and the look set: within
5 s the door closes for all, the log is stopped and its stream ends, the look goes back, and a card that is still up
installs nothing after the restart. Breaks checked: a door or log left, the look left changed, a card that still
installs."""
import hashlib
import http.server
import json
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as FP  # noqa: E402

SIGNER = "00112233445566778899aabbccddeeff" * 2
APK = b"PK\x03\x04" + b"stop test" * 20


class Web:
    def __init__(self):
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_HEAD(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html>page</html>")

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Bridge(FP.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.sha = None
        self.look_state = {"dark": False, "text": False, "held": False, "base": "light",
                           "mine": {"dark": None, "text": False}}
        self.look_backs = 0
        self.door_closes = []
        self.applog_stops = 0
        self.installs = []
        self.log_socks = []
        self.log_started = threading.Event()
        self.log_closed = threading.Event()
        self.log_threads = []

    def fields(self):
        return {"dark": self.look_state["dark"], "held": self.look_state["held"], "base": self.look_state["base"],
                "mine": dict(self.look_state["mine"])}

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = L.Peer.answer(self, m)
            r["can"] = ["screen", "kit", "doors"]
            return r
        if do == "look":
            return {"re": m["id"], "ok": True, **self.fields()}
        if do == "look-set":
            if m.get("dark") is not None:
                self.look_state["dark"] = m["dark"]
                self.look_state["mine"]["dark"] = m["dark"]
            if m.get("text") is not None:
                self.look_state["text"] = m["text"]
                self.look_state["mine"]["text"] = m["text"]
            self.look_state["held"] = True
            return {"re": m["id"], "ok": True, **self.fields()}
        if do == "look-back":
            self.look_backs += 1
            self.look_state = {"dark": False, "text": False, "held": False, "base": "light",
                               "mine": {"dark": None, "text": False}}
            return {"re": m["id"], "ok": True, **self.fields()}
        if do == "door-open":
            return {"re": m["id"], "ok": True}
        if do == "door-close":
            self.door_closes.append(m)
            return {"re": m["id"], "ok": True}
        if do == "apk-info":
            return {"re": m["id"], "ok": True, "package": "com.example.app", "label": "Example App",
                    "version": "1.0", "code": 1, "signer": SIGNER, "test": False, "debug": True,
                    "sha": self.sha, "have": None}
        if do == "apk-install":
            self.installs.append(m)
            return {"re": m["id"], "ok": True}
        if do == "apk-keep":
            return {"re": m["id"], "ok": True, "listed": True}
        if do == "apk-drop":
            return {"re": m["id"], "ok": True}
        if do == "applog-start":
            t = threading.Thread(target=self.start_log, args=(m,), daemon=True)
            self.log_threads.append(t)
            t.start()
            return None
        if do == "applog-stop":
            self.applog_stops += 1
            for s in list(self.log_socks):
                try: s.close()
                except OSError: pass
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def start_log(self, m):
        try:
            sock = self.dial_data(m["ticket"])
        except OSError:
            return
        self.log_socks.append(sock)
        self.log_closed.clear()
        self.send({"re": m["id"], "ok": True, "package": "com.example.app", "label": "Example App"})
        self.log_started.set()
        sock.settimeout(0.1)
        try:
            while True:
                sock.sendall(b"line of the log\n")
                try:
                    if sock.recv(1) == b"":
                        break
                except socket.timeout:
                    pass
                time.sleep(0.1)
        except (OSError, ValueError):
            pass
        self.log_closed.set()

    def verb_put(self, m):
        sock = self.dial_data(m["ticket"])
        try:
            body = FP.read_exact(sock, m["size"])
            digest = FP.read_exact(sock, 32)
        finally:
            sock.close()
        if digest != hashlib.sha256(body).digest():
            return {"ok": False, "error": "checksum"}
        self.sha = hashlib.sha256(body).hexdigest()
        if m.get("to") == "kit":
            return {"ok": True, "file": "0123456789abcdef"}
        return {"ok": True, "name": m["name"], "listed": True}


def popups(box):
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


web = Web()
SCREEN = '''import parts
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
(box.dir / "screen_stand.py").write_text(SCREEN)
box.stand_ins["screen"] = str(box.dir / "screen_stand.py")
box.start()
bridge = None
try:
    box.command(["locked", "no"])
    bridge = Bridge(box).dial()
    L.check("kit is ready", bool(box.wait_state(lambda s: "kit" in s.get("ready", []), 8)),
            box.state() and box.state().get("ready"))

    # a door open
    r = box.cli("door", str(web.port))
    L.check("a door is open before the stop",
            r.returncode == 0 and bool(box.wait_state(
                lambda s: any(d["port"] == web.port for d in s.get("kit", {}).get("doors", [])), 8)),
            (r.returncode, r.stdout, box.state() and box.state().get("kit")))

    # the look set from here
    r = box.cli("look", "dark", "on")
    L.check("the look is set from here before the stop",
            r.returncode == 0 and bool(box.wait_state(
                lambda s: (s.get("kit", {}).get("look") or {}).get("held") is True, 5))
            and bridge.look_state["dark"] is True, (r.returncode, box.state() and box.state().get("kit")))
    L.check("the log says kit: look set", "option kit: look set" in box.log(), box.log()[-300:])

    # an install asked: card up, nothing installed yet
    apk = box.dir / "stop.apk"
    apk.write_bytes(APK)
    box.cli("send", str(apk))
    q = L.until(6, lambda: next((r for r in popups(box)
                                 if r.get("summary") == "Install Example App 1.0 on your phone?"), None))
    L.check("an install is asked and waits for its card", bool(q) and bridge.installs == [], (q, bridge.installs))
    install_argv = next(a[1] for a in q["actions"] if a[0] == "Install")

    # a log running on a terminal connection
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(str(box.pocketside_run / "ctl.sock"))
    s.sendall(json.dumps({"cmd": ["applog"]}).encode() + b"\n")
    f = s.makefile("rb")
    head = json.loads(f.readline(65536))
    L.check("a log is running before the stop",
            head.get("ok") is True and bridge.log_started.wait(5) and not bridge.log_closed.is_set(), head)

    # computer locks while the log runs: the log ends with the lock sentence
    box.command(["locked", "yes"])
    locked_state = box.wait_state(lambda s: s.get("kit", {}).get("apps") == []
                                  and s.get("kit", {}).get("said") is None, 5)
    L.check("while locked the state shows no apps and no said",
            bool(locked_state) and (locked_state["kit"].get("look") or {}).get("held") is True,
            locked_state and locked_state.get("kit"))
    tail = []
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        try:
            line = f.readline()
        except (OSError, TimeoutError):
            break
        if not line:
            break
        tail.append(line.decode(errors="replace").rstrip("\n"))
        if tail[-1] == "This computer was locked.":
            break
    L.check("a log ends with This computer was locked. when the computer locks",
            tail and tail[-1] == "This computer was locked.", tail[-5:])
    s.close()
    box.command(["locked", "no"])
    box.wait_state(lambda s: (s.get("kit", {}).get("look") or {}).get("held") is True, 5)
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(str(box.pocketside_run / "ctl.sock"))
    s.sendall(json.dumps({"cmd": ["applog"]}).encode() + b"\n")
    f = s.makefile("rb")
    head = json.loads(f.readline(65536))
    L.until(5, lambda: len(bridge.log_socks) >= 2)
    L.check("a second log runs before the stop",
            head.get("ok") is True and len(bridge.log_socks) >= 2 and not bridge.log_closed.is_set(),
            (head, len(bridge.log_socks), bridge.log_closed.is_set()))

    # switched off while it all runs, then the service stops
    r = box.cli("option", "kit", "off")
    L.check("switched off while it runs: accepted and asks for a restart",
            r.returncode == 0 and "kit is off" in r.stdout and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("switched off: the setting is written off",
            json.loads((box.config / "settings.json").read_text())["on"]["kit"] is False)
    started = time.monotonic()
    box.stop()
    took = time.monotonic() - started
    L.check("stopped while it runs: the service ends within 5 s", took < 5.0, round(took, 2))

    L.check("break: a door left: the stop sends door-close for all doors",
            any(m.get("port") == 0 for m in bridge.door_closes), bridge.door_closes)
    L.check("break: a log left: the stop sends applog-stop and the log stream closes",
            bridge.applog_stops >= 1 and bridge.log_closed.wait(3), (bridge.applog_stops, bridge.log_closed.is_set()))
    L.check("break: the look left changed: the stop sends look-back and the phone's look is put back",
            bridge.look_backs >= 1 and bridge.look_state["held"] is False
            and bridge.look_state["mine"] == {"dark": None, "text": False},
            (bridge.look_backs, bridge.look_state))
    L.check("break: a card that still installs: nothing was installed by the stop",
            bridge.installs == [], bridge.installs)
    s.close()

    # after the restart kit is off; the card's Install button still installs nothing
    box.start()
    st = box.wait_state(lambda s: s.get("ready") is not None, 8)
    ok, mods = box.command(["modules"])
    L.check("after the restart kit is off and not loaded",
            bool(st) and "kit" not in st.get("ready", []) and "kit" not in st
            and not (ok and "option_kit" in mods), (st and st.get("ready"), mods))
    r = box.cli(*install_argv[1:])
    L.check("break: a card that still installs: its Install button after the restart is not understood and installs nothing",
            r.returncode == 1 and r.stdout.strip() == "That command wasn't understood.", (r.returncode, r.stdout))
finally:
    if bridge is not None:
        bridge.close()
    web.close()
    box.close()
L.finish()
