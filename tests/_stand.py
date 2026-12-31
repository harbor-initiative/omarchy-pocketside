# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the tests of the record, the phone and the download (placed_*, setup_phone_*, fetch_*).

A box is a temporary folder with its own home, XDG folders and runtime folder, and a PATH that holds only the
stand-ins and the system's own folders for sh, sha256sum and the like. The stand-in for adb and avahi-browse is
tests/_stand_adb.py; it is reached by name through the PATH, so the real adb is never run. Everything here is made
up: serials and addresses are from 192.0.2.0/24 and a test serial. Tests run under tests/sealed.sh.
"""
import atexit
import contextlib
import hashlib
import http.server
import os
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import time
import threading
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
STAND = HERE / "_stand_adb.py"
SERIAL = "PKTEST0001"                        # made up
ADDRESS = "192.0.2.10:37001"                 # documentation range
OTHER_SERIAL = "PKTEST0002"
PHONE_DIR = "/data/local/tmp/pocketside"
PKG = "io.github.harbor_initiative.pocketside"
FAILED = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


def finish():
    print("all passed" if not FAILED else f"{len(FAILED)} FAILED", flush=True)
    sys.exit(1 if FAILED else 0)


class Box:
    """One temporary world for one test. The environment is set before any product module is imported, because
    common.py reads the XDG variables when it is loaded."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="pk-w6a-"))
        self.home = self.root / "home"
        self.run = self.root / "run"
        self.bin = self.root / "bin"
        self.phonebin = self.root / "phonebin"
        self.stand = self.root / "stand"
        for d in (self.home, self.bin, self.phonebin, self.stand):
            d.mkdir(parents=True)
        self.run.mkdir(mode=0o700)
        os.environ.update({
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local/share"),
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "XDG_CACHE_HOME": str(self.home / ".cache"),
            "XDG_RUNTIME_DIR": str(self.run),
            "PATH": f"{self.bin}:/usr/bin:/bin",
        })
        for k in ("ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT", "ANDROID_ADB_SERVER_ADDRESS", "SSL_CERT_FILE"):
            os.environ.pop(k, None)
        for name in ("adb", "avahi-browse"):
            os.symlink(STAND, self.bin / name)
        for name in ("getprop", "pm", "cmd", "settings", "am", "dumpsys", "app_process"):
            os.symlink(STAND, self.phonebin / name)
        if shutil.which("adb") != str(self.bin / "adb") or not os.access(STAND, os.X_OK):
            # a test must never reach the real adb: stop before any call is made
            sys.exit("stand-in adb is not the one that runs (is tests/_stand_adb.py executable?)")
        for sub in ("setup", "service"):
            sys.path.insert(0, str(SRC / sub))
        self.phone = self.stand / "phone.json"
        atexit.register(self.end_started)
        with contextlib.suppress(ValueError):          # only the main thread may set a handler
            signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(128 + signum))   # so that exit runs the above

    def reset(self):
        """Empty the home folder and the runtime folder, keeping their paths: the product modules read their folders
        once, when they are first imported, so one Box serves a whole test."""
        shutil.rmtree(self.home, ignore_errors=True)
        self.home.mkdir(mode=0o700)
        shutil.rmtree(self.run, ignore_errors=True)
        self.run.mkdir(mode=0o700)

    def which(self, name):
        return shutil.which(name)

    def stand_phone(self, **fields):
        """Write the fake phone's state: what it is, what it announces, and how it misbehaves."""
        state = {"serial": SERIAL, "model": "Example-One", "android": "17", "sdk": 37, "maker": "Example",
                 "patch": "2026-12-01", "locked": False, "reachable": [ADDRESS],
                 "announced": [{"address": ADDRESS, "serial": SERIAL}], "pair_code": "123456", "connected": [],
                 "paired": [], "installed": None, "listeners": [], "whitelist": [], "appops": {}, "granted": [],
                 "mode": "", "free_bytes": 10**9, "install_result": "Success", "unpair_fails": False}
        if self.phone.exists():
            state = self.phone_state()      # the same phone: what it has (app, rights, connection) stays unless named
        state.update(fields)
        self.phone.write_text(__import__("json").dumps(state))
        return state

    def phone_state(self):
        import json
        return json.loads(self.phone.read_text())

    def calls(self):
        """The adb calls the stand-in has seen, as dicts: argv, port, home, mdns, stdin."""
        import json
        log = self.stand / "calls.log"
        if not log.exists():
            return []
        return [json.loads(x) for x in log.read_text().splitlines() if x]

    def cleanup(self):
        self.end_started()
        shutil.rmtree(self.root, ignore_errors=True)

    def end_started(self):
        """End the bridge sleepers the stand-in started in this box, each by its pid and only while that pid still has
        the start time it had when it was started and is still a bridge sleeper. Runs at exit too, so a failing test
        leaves none behind. A process that is gone, or a zombie, is no longer running."""
        reg = self.stand / "started.txt"
        if not reg.exists():
            return
        for line in reg.read_text().splitlines():
            pid, _, start = line.partition(" ")
            if _proc_field(pid, 19) != start or _argv0(pid) != "pocketside-bridge":
                continue
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGTERM)
            for _ in range(50):
                if not _running(pid):
                    break
                time.sleep(0.1)
            if _running(pid):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int(pid), signal.SIGKILL)
        reg.unlink()


def _proc_field(pid, index):
    """Field `index` of /proc/PID/stat, counted from the state field as 0 (the start time is 19); None when gone."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            return f.read().rsplit(b")", 1)[1].split()[index].decode()
    except (OSError, IndexError):
        return None


def _argv0(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().split(b"\0", 1)[0].decode(errors="replace")
    except OSError:
        return None


def _running(pid):
    """True while the process exists and is not a zombie."""
    return _proc_field(pid, 0) not in (None, "Z")


def make_cert(folder, name="stand"):
    """A self-signed certificate for 127.0.0.1, made with the computer's openssl. Never a real one."""
    cert, key = folder / f"{name}.pem", folder / f"{name}.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                    "-days", "1", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True, timeout=30)
    return cert, key


class Server:
    """A local web server on loopback. `routes` maps a path to a function (handler) -> None, which writes the
    answer with handler.send_answer(status, headers, body)."""

    def __init__(self, routes, cert=None, key=None):
        self.routes = routes
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                fn = outer.routes.get(self.path)
                if fn is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                fn(self)

            def send_answer(self, status, headers, body):
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        if cert is not None:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(cert), str(key))
            self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self):
        return f"{'https' if isinstance(self.httpd.socket, ssl.SSLSocket) else 'http'}://127.0.0.1:{self.port}"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def make_archive(path, files, sums=True):
    """A zip at `path` with the given {name: bytes}, and a SHA256SUMS of those files in sha256sum form unless
    sums is False (or a text, which is written as it is)."""
    path = Path(path)
    body = dict(files)
    if sums is True:
        body["SHA256SUMS"] = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in files.items()).encode()
    elif isinstance(sums, str):
        body["SHA256SUMS"] = sums.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in body.items():
            zf.writestr(name, data)
    return path


def set_flag(path, bit):
    """Set one general-purpose flag bit (0x1 = encrypted) in every header of a zip, local and central."""
    data = bytearray(Path(path).read_bytes())
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        i = data.find(sig)
        while i >= 0:
            data[i + off] |= bit
            i = data.find(sig, i + 4)
    Path(path).write_bytes(bytes(data))

