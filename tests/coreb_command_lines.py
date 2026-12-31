# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Camera alone prints one line from the state; door PORT waits for kit.said and prints its sentence (or "No
answer. Try again."); applog prints and colours the log until Ctrl+C; --pause waits for Enter; dial link reads the
address as dial number input; unlock and dial number read standard input within 128 and 200 characters."""
import contextlib
import importlib.machinery
import io
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="coreb-command-lines-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
RUN = WORK / "run" / "pocketside"
RUN.mkdir(parents=True, mode=0o700)
STATE = RUN / "state.json"
CTL = RUN / "ctl.sock"
ENV = {**os.environ, "HOME": str(WORK / "home")}
(WORK / "home").mkdir(mode=0o700, exist_ok=True)
ENV.pop("NO_COLOR", None)
CLI = str(HERE.parent / "service" / "pocketside")
LOCK = threading.Lock()
REQS = []
MODE = {"applog": "stream"}


def write_state(**fields):
    st = {"v": 1, "time": int(time.time()), "phone": {}, "screen": {}, "camera": None, "kit": {"said": None}}
    st.update(fields)
    tmp = STATE.with_name("state.tmp")
    with LOCK:
        tmp.write_text(json.dumps(st))
        os.replace(tmp, STATE)


def set_said(n, port, ok, text):
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {"v": 1, "time": int(time.time())}
    st["kit"] = {"said": {"n": n, "port": port, "ok": ok, "text": text}}
    tmp = STATE.with_name("state.tmp")
    with LOCK:
        tmp.write_text(json.dumps(st))
        os.replace(tmp, STATE)


def reply(conn, d):
    try:
        conn.sendall(json.dumps(d).encode() + b"\n")
    except OSError:
        pass


def handle(conn):
    try:
        f = conn.makefile("rb")
        line = f.readline(65536)
        if not line:
            return
        m = json.loads(line)
        cmd, said = m["cmd"], m.get("input")
        REQS.append((cmd, said))
        if cmd == ["status"]:
            reply(conn, {"ok": True, "text": "Running."})
        elif cmd == ["door", "1234"]:
            set_said(1, 1234, True, "localhost:1234 is on your phone.")
            reply(conn, {"ok": True, "text": ""})
        elif cmd == ["door", "4321"]:
            set_said(1, 4321, False, "Nothing answers on localhost:4321 here.")
            reply(conn, {"ok": True, "text": ""})
        elif cmd[0] == "applog" and cmd[1:2] != ["open"]:
            conn.sendall(json.dumps({"ok": True, "text": "Log of Example (com.example.app). Ctrl + C ends it."}).encode() + b"\n")
            conn.sendall(b"1700000000.123 100 100 I Example: hello\n")
            if MODE["applog"] == "stream":
                for i in range(200):
                    time.sleep(0.02)
                    try:
                        conn.sendall(f"1700000001.{i:03d} 100 100 D Example: line {i}\n".encode())
                    except OSError:
                        return
            conn.close()
        else:
            reply(conn, {"ok": True, "text": ""})
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


stop = threading.Event()
srv = socket.socket(socket.AF_UNIX)
if CTL.exists():
    CTL.unlink()
srv.bind(str(CTL))
srv.listen(16)
srv.settimeout(0.2)


def serve():
    while not stop.is_set():
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


thread = threading.Thread(target=serve, daemon=True)
thread.start()


def run(*args, input=""):
    return subprocess.run([sys.executable, "-I", "-B", CLI, *args], env=ENV, input=input,
                          capture_output=True, text=True, timeout=20)


try:
    # camera alone
    write_state(camera=None)
    r = run("camera")
    L.check("camera not offered says so and exits 1",
            r.returncode == 1 and r.stdout.strip() == "The phone's camera can't be used now.", (r.returncode, r.stdout))
    write_state(camera={"on": False, "facing": "back"})
    r = run("camera")
    L.check("camera off prints off (FACING)", r.returncode == 0 and r.stdout.strip() == "off (back)",
            (r.returncode, r.stdout))
    write_state(camera={"on": True, "live": True, "facing": "front", "used": False, "ask": True, "why": None})
    r = run("camera")
    L.check("camera on with picture prints picture, nobody looks and the keep question",
            r.returncode == 0 and r.stdout.strip() == "on (front), picture, nobody looks, asks: camera keep",
            (r.returncode, r.stdout))
    write_state(camera={"on": True, "live": False, "facing": "back", "used": True, "ask": False, "why": "taken"})
    r = run("camera")
    L.check("camera on without picture prints dark: WHY and in use",
            r.returncode == 0 and r.stdout.strip() == "on (back), dark: another app on the phone has it, in use",
            (r.returncode, r.stdout))

    # door PORT
    write_state(kit={"said": None})
    r = run("door", "1234")
    L.check("door PORT waits for a new kit.said and prints its text, exit 0",
            r.returncode == 0 and r.stdout.strip() == "localhost:1234 is on your phone.", (r.returncode, r.stdout))
    write_state(kit={"said": None})
    r = run("door", "4321")
    L.check("door PORT prints a failed kit.said and exits 1",
            r.returncode == 1 and r.stdout.strip() == "Nothing answers on localhost:4321 here.", (r.returncode, r.stdout))

    # applog, Ctrl+C
    write_state()
    MODE["applog"] = "stream"
    p = subprocess.Popen([sys.executable, "-I", "-B", CLI, "applog"], env=ENV, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    head = p.stdout.readline()
    first = p.stdout.readline()
    L.check("applog prints the answer head and the log line with the time turned into a clock",
            "Log of Example" in head and ".123 I Example: hello" in first and "1700000000" not in first,
            (head, first))
    os.kill(p.pid, signal.SIGINT)
    try:
        out, err = p.communicate(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()
        out, err = p.communicate()
    L.check("applog ends cleanly on Ctrl+C", p.returncode == 0, (p.returncode, out[:60], err[:120]))

    # --pause waits for Enter
    MODE["applog"] = "close"
    p = subprocess.Popen([sys.executable, "-I", "-B", CLI, "applog", "--pause"], env=ENV, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(0.5)
    L.check("applog --pause waits for Enter", p.poll() is None, p.poll())
    out, err = p.communicate("\n", timeout=8)
    L.check("after Enter, applog --pause ends 0 and said how to close",
            p.returncode == 0 and "Press Enter to close." in out, (p.returncode, out[-100:]))

    # dial link URL is sent on as dial number input
    before = len(REQS)
    r = run("dial", "link", "tel:+15550100")
    last = REQS[-1] if len(REQS) > before else None
    L.check("dial link URL is sent as dial number with the address as input",
            r.returncode == 0 and last == (["dial", "number"], "tel:+15550100"), (r.returncode, last))

    # unlock and dial number read standard input within their limits
    before = len(REQS)
    r = run("unlock", input="1234\n")
    last = REQS[-1] if len(REQS) > before else None
    L.check("unlock reads the PIN on standard input",
            r.returncode == 0 and last == (["unlock"], "1234"), (r.returncode, last))
    before = len(REQS)
    r = run("unlock", input="1" * 129 + "\n")
    L.check("unlock refuses more than 128 characters", r.returncode == 1 and len(REQS) == before,
            (r.returncode, r.stdout))
    r = run("unlock", input="1" * 128 + "\n")
    last = REQS[-1] if len(REQS) > before else None
    L.check("unlock accepts 128 characters", r.returncode == 0 and last == (["unlock"], "1" * 128),
            (r.returncode, last and len(last[1] or "")))
    before = len(REQS)
    r = run("dial", "number", input="5" * 201 + "\n")
    L.check("dial number refuses more than 200 characters", r.returncode == 1 and len(REQS) == before,
            (r.returncode, r.stdout))
    r = run("dial", "number", input="5" * 200 + "\n")
    last = REQS[-1] if len(REQS) > before else None
    L.check("dial number accepts 200 characters", r.returncode == 0 and last == (["dial", "number"], "5" * 200),
            (r.returncode, last and len(last[1] or "")))

    # the no-answer sentence of door PORT, with the wait shortened
    cli = importlib.machinery.SourceFileLoader("pocketside_cli_lines", CLI).load_module()

    class FakeTime:
        def __init__(self):
            self.t = 0

        def monotonic(self):
            self.t += 50
            return self.t

        def sleep(self, s):
            pass

    old_time, old_ask = cli.time, cli.ask
    cli.time, cli.ask = FakeTime(), lambda cmd, said=None: (0, "")
    write_state(kit={"said": None})
    text = io.StringIO()
    try:
        with contextlib.redirect_stdout(text):
            code = cli.door(["door", "5555"])
    finally:
        cli.time, cli.ask = old_time, old_ask
    L.check("door PORT with no new kit.said prints No answer. Try again. and exits 1",
            code == 1 and text.getvalue().strip() == "No answer. Try again.", (code, text.getvalue()))

    stamp = time.strftime("%H:%M:%S", time.localtime(1700000000))
    plain = cli.log_line("1700000000.123 100 100 W Example: hi", False)
    L.check("log_line turns epoch seconds into a clock",
            plain == f"{stamp}.123 W Example: hi", plain)
    coloured = cli.log_line("1700000000.123 100 100 W Example: hi", True)
    L.check("log_line colours the level when colour is on",
            coloured == f"\x1b[33m{stamp}.123 W Example: hi\x1b[0m", coloured)
finally:
    stop.set()
    try:
        srv.close()
    except OSError:
        pass
    thread.join(timeout=2)
    CTL.unlink(missing_ok=True)
L.finish()
