# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the window tests: a phone that answers the screen verbs the way the bridge does (its argument check is
the one of Screen.java), its screen server run in the test, and the stand-ins' records. The server takes the
bridge's connections and sends the dummy bytes scrcpy waits for, then a first picture."""
import json
import re
import select
import socket
import ssl
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

# what the bridge accepts for each argument of screen-start (Screen.java, OPTION)
RULES = {"scid": "[0-7][0-9a-f]{7}", "log_level": "info|warn|error|debug", "video_bit_rate": "[1-9][0-9]{4,7}",
         "audio": "false", "audio_bit_rate": "128000|64000", "max_size": "[1-9][0-9]{2,3}",
         "max_fps": "[1-9][0-9]?", "tunnel_forward": "true", "control": "true", "power_off_on_close": "true|false",
         "clipboard_autosync": "false", "video_codec": "h264|h265"}


def checked(args):
    """The bridge's check of screen-start's arguments: a version, then each option once, from RULES; no sound or
    sound at one rate, never both; the tunnel and the id needed."""
    if not isinstance(args, list) or not 2 <= len(args) <= 20 or not isinstance(args[0], str):
        return False
    if not re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,3}){1,3}", args[0]):
        return False
    keys = {}
    for a in args[1:]:
        if not isinstance(a, str) or len(a) > 64:
            return False
        key, eq, value = a.partition("=")
        if not eq or not key or key in keys or key not in RULES or not re.fullmatch(RULES[key], value):
            return False
        keys[key] = value
    return ("scid" in keys and ("audio" in keys) != ("audio_bit_rate" in keys)
            and keys.get("tunnel_forward") == "true")


def join(tls, plain):
    """Both directions in one thread: a TLS socket must not be read and written from two threads at once."""
    tls.settimeout(None)
    try:
        while True:
            ready = select.select([tls, plain], [], [], 0.02)[0]
            if tls.pending() or tls in ready:
                data = tls.recv(65536)
                if not data:
                    break
                plain.sendall(data)
            if plain in ready:
                data = plain.recv(65536)
                if not data:
                    break
                tls.sendall(data)
    except (OSError, ValueError, ssl.SSLError):
        pass
    finally:
        for s in (tls, plain):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class Phone(L.Peer):
    """The phone: its bridge connection, answering hello with a phone's own numbers, and the screen verbs."""

    def __init__(self, box, width=1080, height=2340, corner=None, sound=True, net="wifi", hello_wait=0,
                 skip_stream=None, **kw):
        super().__init__(box, **kw)
        self.width, self.height, self.corner, self.sound_ok, self.net = width, height, corner, sound, net
        self.hello_wait = hello_wait     # s the greeting is held back: a click before it is answered
        self.skip_stream = skip_stream   # a kind ("video", "sound" or "control") whose data stream is never opened
        self.refuse = False              # answer screen-start with a failure
        self.streams = {}                # request id -> the server's sockets for that window
        self.received = b""              # what the service sends on the control stream: the phone's input
        self.lock = threading.Lock()

    def answer(self, m):
        do = m.get("do")
        if do == "hello":
            if self.hello_wait:
                time.sleep(self.hello_wait)
            r = super().answer(m)
            r.update(width=self.width, height=self.height, corner=self.corner, sound=self.sound_ok, net=self.net)
            return r
        if do == "ping":
            r = super().answer(m)
            r.update(sound=self.sound_ok, net=self.net)
            return r
        if do == "screen-start":
            return self.screen_start(m)
        if do in ("screen-stop", "wake", "sleep"):
            if do == "screen-stop":
                self.end_streams(None)
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def screen_start(self, m):
        args, tickets = m.get("args"), m.get("tickets")
        if self.refuse:
            return {"re": m["id"], "ok": False, "error": "failed"}
        if not checked(args) or not isinstance(tickets, list) or len(tickets) != (2 if "audio=false" in args else 3):
            return {"re": m["id"], "ok": False, "error": "bad_argument"}
        scid = next(a[len("scid="):] for a in args if a.startswith("scid="))
        threading.Thread(target=self.serve, args=(m["id"], args, tickets, scid), daemon=True).start()
        return {"re": m["id"], "ok": True}

    def serve(self, rid, args, tickets, scid):
        """The phone's side of the window: the abstract socket scrcpy names is the server's, and each of the bridge's
        data streams (one per ticket, in order) is joined to one local connection to it. The server writes the
        dummy byte scrcpy waits for, the first picture and the sound's codec, as the real server does."""
        name = b"\0scrcpy_" + scid.encode()
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(name)
        listener.listen(4)
        kinds = ["video", "sound", "control"] if "audio=false" not in args else ["video", "control"]
        mine = [listener]
        for kind, ticket in zip(kinds, tickets):
            data = None if kind == self.skip_stream else L.Peer(   # the skipped stream's ticket is never used
                self.box, who="bridge", first=json.dumps(
                    {"v": 1, "who": "bridge", "stream": "data", "ticket": ticket}).encode() + b"\n").dial(reading=False)
            local = socket.socket(socket.AF_UNIX)
            local.connect(name)
            server_side, _ = listener.accept()
            mine += [local, server_side] + ([] if data is None else [data.sock])
            if kind == "video":
                server_side.sendall(b"\0" + b"v" * 1024)
            elif kind == "control":
                server_side.sendall(b"\0")
            else:
                server_side.sendall(b"opus")
            if data is not None:
                threading.Thread(target=join, args=(data.sock, local), daemon=True).start()
            if kind == "control":
                threading.Thread(target=self.collect, args=(server_side,), daemon=True).start()
        with self.lock:
            self.streams[rid] = mine

    def collect(self, sock):
        try:
            while data := sock.recv(65536):
                with self.lock:
                    self.received += data
        except OSError:
            pass

    def end_streams(self, rid):
        """Closes the server's sockets of one window (or of all): the picture ends, as when the phone sleeps."""
        with self.lock:
            for key in list(self.streams) if rid is None else [rid]:
                for s in self.streams.pop(key, []):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

    def end_screen(self, rid, code=0):
        """The server has ended on the phone: its ended message, and its streams close."""
        self.send({"re": rid, "ok": True, "ended": True, "code": code})
        self.end_streams(rid)


PROBE = {"screen": str(L.FAKE / "screen_probe.py")}
SERVICE = Path(__file__).resolve().parents[1] / "service"


def new_box(mode=None, patch=None, **env):
    box = L.Box(env={"FAKE_SCREEN": "1", **env}, stand_ins=PROBE, network="wifi", patch=patch)
    hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    if mode:
        (box.fake_dir / "window.mode").write_text(mode)
    return box


def hypr_folder(box):
    """A Hyprland session for the service to find: its folder holds the socket file."""
    folder = box.run_dir / "hypr" / "example"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".socket.sock").write_text("")


def start_phone(box, **kw):
    """Dials the phone's connection, and waits until the service has greeted it."""
    phone = Phone(box, **kw).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True, 0.05)
    return phone


def reconnect(box, old, **kw):
    """The phone goes away and comes back: the old connection is closed and the service has let it go first."""
    old.close()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is False, 0.05)
    return start_phone(box, **kw)


def window(box):
    """What the last scrcpy was asked, or None."""
    path = box.fake_dir / "window.json"
    return json.loads(path.read_text()) if path.exists() else None


def screen(box):
    """The window's part of the state. Missing keys read as None: a state file that is being written is not news."""
    return {"state": None, "error": None, "ratio": None, "corner": None,
            **((box.state() or {}).get("screen") or {})}


def wait_screen(box, want, limit=10):
    return L.until(limit, lambda: screen(box).get("state") == want, 0.05)


def scrcpy_runs(box):
    """How many scrcpy windows were started (each call is one line of scrcpy.log, the version check is one too)."""
    path = box.fake_dir / "scrcpy.log"
    return sum(1 for line in path.read_text().splitlines() if '"--version"' not in line) if path.exists() else 0


def alive(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return False
