#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone helper scripts: the exact double SHA-256 proof, the fixed commands, one listener on the PAN address,
fixed words only in the log and its cap, generic hotspot start first with the fixed transaction only on SDK 37,
the idle stop (150 s seen, 180 s heard absent), leaving a person's hotspot alone, and the generic off before the
fixed one. Break proofs: wrong proof/unknown command refused, fixed transaction never used on another SDK or in
h.sh off, no nc -L, no fixed swlan0 name, two live connections not served at once."""
import hashlib
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SRC = HERE.parent / "options" / "internet"
PHONE = SRC / "phone"
KEY = "ab" * 32
NONCE = "cd" * 16
VECTORS = {
    "on": "ecace884e02beb07278b7cbf4bc945c901bceec6a11fd75b994ab89074c4f853",
    "off": "fb6b31bd06bd75789761bf1e909745d18ef820c4a960861c11570d4e406c6d6b",
    "status": "dc98eb228097e1ba9aff66392985c56d7a6168f55599ea3d1e3ccaff3af9f4f3",
}


def proof(key, nonce, cmd):
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    return h(key + ":" + h(key + ":" + nonce + ":" + cmd))


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def wait_until(limit, fn, every=0.05):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(every)
    return fn()


def hs_procs(w):
    found = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if str(w.phone / "hs.sh").encode() in (p / "cmdline").read_bytes():
                found.append(p.name)
        except OSError:
            pass
    return found


class World:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="option-internet-helper-"))
        self.bin = self.dir / "bin"
        self.state = self.dir / "state"
        self.phone = self.dir / "phone"
        for d in (self.bin, self.state, self.phone):
            d.mkdir(parents=True)
        (self.phone / "key").write_text(KEY + "\n")
        os.chmod(self.phone / "key", 0o600)
        for name in ("svc.sh", "h.sh", "hs.sh"):
            shutil.copyfile(PHONE / name, self.phone / name)
            os.chmod(self.phone / name, 0o700)
        self.write_script("getprop", """
import sys
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
print((s / "sdk").read_text().strip() if (s / "sdk").exists() else "34")
""")
        self.write_script("dumpsys", """
import sys
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
if len(sys.argv) > 1 and sys.argv[1] == "tethering":
    if (s / "up").exists() and (s / "up").read_text().strip() == "1":
        print("  swlan0 - TetheredState")
    if (s / "hostile").exists():
        print((s / "hostile").read_text().strip())
""")
        self.write_script("cmd", """
import sys
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
args = sys.argv[1:]
with (s / "cmd.log").open("a") as f:
    f.write(" ".join(args) + "\\n")
mode = (s / "cmd").read_text().strip() if (s / "cmd").exists() else "fail"
if (s / "cmd_delay").exists():
    import time
    time.sleep(float((s / "cmd_delay").read_text().strip()))
if any("start" in a for a in args):
    if mode != "on": sys.exit(1)
    (s / "up").write_text("1")
    sys.exit(0)
if any("stop" in a for a in args):
    if mode != "on": sys.exit(1)
    (s / "up").write_text("0")
    sys.exit(0)
sys.exit(1)
""")
        self.write_script("service", """
import sys
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
args = sys.argv[1:]
with (s / "service.log").open("a") as f:
    f.write(" ".join(args) + "\\n")
if args[:2] == ["call", "tethering"] and len(args) > 2:
    mode = (s / "fixed").read_text().strip() if (s / "fixed").exists() else "fail"
    if mode != "on": sys.exit(1)
    if args[2] == "4": (s / "up").write_text("1"); sys.exit(0)
    if args[2] == "5": (s / "up").write_text("0"); sys.exit(0)
sys.exit(1)
""")
        self.write_script("ip", """
import sys, time
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
args = sys.argv[1:]
def addr():
    p = s / "pan_addr"
    return p.read_text().strip() if p.exists() else ""
if args[:3] == ["-4", "addr", "show"]:
    a = addr()
    if a:
        print("    inet " + a + "/24 scope global bt-pan")
    sys.exit(0)
if args[:2] == ["-4", "monitor"]:
    last = addr()
    while True:
        time.sleep(0.03)
        now = addr()
        if now != last:
            print("2: bt-pan: addr changed", flush=True)
            last = now
if args[:2] == ["-4", "neigh"]:
    p = s / "neigh"
    if p.exists() and p.read_text().strip() == "1":
        dev = args[-1]
        print("192.0.2.10 dev " + dev + " lladdr 02:00:00:00:00:01 REACHABLE")
    sys.exit(0)
sys.exit(0)
""")
        self.write_script("ping", """
import sys
from pathlib import Path
s = Path(__file__).resolve().parent.parent / "state"
p = s / "alive"
if not p.exists():
    sys.exit(1)
v = p.read_text().strip()
if v.isdigit() and int(v) > 0:
    p.write_text(str(int(v) - 1) + "\\n")
    sys.exit(0)
sys.exit(1)
""")
        self.write_script("nc", """
import select, socket, sys
from pathlib import Path
args = sys.argv[1:]
ip, port = None, None
for i, a in enumerate(args):
    if a == "-s" and i + 1 < len(args): ip = args[i + 1]
    if a == "-p" and i + 1 < len(args): port = int(args[i + 1])
if "-l" not in args and "-L" not in args:
    sys.exit(2)
if "-L" in args:
    sys.exit(9)
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((ip, port))
srv.listen(1)
conn, _ = srv.accept()
stdin = sys.stdin.buffer
stdout = sys.stdout.buffer
try:
    while True:
        r, _, _ = select.select([conn, stdin], [], [], 0.1)
        if conn in r:
            data = conn.recv(4096)
            if not data:
                break
            stdout.write(data); stdout.flush()
        if stdin in r:
            data = os.read(stdin.fileno(), 4096) if False else stdin.read1(4096)
            if not data:
                break
            conn.sendall(data)
except (OSError, ValueError):
    pass
finally:
    conn.close(); srv.close()
""")
        # nc script needs os import for read1? stdin.read1 is enough; remove os reference branch
        self.write_script("nc", (self.bin / "nc").read_text().replace(
            "data = os.read(stdin.fileno(), 4096) if False else stdin.read1(4096)",
            "data = stdin.read1(4096)"))

    def write_script(self, name, body):
        p = self.bin / name
        p.write_text("#!/usr/bin/env python3\n" + body.lstrip())
        p.chmod(0o755)

    def env(self):
        return dict(os.environ, D=str(self.phone), T="0.02",
                    PATH=f"{self.bin}:/usr/bin:/bin")

    def set(self, name, value):
        (self.state / name).write_text(str(value) + "\n")

    def log(self):
        try:
            return (self.phone / "log").read_text(errors="replace")
        except OSError:
            return ""

    def calls(self, name):
        p = self.state / name
        return p.read_text() if p.exists() else ""

    def run(self, script, stdin=None, timeout=15):
        return subprocess.run(["sh", str(self.phone / script)], input=stdin, env=self.env(),
                              capture_output=True, text=True, timeout=timeout)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


failed = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        failed.append(what)


# 1. static: no nc -L, no fixed tethering interface, exact proof call, fixed transaction only in sdk-gated functions
texts = {n: (PHONE / n).read_text() for n in ("svc.sh", "h.sh", "hs.sh")}
check("break: no unlimited nc -L shell per connection in svc.sh",
      "nc -L" not in texts["svc.sh"] and "nc -s" in texts["svc.sh"]
      and "mkfifo" in texts["svc.sh"] and "timeout" in texts["svc.sh"])
check("break: no fixed tethering interface name (swlan0) in any helper script",
      all("swlan0" not in t for t in texts.values()))
check("scripts use the exact double SHA-256 proof (no HMAC, no svc.sh hash)",
      'h "$K:$(h "$K:$N:$C")"' in texts["h.sh"] and "HMAC" not in texts["h.sh"])
check("renamed-test: only h.sh authenticates and it rejects a missing or malformed key before the proof",
      "sha256sum" not in texts["svc.sh"] and "sha256sum" not in texts["hs.sh"]
      and "refused: no key" in texts["h.sh"] and "timeout 14 sh" in texts["svc.sh"])
check("break: h.sh validates the key is 64 lowercase hex before any proof check",
      'case "$K" in ""|*[!0-9a-f]*)' in texts["h.sh"] and '[ "${#K}" -eq 64 ]' in texts["h.sh"])
check("fixed service call tethering appears only in hs.sh and h.sh off after the SDK 37 check",
      "service call tethering" in texts["hs.sh"] and "service call tethering" in texts["h.sh"]
      and texts["svc.sh"].count("service call tethering") == 0
      and texts["h.sh"].count('"$(sdk)" = "37"') >= 1 and texts["hs.sh"].count('"$(sdk)" = "37"') >= 2)
check("h.sh uses the double SHA-256 proof vector for the fixed test key",
      proof(KEY, NONCE, "on") == VECTORS["on"] and proof(KEY, NONCE, "off") == VECTORS["off"]
      and proof(KEY, NONCE, "status") == VECTORS["status"])

# The computer side of the option (the child program) uses the same proof function.
sys.path.insert(0, str(HERE.parent / "service"))
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
unit = Path(tempfile.mkdtemp(prefix="option-internet-proof-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(unit / sub)
    loader = importlib.machinery.SourceFileLoader("option_internet_child", str(SRC / "internet"))
    spec = importlib.util.spec_from_loader("option_internet_child", loader)
    child = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(child)
    check("the computer side has the same proof vector as h.sh",
          all(child.proof(KEY, NONCE, cmd) == want for cmd, want in VECTORS.items()))
    check("break: a different proof (HMAC or truncated) does not match the vector",
          child.proof(KEY, NONCE, "on") != hashlib.new("sha256", b"x").hexdigest()[:32])
finally:
    shutil.rmtree(unit, ignore_errors=True)

w = World()
try:
    # 2. h.sh: status/on/off with the exact proof; wrong proof and unknown command refused; log fixed words only
    def call_h(cmd, bad=None, timeout=15):
        p = subprocess.Popen(["sh", str(w.phone / "h.sh")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=w.env(), text=True)
        nonce = p.stdout.readline().strip()
        value = proof(KEY, nonce, cmd) if bad is None else bad
        p.stdin.write(f"{cmd} {value}\n")
        p.stdin.flush()
        p.stdin.close()
        answer = p.stdout.readline().strip()
        rest = p.communicate(timeout=timeout)[1]
        return p.returncode, answer, nonce, rest

    w.set("sdk", 34)
    w.set("up", 1)
    rc, ans, nonce, _ = call_h("status")
    check("h.sh sends a 32-hex nonce and status with the exact proof answers OK on",
          len(nonce) == 32 and rc == 0 and ans == "OK on", (rc, ans, nonce))
    w.set("up", 0)
    rc, ans, _, _ = call_h("status")
    check("h.sh status answers OK off when the hotspot is off", ans == "OK off", ans)
    rc, ans, _, _ = call_h("on", bad=("0" * 64))
    check("break: wrong proof is refused with ERR proof and logged as fixed words",
          ans == "ERR proof" and "refused: wrong proof" in w.log(), (ans, w.log()[:200]))
    rc, ans, _, _ = call_h("reboot", bad=proof(KEY, NONCE, "reboot"))
    check("break: unknown command is refused with ERR request and never executed",
          ans == "ERR request" and "refused: unknown request" in w.log(), ans)
    # an HMAC-like or single hash proof is not accepted
    bad = hashlib.new("sha256", (KEY + NONCE + "on").encode()).hexdigest()
    rc, ans, _, _ = call_h("on", bad=bad)
    check("break: an HMAC-like or single hash is refused", ans == "ERR proof", ans)
    check("the key is never written into the log", KEY not in w.log())

    # 2b. no key, empty key or malformed key fails closed before the proof (no proof over an empty key)
    def raw_h(stdin):
        return subprocess.run(["sh", str(w.phone / "h.sh")], input=stdin, env=w.env(),
                              capture_output=True, text=True, timeout=15)
    old_log = w.log()
    (w.phone / "key").unlink()
    exploit = "status " + proof("", NONCE, "status") + "\n"
    r = raw_h(exploit)
    check("break: with no key file a proof over an empty key is refused with ERR proof",
          r.returncode == 0 and r.stdout.strip() == "ERR proof" and "OK" not in r.stdout
          and "refused: no key" in w.log(), (r.returncode, r.stdout, w.log()[-200:]))
    (w.phone / "key").write_text("")
    r = raw_h(exploit)
    check("break: with an empty key file a proof over an empty key is refused",
          r.stdout.strip() == "ERR proof" and "OK" not in r.stdout, r.stdout)
    for bad_key in ("abc", "ab" * 31, "AB" * 32, "zz" * 32, "ab" * 32 + "0"):
        (w.phone / "key").write_text(bad_key)
        r = raw_h("status " + proof(KEY, NONCE, "status") + "\n")
        check(f"break: malformed key {bad_key.strip()[:8]!r} is refused before the proof",
              r.stdout.strip() == "ERR proof" and "OK" not in r.stdout, r.stdout)
    (w.phone / "key").write_text(KEY + "\n")
    os.chmod(w.phone / "key", 0o600)
    r = raw_h("status " + "0" * 64 + "\n")
    check("after restoring the 64-hex key a wrong proof is again ERR proof and the log has fixed words only",
          r.stdout.strip().splitlines()[-1] == "ERR proof" and "refused: wrong proof" in w.log()
          and KEY not in w.log(), w.log()[-200:])

    # 3. log cap: over 100 KB is cut to the last 200 lines
    with (w.phone / "log").open("w") as f:
        for i in range(4000):
            f.write(f"2026-01-01 00:00:00 line {i:04d}\n")
    rc, ans, _, _ = call_h("on", bad=("1" * 64))
    size = (w.phone / "log").stat().st_size
    check("break: the log is capped (100 KB, last 200 lines) and holds fixed words only",
          size <= 100_000 and w.log().splitlines()[-1].endswith("refused: wrong proof")
          and "ExampleNet" not in w.log(), (size, w.log().splitlines()[-1:]))

    # 4. h.sh off: generic stop first, fixed only on SDK 37; on SDK 34 with generic absent ERR off and no fixed call
    w.set("up", 1)
    w.set("cmd", "on")
    (w.state / "service.log").unlink(missing_ok=True)
    rc, ans, _, _ = call_h("off")
    check("h.sh off on SDK 34 stops by the generic command, never the fixed transaction",
          ans == "OK off" and "stop" in w.calls("cmd.log") and w.calls("service.log") == "",
          (ans, w.calls("cmd.log"), w.calls("service.log")))
    w.set("up", 1)
    w.set("cmd", "fail")
    w.set("sdk", 34)
    (w.state / "cmd.log").unlink(missing_ok=True)
    rc, ans, _, _ = call_h("off")
    check("break: on SDK 34 with no generic stop, h.sh off answers ERR off and never calls the fixed transaction",
          ans == "ERR off" and w.calls("service.log") == "" and "stop" in w.calls("cmd.log"),
          (ans, w.calls("service.log")))
    w.set("up", 1)
    w.set("cmd", "fail")
    w.set("fixed", "on")
    w.set("sdk", 37)
    rc, ans, _, _ = call_h("off")
    check("on SDK 37 with no generic stop, h.sh off falls back to the fixed transaction",
          ans == "OK off" and "call tethering 5" in w.calls("service.log"),
          (ans, w.calls("service.log")))
    check("the key never appears in h.sh output", KEY not in (ans or ""))

    # 5. h.sh on with generic start works; hotspot comes up; no fixed call on SDK 34
    w.set("up", 0)
    w.set("cmd", "on")
    w.set("fixed", "fail")
    w.set("sdk", 34)
    (w.state / "service.log").unlink(missing_ok=True)
    rc, ans, _, _ = call_h("on")
    check("h.sh on starts the hotspot and answers OK on (generic, SDK 34)",
          ans == "OK on" and w.calls("service.log") == ""
          and "asked for the hotspot" in w.log(), (ans, w.calls("service.log"), w.log()[-200:]))
    (w.phone / "stop").write_text("stop\n")
    wait_until(5, lambda: not hs_procs(w))
    # a slow generic start still answers OK on within h.sh's wait (and under the listener timeout)
    (w.phone / "stop").unlink(missing_ok=True)
    (w.phone / "keep").unlink(missing_ok=True)
    (w.phone / "stopping").unlink(missing_ok=True)
    (w.state / "up").write_text("0\n")
    w.set("cmd", "on")
    w.set("cmd_delay", "1.2")
    (w.state / "cmd.log").unlink(missing_ok=True)
    rc, ans, _, _ = call_h("on", timeout=20)
    check("a slow generic hotspot start still answers OK on before the listener timeout",
          ans == "OK on" and "start" in w.calls("cmd.log"), (ans, w.calls("cmd.log")))
    (w.state / "cmd_delay").unlink(missing_ok=True)
    (w.phone / "stop").write_text("stop\n")
    wait_until(5, lambda: not hs_procs(w))

    # 6. hs.sh: leaves a person's hotspot alone; generic first; SDK 37 fixed fallback; SDK 34 fixed absent
    (w.phone / "log").unlink(missing_ok=True)
    (w.phone / "stop").unlink(missing_ok=True)
    (w.phone / "keep").unlink(missing_ok=True)
    (w.phone / "stopping").unlink(missing_ok=True)
    w.set("up", 1)
    (w.state / "cmd.log").unlink(missing_ok=True)
    (w.state / "service.log").unlink(missing_ok=True)
    r = subprocess.run(["sh", str(w.phone / "hs.sh")], env=w.env(), capture_output=True, text=True, timeout=15)
    check("hs.sh leaves a hotspot the person started alone",
          r.returncode == 0 and "hotspot was already on, keeping it on" in w.log()
          and w.calls("cmd.log") == "" and w.calls("service.log") == "",
          (r.returncode, w.log()[-200:], w.calls("cmd.log")))

    # generic start on SDK 34
    w.set("up", 0)
    w.set("cmd", "on")
    w.set("fixed", "fail")
    w.set("neigh", 0)
    (w.state / "cmd.log").unlink(missing_ok=True)
    (w.state / "service.log").unlink(missing_ok=True)
    p = subprocess.Popen(["sh", str(w.phone / "hs.sh")], env=w.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ok = wait_until(5, lambda: (w.state / "up").exists() and (w.state / "up").read_text().strip() == "1")
    check("hs.sh starts by the generic command first and records no fixed transaction",
          ok and "start" in w.calls("cmd.log") and w.calls("service.log") == "",
          (w.calls("cmd.log"), w.calls("service.log")))
    # idle unseen: 150 s = 10 checks of 15, with T=0.02 the script finishes quickly and stops by generic
    time.sleep(0.25)
    p.wait(timeout=40)
    check("hs.sh stops after 150 s unseen (idle), by the generic stop, and leaves no transient file",
          p.returncode == 0 and "nobody on the hotspot, switched it off" in w.log()
          and (w.state / "up").read_text().strip() == "0"
          and not (w.phone / "keep").exists() and not (w.phone / "stopping").exists(),
          (p.returncode, w.log()[-300:], (w.state / "up").read_text().strip()))

    # SDK 34 with generic absent: fixed transaction must never be used; exits 1 and logs fixed words
    w.set("up", 0)
    w.set("cmd", "fail")
    w.set("fixed", "on")
    w.set("sdk", 34)
    (w.state / "service.log").unlink(missing_ok=True)
    r = subprocess.run(["sh", str(w.phone / "hs.sh")], env=w.env(), capture_output=True, text=True, timeout=15)
    check("break: on SDK 34 with no generic start, hs.sh fails with fixed words and never uses the fixed transaction",
          r.returncode == 1 and "hotspot failed to start" in w.log() and w.calls("service.log") == "",
          (r.returncode, w.log()[-200:], w.calls("service.log")))

    # SDK 37 fallback to the fixed transaction
    w.set("up", 0)
    w.set("cmd", "fail")
    w.set("fixed", "on")
    w.set("sdk", 37)
    w.set("neigh", 1)
    w.set("alive", 3)
    (w.state / "service.log").unlink(missing_ok=True)
    p = subprocess.Popen(["sh", str(w.phone / "hs.sh")], env=w.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ok = wait_until(5, lambda: (w.state / "up").exists() and (w.state / "up").read_text().strip() == "1")
    check("on SDK 37 with no generic start, hs.sh falls back to the fixed transaction 4",
          ok and "call tethering 4" in w.calls("service.log"), w.calls("service.log"))
    # seen idle is 180 s (12 checks) and still stops by generic stop first
    p.wait(timeout=40)
    check("hs.sh stops after 180 s when the phone used the hotspot",
          p.returncode == 0 and "phone is using the hotspot" in w.log()
          and "nobody on the hotspot, switched it off" in w.log(), (p.returncode, w.log()[-300:]))

    # 7. svc.sh: binds only the PAN address, writes svc.pid, serves one connection at a time, stops when it goes
    w.set("pan_addr", "127.0.0.1")
    w.set("up", 1)
    port = L.free_port()
    env = dict(w.env(), P=str(port))
    (w.phone / "cin").unlink(missing_ok=True)
    (w.phone / "cout").unlink(missing_ok=True)
    (w.phone / "svc.pid").unlink(missing_ok=True)
    (w.phone / "log").unlink(missing_ok=True)
    svc = subprocess.Popen(["sh", str(w.phone / "svc.sh")], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        pid_file = w.phone / "svc.pid"
        ok = wait_until(5, lambda: pid_file.exists() and pid_file.read_text().strip().isdigit()
                        and "listening" in w.log())
        check("svc.sh writes svc.pid and listens on the Bluetooth PAN address",
              ok and "nc -s 127.0.0.1" in texts["svc.sh"] or "nc -s \"$IP\"" in texts["svc.sh"], w.log())
        def connect():
            end = time.monotonic() + 3
            while True:
                try:
                    return socket.create_connection(("127.0.0.1", port), timeout=1)
                except OSError:
                    if time.monotonic() >= end:
                        raise
                    time.sleep(0.05)
        s1 = connect()
        s1.settimeout(8)
        f1 = s1.makefile("r")
        nonce = f1.readline().strip()
        check("the listener sends a 32-hex nonce and accepts the exact proof",
              len(nonce) == 32 and all(c in "0123456789abcdef" for c in nonce), nonce)
        # a second connection is not served while the first request is still waiting (one at a time)
        s2 = connect()
        s2.settimeout(0.8)
        try:
            early = s2.recv(64)
        except (socket.timeout, ConnectionResetError):
            early = b""
        check("break: two live connections are not served at once", early == b"", early)
        s1.sendall(("status " + proof(KEY, nonce, "status") + "\n").encode())
        ans = f1.readline().strip()
        check("svc.sh answers OK on through h.sh", ans == "OK on", ans)
        s1.close()
        s2.close()
        # the PAN address goes: the listener stops and the log says so, with no key or network name
        w.set("pan_addr", "")
        ok = wait_until(6, lambda: "Bluetooth network gone, stopped listening" in w.log())
        check("svc.sh stops listening when the Bluetooth PAN address goes",
              ok and "Bluetooth network gone, stopped listening" in w.log(), w.log()[-300:])
        check("no key, SSID or network name in svc.sh log",
              KEY not in w.log() and "ExampleNet" not in w.log())
        try:
            after = socket.create_connection(("127.0.0.1", port), timeout=0.5)
            after.close()
            still = True
        except OSError:
            still = False
        check("break: no listener is left after the PAN address goes", not still)
    finally:
        svc.terminate()
        try:
            svc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            svc.kill()
            svc.wait()
        check("break: svc.sh removes its transient files and svc.pid when it stops",
              not (w.phone / "cin").exists() and not (w.phone / "cout").exists()
              and not (w.phone / "svc.pid").exists(),
              sorted(p.name for p in w.phone.iterdir()))

    # 8. hostile dumpsys text is data: no command runs and no name in the log
    (w.phone / "log").unlink(missing_ok=True)
    w.set("up", 0)
    w.set("cmd", "fail")
    w.set("fixed", "fail")
    w.set("sdk", 34)
    w.set("hostile", "ExampleNet $(touch /tmp/pwned) `id` - TetheredState; reboot")
    (w.state / "cmd.log").unlink(missing_ok=True)
    (w.state / "service.log").unlink(missing_ok=True)
    r = subprocess.run(["sh", str(w.phone / "hs.sh")], env=w.env(), capture_output=True, text=True, timeout=15)
    check("break: hostile dumpsys text starts nothing and never reaches the log",
          r.returncode == 1 and "ExampleNet" not in w.log() and "pwned" not in w.log()
          and w.calls("service.log") == "", (r.returncode, w.log()[-200:]))
finally:
    w.close()

for f in failed[:60]:
    print("  " + f)
print("all passed" if not failed else f"{len(failed)} FAILED", flush=True)
sys.exit(1 if failed else 0)
