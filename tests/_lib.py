# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the tests: checks, waiting, a sealed folder for one test, the real service started on it, the
command line, and stand-ins for the phone's helper and for the alerts app. Every test runs under tests/sealed.sh,
which gives it no network but loopback, no home and no bus; the stand-ins make the rest."""
import contextlib
import json
import os
import select
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
SERVICE = SRC / "service"
FAKE = HERE / "_fake"
FAILED = []
FAST = {"common.ALLOWED_NETS": ["127.0.0.0/8"], "link.PING_OPEN": 1, "link.PING_KIT": 1, "link.PING_REST": 1,
        "link.FIRST_TRY": 1, "link.START_WAIT": 1, "link.NUDGE_AFTER": 1, "link.RETRY": [1, 1, 1],
        "link.MISSES": 2, "link.OPEN_MISSES": 2, "link.TICKET_LIFE": 15, "link.COMMAND_LIMIT": 5,
        "link.HELLO_LIMIT": 3}     # the network kind is not pinned here: a test that needs a route says so


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


def finish():
    print("all passed" if not FAILED else f"{len(FAILED)} FAILED", flush=True)
    sys.exit(1 if FAILED else 0)


def until(limit, fn, every=0.05):
    """fn() until it gives a true value, or the last value after `limit` s."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(every)
    return fn()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_key(folder, name):
    """A self-signed certificate and key, made with the computer's openssl: never a real one."""
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                    "-days", "1", "-subj", f"/CN={name}", "-keyout", str(folder / f"{name}.key"),
                    "-out", str(folder / f"{name}.crt")], check=True, capture_output=True)


class Box:
    """One test's folders: an empty home and XDG folders, the keys, the stand-ins on PATH. Starts the real service."""

    def __init__(self, settings=None, stand_ins=None, env=None, patch=None, keys=True, broken=(), network=None):
        self.dir = Path(tempfile.mkdtemp(prefix="pocketside-test-"))
        self.home = self.dir / "home"
        self.fake_dir = self.dir / "fake"
        self.run_dir = self.dir / "run"
        for d in (self.home, self.fake_dir, self.run_dir):
            d.mkdir(mode=0o700)
        self.config = self.dir / "config/pocketside"
        self.state_dir = self.dir / "state/pocketside"
        self.config.mkdir(parents=True, mode=0o700)
        (self.config / "link").mkdir(mode=0o700)
        self.port = free_port()
        settings = dict(settings or {})
        settings.setdefault("port", self.port)
        (self.config / "settings.json").write_text(json.dumps(settings))
        if keys:
            for name in ("computer", "bridge", "app"):
                make_key(self.config / "link", name)
        make_key(self.dir, "stranger")
        base = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.dir / "config"),
                    XDG_DATA_HOME=str(self.dir / "data"), XDG_STATE_HOME=str(self.dir / "state"),
                    XDG_CACHE_HOME=str(self.dir / "cache"), XDG_RUNTIME_DIR=str(self.run_dir),
                    PATH=f"{FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}", FAKE_DIR=str(self.fake_dir),
                    FAKE_TS_IP="127.0.0.1")
        self.env = {**base, **(env or {})}
        self.env.pop("DBUS_SESSION_BUS_ADDRESS", None)
        self.patch = dict(FAST, **(patch or {}))
        if network:                                   # a test that needs a route, or none, says which
            self.patch["common.network_kind"] = {"returns": network}
        self.stand_ins = dict(stand_ins or {})
        self.broken = list(broken)      # core names that raise on import
        self.proc = None

    @property
    def pocketside_run(self):
        return self.run_dir / "pocketside"

    def start(self, wait_up=True):
        patch = dict(self.patch, stand_ins=self.stand_ins, broken=self.broken)
        self.proc = subprocess.Popen([sys.executable, "-I", str(HERE / "_service.py"), json.dumps(patch)],
                                     env=self.env, stdout=subprocess.DEVNULL,
                                     stderr=open(self.dir / "stderr", "a"))
        if wait_up:
            until(10, lambda: self.up())
        return self

    def up(self):
        """Up when the command socket is there and the listener has said what it did: a probe with a plain
        connection is not made, since it would be logged as a refused connection."""
        said = ("listening on the Tailscale address", "Tailscale is off here", "not listening:", "cannot listen",
                "listening on the local network address", "no local network address")
        return (self.pocketside_run / "ctl.sock").exists() and any(x in self.log() for x in said)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def close(self):
        self.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def cli(self, *args, text=""):
        """The command line, with what is typed on standard input."""
        script = [sys.executable, "-I", str(HERE / "_trace.py"), str(SERVICE / "pocketside")] if os.environ.get(
            "POCKETSIDE_COVER") else [sys.executable, "-I", str(SERVICE / "pocketside")]
        return subprocess.run([*script, *args], env=self.env,
                              input=text, capture_output=True, text=True, timeout=20)

    def state(self):
        try:
            return json.loads((self.pocketside_run / "state.json").read_text())
        except (OSError, ValueError):
            return None

    def wait_state(self, pred, limit=10):
        return until(limit, lambda: (s := self.state()) is not None and pred(s) and s)

    def log(self):
        p = self.state_dir / "events.log"
        return p.read_text() if p.exists() else ""

    def calls(self, name):
        """What the service asked of a stand-in program: one argument list a call."""
        p = self.fake_dir / (name + ".log")
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def command(self, cmd, said=None):
        """A command straight to the service's socket: (ok, text)."""
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(3)
            s.connect(str(self.pocketside_run / "ctl.sock"))
            s.sendall(json.dumps({"cmd": cmd, "input": said}).encode() + b"\n")
            d = json.loads(s.makefile("rb").readline(65536))
        return d["ok"], d["text"]

    def tls(self, cert, key, trust="computer"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(self.config / "link" / f"{trust}.crt")
        ctx.load_cert_chain(cert, key)
        return ctx


class Peer:
    """A stand-in for the phone's helper ("bridge") or the alerts app. It dials the service over TLS with its
    certificate, says its first line, and answers each verb the way the phone does, unless `silent` is set."""

    def __init__(self, box, who="bridge", cert=None, key=None, proto=1, version="0.1.1", stream="control",
                 silent=False, first=None):
        self.box, self.who, self.silent = box, who, silent
        self.cert = cert or box.config / "link" / f"{who}.crt"
        self.key = key or box.config / "link" / f"{who}.key"
        self.proto, self.version, self.stream = proto, version, stream
        self.first = first
        self.seen = []                  # verbs the service sent, in order
        self.sock = None
        self.closed = threading.Event()
        self.leaving = False
        self.buf = b""
        self.out = threading.Lock()     # the reader thread answers while the test writes: one writer at a time

    def dial(self, reading=True):
        """Connect and say the first line. `reading=False`: the bytes that come back are for the test to read."""
        raw = socket.create_connection(("127.0.0.1", self.box.port), 3)
        raw.settimeout(5)
        self.sock = self.box.tls(str(self.cert), str(self.key)).wrap_socket(raw, server_hostname=None)
        line = self.first if self.first is not None else json.dumps(
            {"v": 1, "proto": self.proto, "version": self.version, "who": self.who, "stream": self.stream,
             "boot": "test-boot"}).encode() + b"\n"
        self.sock.sendall(line)
        if reading:
            self.leaving = False
            threading.Thread(target=self.read, daemon=True).start()
        return self

    def send(self, m):
        with self.out:
            self.sock.sendall(json.dumps(m).encode() + b"\n")

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            return {"re": m["id"], "ok": True, "name": "Example phone", "model": "Example 1", "sdk": 35,
                    "width": 1080, "height": 2340, "corner": None, "dialer": None, "can": ["screen"],
                    "battery": 80, "charging": False, "net": "wifi", "sound": False}
        if do == "ping":
            return {"re": m["id"], "ok": True, "battery": 80, "charging": False, "net": "wifi", "sound": False}
        return {"re": m["id"], "ok": False, "error": "unknown_verb"}

    def take(self):
        """What has come in: b"" when the other side has closed, None when nothing is there yet. An SSL connection must
        not be read and written by two threads at once, so the read takes the writers' lock, and only once there is
        something to read."""
        if not self.sock.pending() and not select.select([self.sock], [], [], 0.5)[0]:
            return None
        with self.out:
            limit = self.sock.gettimeout()
            self.sock.settimeout(0)
            try:
                return self.sock.recv(65536)
            except (ssl.SSLWantReadError, BlockingIOError):
                return None
            finally:
                self.sock.settimeout(limit)

    def read(self):
        try:
            while not self.leaving and (data := self.take()) != b"":
                self.buf += data or b""
                while b"\n" in self.buf:
                    line, self.buf = self.buf.split(b"\n", 1)
                    m = json.loads(line)
                    self.seen.append(m)
                    reply = self.answer(m) if "id" in m else None
                    if reply:
                        self.send(reply)
        except (OSError, ValueError, ssl.SSLError):
            pass
        finally:
            self.closed.set()

    def close(self):
        """Not while the reader thread reads or writes: the next connection gets this one's number at once, and the
        rest of the old bytes would go into it."""
        self.leaving = True
        if self.sock:
            with self.out, contextlib.suppress(OSError):
                self.sock.close()


def make_options(root):
    """A folder of stand-in options, put where the service looks for options (through parts.OPTIONS_DIR):
    lock works; apps needs lock; search has an option.json that names another option; judge fails on import."""
    root = Path(root)
    spec = {
        "lock": {"name": "lock", "needs": []},
        "apps": {"name": "apps", "needs": ["lock"]},
        "add": {"name": "add", "needs": []},
        "search": {"name": "other", "needs": []},
        "judge": {"name": "judge", "needs": []},
    }
    for name, d in spec.items():
        folder = root / name
        folder.mkdir(parents=True, mode=0o700)
        (folder / "option.json").write_text(json.dumps({"name": d["name"], "title": name, "says": f"The {name} option.",
                                                         "phone": False, "needs": d["needs"], "programs": [],
                                                         "packages": [], "android": [34, 37], "root": False,
                                                         "tested": "Example"}))
    (root / "lock" / "words.py").write_text('TEXT = "lock answer"\n')
    (root / "lock" / "__init__.py").write_text(
        "from . import words\n"
        "from parts import Part\n\n\n"
        "class Option(Part):\n"
        "    COMMANDS = (\"lockdemo\",)\n\n"
        "    def names(self):\n"
        "        return [\"lock\"]\n\n"
        "    def command(self, cmd, said):\n"
        "        return True, words.TEXT\n")
    (root / "apps" / "__init__.py").write_text(
        "from parts import Part\n\n\n"
        "class Option(Part):\n"
        "    COMMANDS = (\"appsdemo\",)\n\n"
        "    def names(self):\n"
        "        return [\"apps\"]\n")
    (root / "judge" / "__init__.py").write_text('raise ValueError("made to fail")\n')
    (root / "add" / "__init__.py").write_text(
        "from parts import Part\n\n\n"
        "class Option(Part):\n"
        "    COMMANDS = (\"adddemo\",)\n\n"
        "    def names(self):\n"
        "        return [\"add\"]\n")
    (root / "search" / "__init__.py").write_text("")
    return root
