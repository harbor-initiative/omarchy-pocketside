# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The computer's side of the phone program's link, for the tests: a TLS 1.3 server on loopback that the bridge dials
(as the service does, with its certificate pinned and the bridge's own certificate required), the phone folder, the
stand-in programs, and the bridge itself, started as setup starts it. The tests ask it questions and read what the
bridge sends back; each message of the bridge is a reply (it has "re") or a signal (it has none)."""
import json
import secrets
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import javalib as J

LINE_MAX = 65536


def _readline(f):
    line = f.readline(LINE_MAX + 2)
    if len(line) > LINE_MAX:
        raise ValueError("line too long")
    return line


_built = {}


def built(src):
    """The core and the loader, built once for each source folder in this process: a test that starts several bridges
    builds the core once. The jars are read-only after the build."""
    key = (str(src), tuple(sorted((p.name, p.stat().st_mtime_ns) for p in Path(src).glob("*.java"))))
    if key not in _built:
        out = J.scratch() / "build" / secrets.token_hex(8)
        _built[key] = J.build(out, src)
    return _built[key]


class Hub:
    def __init__(self, src=None):
        self.root = Path(tempfile.mkdtemp(prefix="hub-", dir=J.scratch()))
        self.bridge = self.root / "bridge"        # the program's folder: POCKETSIDE_DIR
        self.phone = self.root / "phone"           # the made-up phone's files
        self.calls = self.root / "calls"           # the stand-in programs' logs
        self.home = self.root / "home"
        self.src = Path(src) if src else J.BRIDGE
        self.cond = threading.Condition()
        self.replies, self.signals, self.tickets = {}, [], {}
        self.messages = []                          # every message of the bridge, in arrival order
        self.links = 0                              # how many control links the bridge has opened
        self.control = self.first = None
        self.proc = None
        self.listener = None
        self.core = self.loader = None
        self.refuse = False                         # True: every new connection is closed before its handshake
        self.paused = False                         # True: the control link is not read (its writes can stall)
        self.refused = 0                            # how many connections were closed while refuse was set
        self.data_gate = None                       # Event: a test holds the data stream before its handshake
        self.data_waiting = threading.Event()       # set when a data stream is waiting on data_gate

    # ---------- setup

    def phone_file(self, name, text):
        p = self.phone / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if isinstance(text, str) else json.dumps(text))

    def env(self):
        return {**__import__("os").environ, "POCKETSIDE_DIR": str(self.bridge), "POCKETSIDE_TEST_PHONE": str(self.phone),
                "PK_PHONE": str(self.phone), "PK_CALLS": str(self.calls), "HOME": str(self.home),
                "PATH": f"{self.root / 'bin'}:/usr/bin:/bin"}

    def start(self, options=(), lost=60):
        """Builds the program, installs the named options of tests/_java/options, starts the link server, and starts the
        bridge: returns when its first line is in."""
        for d in (self.bridge, self.phone / "Download", self.phone / "DCIM", self.calls, self.home):
            d.mkdir(parents=True)
        shutil.copytree(J.HERE / "bin", self.root / "bin")
        for p in (self.root / "bin").iterdir():
            p.chmod(0o755)
        self.core, self.loader = built(self.src)
        self._certificates()
        self.bridge_cert = self._keys()
        self._listen()
        (self.bridge / "config").write_text(f"host=127.0.0.1\nport={self.port}\nlost={lost}\nbuild=test\n")
        for name in options:
            self.install(name, sorted((J.HERE / "options" / name).glob("*.java")))
        self.proc = subprocess.Popen(J.java(self.core, self.loader, "run"), env=self.env(), cwd=self.root,
                                     stdout=subprocess.DEVNULL, stderr=open(self.root / "stderr", "a"))
        if not self.wait(lambda: self.first, 25):
            raise RuntimeError("the bridge did not connect: " + self.stderr())
        return self

    def launch(self):
        """Starts the bridge again, on the same folder: for a test that changes what the bridge trusts."""
        self.first = None
        self.proc = subprocess.Popen(J.java(self.core, self.loader, "run"), env=self.env(), cwd=self.root,
                                     stdout=subprocess.DEVNULL, stderr=open(self.root / "stderr", "a"))
        return self

    def install(self, name, sources):
        """Compiles an option's sources against the core and puts its dex in the program's folder, where a hello
        finds it. Its sources are its own: the core is only on the class path."""
        dex = J.option_dex(self.root / "build", name, [Path(x) for x in sources], self.core)
        (self.bridge / f"option-{name}.dex").write_bytes(dex.read_bytes())

    def _certificates(self):
        """The computer's own certificate, which the bridge pins: a made-up one, never a real one."""
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-days", "1", "-subj", "/CN=computer", "-keyout", str(self.bridge / "computer.key"),
                        "-out", str(self.bridge / "computer.crt")], check=True, capture_output=True)

    def _keys(self):
        """The bridge's own key and certificate, made by the program as setup makes them."""
        p = subprocess.run(J.java(self.core, self.loader, "keys"), env=self.env(), capture_output=True, text=True,
                           timeout=60)
        if p.returncode != 0 or "BEGIN CERTIFICATE" not in p.stdout:
            raise RuntimeError("the bridge did not make its keys: " + p.stderr[-1500:])
        return p.stdout

    def _listen(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.num_tickets = 0
        ctx.load_cert_chain(self.bridge / "computer.crt", self.bridge / "computer.key")
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(cadata=self.bridge_cert)
        self.ctx = ctx
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    # ---------- the link

    def _serve(self):
        while True:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._session, args=(raw,), daemon=True).start()

    def _session(self, raw):
        if self.refuse:
            self.refused += 1
            raw.close()
            return
        gate = self.data_gate
        if gate is not None and self.links >= 1:
            self.data_waiting.set()
            gate.wait(10)
        try:
            tls = self.ctx.wrap_socket(raw, server_side=True)
            f = tls.makefile("rb")
            first = json.loads(_readline(f))
        except (OSError, ssl.SSLError, ValueError):
            raw.close()
            return
        if first.get("stream") == "data":          # a data stream: the test owns the socket from here
            with self.cond:
                self.tickets[first.get("ticket")] = tls
                self.cond.notify_all()
            return
        with self.cond:
            self.control, self.first = tls, first
            self.links += 1
            self.cond.notify_all()
        try:
            while True:
                while self.paused:
                    time.sleep(0.05)
                line = _readline(f)
                if not line:
                    break
                m = json.loads(line)
                with self.cond:
                    if isinstance(m, dict):
                        self.messages.append(m)
                    if isinstance(m, dict) and "re" in m:
                        self.replies[m["re"]] = m
                    elif isinstance(m, dict):
                        self.signals.append(m)
                    self.cond.notify_all()
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            with self.cond:
                if self.control is tls:
                    self.control = None
                self.cond.notify_all()

    def wait(self, fn, limit=5.0):
        """fn() until it is true, or None after limit seconds; fn is called under the lock, when a message comes."""
        end = time.monotonic() + limit
        with self.cond:
            while True:
                v = fn()
                if v:
                    return v
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.cond.wait(min(left, 0.2))

    def send(self, obj):
        if self.control is None:
            raise RuntimeError("the bridge has no link")
        self.control.sendall(json.dumps(obj).encode() + b"\n")

    def ask(self, do, limit=5.0, rid=None, **kw):
        """One request; returns the reply, or None when the bridge does not answer in time."""
        rid = rid or secrets.token_hex(16)
        self.send({"id": rid, "do": do, **kw})
        return self.wait(lambda: self.replies.get(rid), limit)

    def stream(self, do, limit=5.0, **kw):
        """A request that uses a data stream: returns (request id, the stream's socket or None when the bridge opened
        none in time). The answer comes later: answer(rid)."""
        ticket, rid = secrets.token_hex(16), secrets.token_hex(16)
        self.send({"id": rid, "do": do, "ticket": ticket, **kw})
        self.wait(lambda: rid in self.replies or ticket in self.tickets, limit)
        sock = self.wait(lambda: self.tickets.pop(ticket, None), 1.0)
        return rid, sock

    def answer(self, rid, limit=5.0):
        return self.wait(lambda: self.replies.get(rid), limit)

    def signal(self, pred, limit=5.0):
        return self.wait(lambda: next((m for m in self.signals if pred(m)), None), limit)

    def drain(self, sock, idle=0.7):
        """What the bridge sends on a data stream: it waits for the computer to close, so read until it is quiet."""
        got = b""
        sock.settimeout(idle)
        while True:
            try:
                piece = sock.recv(65536)
            except socket.timeout:
                return got
            except (OSError, ssl.SSLError):
                return got
            if not piece:
                return got
            got += piece

    # ---------- what the program left

    def log(self):
        p = self.bridge / "bridge.log"
        return p.read_text() if p.exists() else ""

    def stderr(self):
        p = self.root / "stderr"
        return p.read_text()[-1500:] if p.exists() else ""

    def calls_of(self, program=None):
        """The stand-in calls, as lists [program, argument...]; only those of one program when named."""
        p = self.calls / "calls.log"
        rows = [line.rstrip("\n").split("\x1f") for line in p.read_text().splitlines()] if p.exists() else []
        return [r for r in rows if program is None or r[0] == program]

    def options_log(self):
        p = self.calls / "options.log"
        return p.read_text().splitlines() if p.exists() else []

    def kill_bridge(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)

    def close(self):
        self.kill_bridge()
        with self.cond:
            if self.control:
                try:
                    self.control.close()
                except OSError:
                    pass
        if self.listener:
            self.listener.close()
        shutil.rmtree(self.root, ignore_errors=True)
