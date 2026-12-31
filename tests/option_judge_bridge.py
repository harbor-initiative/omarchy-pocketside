#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The judge option's phone part on a computer, against a fake server, fake hidden calls and a counting wake lock:
fields and limits, model check and model-missing vs dex failure, refusal order (missing, call, warm, low, saver,
memory), unreadable memory logs memory unknown and goes on, cores and memory flags, fixed server environment and
arguments, random port, key 600 deleted after health, /proc/net/tcp uid, one POST after health, answer cap and
rounding, kill/watcher/leftover, judge-stop, busy, repeat, wake lock release and no question in a log, argument or
file under the phone's model folder."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

WORK = Path(tempfile.mkdtemp(prefix="option-judge-bridge-", dir=str(J.scratch())))
MODEL = WORK / "model"
BIN = WORK / "bin"
SYS = WORK / "syscpu"
CFG = WORK / "cfg.json"
TCP = WORK / "tcp"
MEM = WORK / "meminfo"
SRVLOG = WORK / "server.log"
DUMPLOG = WORK / "dumpsys.log"
AWAKELOG = WORK / "awake.log"
CTR = WORK / "battery-counter"
for d in (MODEL, BIN, SYS):
    d.mkdir(parents=True, exist_ok=True)

QUESTION_MARK = "MadeUpQuestionWord"

FAKE_SERVER = r'''#!@PY@
import json, os, socket, sys, time
CFG = r"@CFG@"
LOG = r"@LOG@"
def log(ev):
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps(ev) + "\n")
    except OSError:
        pass
def cfg():
    try:
        return json.load(open(CFG))
    except Exception:
        return {}
c = cfg()
log({"ev": "argv", "argv": sys.argv, "cwd": os.getcwd(), "env": sorted(os.environ), "t": time.time()})
if c.get("die"):
    log({"ev": "die"})
    sys.exit(0)
if c.get("hang"):
    time.sleep(30)
    sys.exit(0)
args = sys.argv[1:]
def val(flag):
    return args[args.index(flag) + 1] if flag in args else None
port = int(val("--port"))
keyfile = val("--api-key-file")
try:
    key = open(keyfile, "rb").read().decode("ascii")
    mode = oct(os.stat(keyfile).st_mode & 0o777)
except Exception as e:
    key, mode = None, type(e).__name__
log({"ev": "key", "mode": mode})
if not c.get("no_tcp"):
    uid = c.get("uid", os.getuid())
    line = "   0: 0100007F:%04X 00000000:0000 0A 00000000:00000000 00:00000000 00000000 %4d 0 0 0 0 0\n" % (port, uid)
    try:
        open(c["tcp"], "w").write(line)
    except Exception:
        pass
if c.get("health_delay"):
    time.sleep(float(c["health_delay"]))
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", port))
s.listen(5)
log({"ev": "listen", "port": port, "pid": os.getpid(), "t": time.time()})
while True:
    try:
        conn, _ = s.accept()
    except OSError:
        break
    data = b""
    try:
        while b"\r\n\r\n" not in data:
            b = conn.recv(65536)
            if not b:
                break
            data += b
        head, rest = data.split(b"\r\n\r\n", 1)
        lines = head.decode("ascii", "replace").split("\r\n")
        method, path = lines[0].split()[:2]
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        if path == "/health":
            log({"ev": "health", "t": time.time()})
            body = json.dumps({"status": c.get("health_status", "ok")}).encode()
            conn.sendall(("HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)).encode() + body)
            conn.close()
        elif path == "/completion":
            n = int(headers.get("content-length", "0"))
            while len(rest) < n:
                b = conn.recv(65536)
                if not b:
                    break
                rest += b
            bodyin = rest[:n]
            log({"ev": "post", "auth": headers.get("authorization", "") == "Bearer " + (key or ""),
                 "len": len(bodyin), "body": bodyin.decode("utf-8", "replace") if c.get("log_body") else "",
                 "t": time.time()})
            ans = c.get("answer")
            if ans is None:
                ans = {"content": "1 asks", "completion_probabilities": [
                    {"token": "1", "top_logprobs": [{"token": str(i), "logprob": -0.123456 - i} for i in range(10)]},
                    {"token": " ", "top_logprobs": [{"token": " ", "logprob": 0}]},
                    {"token": "asks", "top_logprobs": [{"token": "asks", "logprob": -0.1}]}]}
            raw = ans if isinstance(ans, str) else json.dumps(ans)
            body = raw.encode()
            if c.get("huge_header"):
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2000000\r\nConnection: close\r\n\r\n" + body[:100])
            else:
                conn.sendall(("HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)).encode() + body)
            conn.close()
            log({"ev": "answered", "t": time.time()})
        else:
            conn.close()
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
'''

DUMP = r'''#!@PY@
import json, os, sys
CFG = r"@CFG@"
LOG = r"@DUMPLOG@"
CTR = r"@CTR@"
c = json.load(open(CFG))
with open(LOG, "a") as f:
    f.write(json.dumps({"prog": "dumpsys", "argv": sys.argv[1:]}) + "\n")
if sys.argv[1:2] == ["battery"]:
    seq = c.get("battery_seq")
    if seq:
        n = int(open(CTR).read()) if os.path.exists(CTR) else 0
        open(CTR, "w").write(str(n + 1))
        temp = seq[min(n, len(seq) - 1)]
    else:
        temp = c.get("temperature", 300)
    print("  temperature:", temp)
    print("  level:", c.get("level", 80))
    print("  status:", c.get("status", 2))
elif sys.argv[1:2] == ["thermalservice"]:
    print("Thermal Status:", c.get("thermal", 0))
'''

SETTINGS = r'''#!@PY@
import json, os, sys
CFG = r"@CFG@"
LOG = r"@DUMPLOG@"
c = json.load(open(CFG))
with open(LOG, "a") as f:
    f.write(json.dumps({"prog": "settings", "argv": sys.argv[1:]}) + "\n")
print(c.get("low_power", 0))
'''


def write_cfg(**kw):
    c = {"tcp": str(TCP), "temperature": 300, "level": 80, "status": 2, "thermal": 0, "low_power": 0,
         "log_body": True}
    c.update(kw)
    CFG.write_text(json.dumps(c))


def reset_logs():
    for p in (SRVLOG, DUMPLOG, AWAKELOG, CTR):
        p.unlink(missing_ok=True)
    TCP.unlink(missing_ok=True)


def model_sums(server_size):
    lines = [f"e2b.gguf 10 {'0' * 64}", f"llama-server {server_size} {'1' * 64}"]
    (MODEL / "model.sums").write_text("\n".join(lines) + "\n")


def write_mem(kb):
    MEM.write_text(f"MemTotal: 4000000 kB\nMemAvailable: {kb} kB\n")


def write_cpu(online, freqs):
    (SYS / "online").write_text(online + "\n")
    for d in list(SYS.glob("cpu*")):
        shutil.rmtree(d)
    for i, freq in freqs.items():
        p = SYS / f"cpu{i}" / "cpufreq"
        p.mkdir(parents=True, exist_ok=True)
        (p / "cpuinfo_max_freq").write_text(str(freq) + "\n")


def logs(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def srv():
    return logs(SRVLOG)


def install_fake_server():
    text = (FAKE_SERVER.replace("@PY@", sys.executable).replace("@CFG@", str(CFG))
            .replace("@LOG@", str(SRVLOG)))
    p = MODEL / "llama-server"
    p.write_text(text)
    p.chmod(0o755)
    model_sums(p.stat().st_size)


(SYS / "online").write_text("0-7\n")
for i, freq in enumerate((1000000, 2000000, 3000000, 4000000, 5000000, 6000000, 7000000, 8000000)):
    p = SYS / f"cpu{i}" / "cpufreq"
    p.mkdir(parents=True, exist_ok=True)
    (p / "cpuinfo_max_freq").write_text(f"{freq}\n")
(MODEL / "e2b.gguf").write_bytes(b"weights123")
(TCP).write_text("")
write_mem(525313)
write_cfg()

# server and scripts are generated once the work folder exists
for name, text in (("dumpsys", DUMP), ("settings", SETTINGS)):
    text = (text.replace("@PY@", sys.executable).replace("@CFG@", str(CFG))
            .replace("@DUMPLOG@", str(DUMPLOG)).replace("@CTR@", str(CTR)))
    p = BIN / name
    p.write_text(text)
    p.chmod(0o755)

# a small binary that sleeps and keeps our server path as its command name, for watcher and leftover checks
SLEEP_SRC = WORK / "sleep.c"
SLEEP_BIN = WORK / "sleepbin"
SLEEP_SRC.write_text('#include <unistd.h>\nint main(int argc, char **argv) { sleep(30); return 0; }\n')
subprocess.run(["gcc", "-O0", "-o", str(SLEEP_BIN), str(SLEEP_SRC)], check=True, timeout=30)
SLEEP_BIN.chmod(0o755)

# the copied Judge.java with only package-private statics changed for the test machine
src = (HERE.parent / "options" / "judge" / "phone" / "Judge.java").read_text()
values = {
    "MODEL": f'"{MODEL}"', "SH": '"/bin/sh"', "BIN": f'"{BIN}/"', "TCP": f'"{TCP}"',
    "MEMINFO": f'"{MEM}"', "SYS_CPU": f'"{SYS}"', "LOAD_MS": "3000", "RUN_MS": "6000",
    "HEAT_MS": "150", "POLL_MS": "20", "WATCH_S": "2", "WAKE_MS": "60000", "OWN_UID": str(os.getuid()),
}
for name, val in values.items():
    src, n = re.subn(rf'(?m)^(\s*static (?:String|long|int) {name} = ).*?;', rf'\g<1>{val};', src)
    assert n == 1, (name, n)
src = src.replace("static Calls calls = Option_judge::hiddenCall;", "static Calls calls = JudgeTestCalls::inCall;")
src = src.replace("static Awake awake = new Awake.Power();", "static Awake awake = new JudgeTestAwake();")
(WORK / "Judge.java").write_text(src)

(WORK / "JudgeTestCalls.java").write_text(r'''import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
final class JudgeTestCalls {
    public static boolean inCall() throws Exception {
        File f = new File(System.getenv("PK_PHONE"), "judge-call.txt");
        if (!f.exists()) return false;
        return !new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8).trim().equals("0");
    }
}
''')
(WORK / "JudgeTestAwake.java").write_text(r'''import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
final class JudgeTestAwake implements Awake {
    static void log(String s) {
        try {
            File f = new File(System.getenv("PK_CALLS"), "awake.log");
            f.getParentFile().mkdirs();
            Files.write(f.toPath(), (System.currentTimeMillis() + " " + s + "\n").getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) { }
    }
    public boolean acquire(String tag) { log("acquire " + tag); return true; }
    public void release() { log("release"); }
}
''')

# leftover at load: our sleeping server by its path is killed; another program is left alone
prog = MODEL / "llama-server"
shutil.copyfile(SLEEP_BIN, prog)
prog.chmod(0o755)
model_sums(prog.stat().st_size)
(MODEL / "run").mkdir(exist_ok=True)
ours = subprocess.Popen([str(prog), "x"])
other = subprocess.Popen(["/bin/sleep", "30"])
time.sleep(0.2)
(MODEL / "run" / "pid").write_text(f"{ours.pid}\n")

h = hub.Hub().start(options=[])
AWAKELOG = h.calls / "awake.log"
try:
    stubs = [HERE.parent / "options" / "judge" / "phone" / "stubs" / "com/android/internal/telecom/ITelecomService.java",
             HERE.parent / "options" / "judge" / "phone" / "stubs" / "android/media/IAudioService.java"]
    h.install("judge", [WORK / "Judge.java", WORK / "JudgeTestCalls.java", WORK / "JudgeTestAwake.java", *stubs])
    r = h.ask("hello", options=["judge"], limit=10)
    L.check("hello loads Option_judge and offers judge when model files are there",
            r and r.get("ok") is True and r.get("failed") == [] and "judge" in r.get("can", []), r)
    L.until(3, lambda: ours.poll() is not None)
    L.check("leftover: our earlier server pid is killed at load, another program is left alone",
            ours.poll() is not None and other.poll() is None and "an earlier server was ended" in h.log(),
            (ours.poll(), other.poll(), h.log()[-300:]))
    other.kill()
    other.wait(5)
    (MODEL / "run" / "pid").unlink(missing_ok=True)

    # switch to the fake HTTP server
    install_fake_server()
    r = h.ask("hello", options=["judge"])
    L.check("greet checks the model again and keeps judge in can", r and r.get("ok") is True and "judge" in h.ask("ping").get("can", []), r)

    def press(body=None, timeout=6):
        return h.ask("judge", body=body if body is not None else QUESTION_MARK, limit=timeout)

    def clean_server_checks():
        ev = srv()
        argv = next((x["argv"] for x in ev if x["ev"] == "argv"), [])
        return ev, argv

    reset_logs()
    write_cfg()
    r = press()
    ev, argv = clean_server_checks()
    args = argv[1:]
    L.check("a normal press answers ok with content and probs, one POST",
            r and r.get("ok") is True and r.get("content") == "1 asks" and isinstance(r.get("probs"), list)
            and r.get("re"), r)
    first = r["probs"][0] if r and r.get("probs") else None
    L.check("probs keep at most 8 alternatives and logprobs in 4 places",
            first is not None and len(first[1]) == 8 and first[1][0][1] == round(-0.123456, 4),
            first and first[1][:2])
    L.check("the server arguments are fixed, random port and flags from the online fastest cores",
            args[:2] == ["-m", "e2b.gguf"] and args[2:4] == ["--host", "127.0.0.1"]
            and args[4] == "--port" and 20000 <= int(args[5]) < 40000
            and args[6:10] == ["--api-key-file", "run/key", "-c", "4096"]
            and args[10:20] == ["-t", "4", "-tb", "4", "-np", "1", "--cache-ram", "0", "--no-webui", "--no-repack"]
            and args[20:] == ["-C", "0xF0", "-Cb", "0xF0", "--cpu-strict", "1", "--cpu-strict-batch", "1"], argv)
    a = next((x for x in ev if x["ev"] == "argv"), None)
    L.check("the server runs in the model folder without the bridge's environment",
            a and a["cwd"] == str(MODEL)
            and {"HOME", "LD_LIBRARY_PATH", "TMPDIR"} <= set(a["env"])
            and not any(x in a["env"] for x in ("PATH", "PK_PHONE", "PK_CALLS", "POCKETSIDE_DIR", "XDG_RUNTIME_DIR"))
            and a["argv"][0] == str(prog), a)
    keyev = next((x for x in ev if x["ev"] == "key"), None)
    health = next((x for x in ev if x["ev"] == "health"), None)
    post = next((x for x in ev if x["ev"] == "post"), None)
    L.check("the key file is 600, deleted after /health, and the POST comes after health with the key",
            keyev and keyev["mode"] == "0o600" and not (MODEL / "run" / "key").exists()
            and health and post and health["t"] <= post["t"] and post["auth"] is True
            and post["len"] == len(QUESTION_MARK) and QUESTION_MARK in post["body"], (keyev, post))
    L.check("the question is in no log, server argument or file under the model folder",
            QUESTION_MARK not in h.log() and QUESTION_MARK not in json.dumps(argv)
            and not any(QUESTION_MARK in p.read_text(errors="ignore") for p in MODEL.rglob("*") if p.is_file()),
            h.log()[-200:])
    last_pid = next((x["pid"] for x in reversed(ev) if x["ev"] == "listen"), None)
    L.check("run/ is emptied and the server is gone after the answer",
            not list((MODEL / "run").glob("*")) and last_pid is not None
            and not Path(f"/proc/{last_pid}").exists(), last_pid)
    L.until(2, lambda: AWAKELOG.exists() and
            [x.split(" ", 1)[1] for x in AWAKELOG.read_text().splitlines() if " " in x]
            == ["acquire pocketside:judge", "release"])
    awake = AWAKELOG.read_text().splitlines() if AWAKELOG.exists() else []
    L.check("the wake lock is acquired before the server and released after the answer",
            [x.split(" ", 1)[1] for x in awake if " " in x] == ["acquire pocketside:judge", "release"],
            awake)

    # core flags when online has two cores; no speed files: no core flags
    reset_logs()
    write_cpu("0-1", {0: 500, 1: 900})
    r = press()
    _, argv = clean_server_checks()
    args = argv[1:]
    L.check("two online cores: -t 2 and mask of both fastest cores",
            r and r.get("ok") is True and ["-t", "2", "-tb", "2"] == args[10:14]
            and args[20:] == ["-C", "0x3", "-Cb", "0x3", "--cpu-strict", "1", "--cpu-strict-batch", "1"], argv)
    reset_logs()
    write_cpu("0-7", {})
    r = press()
    _, argv = clean_server_checks()
    args = argv[1:]
    L.check("no core speeds readable: -t 4 and neither core flag",
            r and r.get("ok") is True and args[10:14] == ["-t", "4", "-tb", "4"]
            and "-C" not in args and "-Cb" not in args and "--cpu-strict" not in args, argv)
    write_cpu("0-7", {i: 1000000 * (i + 1) for i in range(8)})

    # missing model: no server; can drops judge; hello reports model missing not failed; restored comes back
    reset_logs()
    (MODEL / "model.sums").rename(MODEL / "model.sums.off")
    r = press()
    p = h.ask("ping")
    L.check("missing model: press answers missing, no server started, can drops judge",
            r and r.get("error") == "missing" and not srv() and "judge" not in (p or {}).get("can", []),
            (r, srv(), p))
    (MODEL / "model.sums.off").rename(MODEL / "model.sums")
    (MODEL / "e2b.gguf").write_bytes(b"short")
    r = h.ask("hello", options=["judge"])
    p = h.ask("ping")
    L.check("model size mismatch: hello has no judge in can and no failed",
            r and r.get("ok") is True and r.get("failed") == [] and "judge" not in p.get("can", []), (r, p))
    (MODEL / "e2b.gguf").write_bytes(b"weights123")
    r = h.ask("hello", options=["judge"])
    p = h.ask("ping")
    L.check("model restored: judge is offered again", r and "judge" in p.get("can", []), (r, p))

    # refusal order and sentences
    reset_logs()
    write_cfg()
    h.phone_file("judge-call.txt", "0")
    for label, kw, err in (
            ("call", {"call": "1"}, "call"),
            ("warm battery", {"temperature": 390}, "warm"),
            ("warm thermal", {"thermal": 3}, "warm"),
            ("low battery", {"level": 19, "status": 0}, "low"),
            ("battery saver", {"low_power": 1}, "saver"),
            ("memory", {"mem_kb": 524287}, "memory")):
        reset_logs()
        h.phone_file("judge-call.txt", kw.get("call", "0"))
        cfg = {k: v for k, v in kw.items() if k != "mem_kb"}
        write_cfg(**cfg)
        if "mem_kb" in kw:
            write_mem(kw["mem_kb"])
        else:
            write_mem(525313)
        r = press()
        L.check(f"{label} refuses before any server starts with {err}",
                r and r.get("ok") is False and r.get("error") == err and not srv(), (r, srv()))
    h.phone_file("judge-call.txt", "0")
    write_mem(525313)
    reset_logs()
    write_cfg(level=19, status=2)
    r = press()
    L.check("battery under 20% while charging is allowed", r and r.get("ok") is True, r)
    write_mem(524288)  # 512 MB below the model plus 10 bytes
    reset_logs()
    write_cfg()
    r = press()
    L.check("memory under model + 512 MB refuses with memory and starts no server",
            r and r.get("error") == "memory" and not srv(), (r, srv()))
    write_mem(525313)

    # unreadable memory: does not refuse, logs the fixed phone word, adds memory unknown to the answer
    reset_logs()
    MEM.unlink()
    write_cfg()
    r = press()
    L.check("unreadable memory does not refuse, logs memory unknown and says so in the answer",
            r and r.get("ok") is True and r.get("memory") == "unknown" and "memory unknown" in h.log()
            and not any(x["ev"] == "error" for x in srv()), (r, h.log()[-300:]))
    write_mem(525313)

    # heat 43 C during the press stops it
    reset_logs()
    write_cfg(battery_seq=[380, 440], health_delay=0.5)
    r = press()
    L.check("heat 43 C during a press stops it with warm and leaves no server or key",
            r and r.get("error") == "warm" and not (MODEL / "run" / "key").exists(), (r, srv()))
    write_cfg()

    # /proc/net/tcp uid: another uid means no question and a failed press
    reset_logs()
    write_cfg(uid=9999)
    r = press()
    L.check("a port owned by another uid is not asked: failed and no POST",
            r and r.get("error") == "failed" and not any(x["ev"] == "post" for x in srv()), (r, srv()))
    reset_logs()
    write_cfg(no_tcp=True)
    r = press()
    L.check("no listener in /proc/net/tcp is not asked: failed and no POST",
            r and r.get("error") == "failed" and not any(x["ev"] == "post" for x in srv()), (r, srv()))
    reset_logs()
    write_cfg(health_status="no")
    r = press()
    L.check("a health answer that is not ok starts no question", r and r.get("error") == "failed"
            and not any(x["ev"] == "post" for x in srv()), (r, srv()))
    write_cfg()

    # server dies, hangs, bad answer and answer cap
    for label, cfg, length in (
            ("server dies", {"die": True}, 3),
            ("server hangs", {"hang": True}, 4),
            ("bad answer without top_logprobs", {"answer": {"content": "1", "completion_probabilities": [{"token": "1"}]}}, 1),
            ("answer over 60,000 bytes", {"answer": {"content": "x" * 70000, "completion_probabilities": []}}, 1),
            ("answer header over 1 MB", {"answer": "{}", "huge_header": True}, 1)):
        reset_logs()
        write_cfg(**cfg)
        r = press(timeout=length + 3)
        L.check(f"{label}: failed and no server or key left",
                r and r.get("ok") is False and r.get("error") == "failed"
                and not (MODEL / "run" / "key").exists() and not list((MODEL / "run").glob("*")), (r, srv()))
    write_cfg()

    # busy on a second press and judge-stop while the first runs
    reset_logs()
    write_cfg(health_delay=0.6)
    rid1 = "a" * 32
    h.messages.clear()
    h.send({"id": rid1, "do": "judge", "body": QUESTION_MARK})
    L.until(3, lambda: any(x["ev"] == "argv" for x in srv()))
    r2 = h.ask("judge", body=QUESTION_MARK)
    L.check("a second press while one runs answers busy", r2 and r2.get("error") == "busy", r2)
    r1 = h.answer(rid1, 6)
    L.check("the first press still finishes ok", r1 and r1.get("ok") is True, r1)
    write_cfg()
    reset_logs()
    write_cfg(health_delay=3)
    rid3 = "b" * 32
    h.send({"id": rid3, "do": "judge", "body": QUESTION_MARK})
    L.until(3, lambda: any(x["ev"] == "argv" for x in srv()))
    t0 = time.time()
    rs = h.ask("judge-stop")
    L.check("judge-stop answers ok at once", rs and rs.get("ok") is True and time.time() - t0 < 1, rs)
    r3 = h.answer(rid3, 4)
    L.check("the stopped press answers stopped", r3 and r3.get("error") == "stopped", r3)
    rs = h.ask("judge-stop")
    L.check("judge-stop with no press answers ok", rs and rs.get("ok") is True, rs)
    write_cfg()

    # fields, bad_argument, repeat id
    reset_logs()
    bad = [
        ("no body", {}),
        ("body not a string", {"body": 5}),
        ("extra field", {"body": "x", "extra": 1}),
        ("body too long", {"body": "x" * 48001}),
    ]
    for label, kw in bad:
        r = h.ask("judge", **kw)
        L.check(f"judge refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)
    r = h.ask("judge-stop", extra=1)
    L.check("judge-stop with an extra field is bad_argument", r and r.get("error") == "bad_argument", r)
    L.check("no refused request started a server", not srv(), srv())
    rid = "c" * 32
    reset_logs()
    write_cfg()
    r1 = h.ask("judge", rid=rid, body=QUESTION_MARK)
    h.replies.pop(rid, None)
    r2 = h.ask("judge", rid=rid, body=QUESTION_MARK)
    L.check("a repeated id is answered ok once and repeat after it ends",
            r1 and r1.get("ok") is True and r2 and r2.get("error") == "repeat"
            and len([x for x in srv() if x["ev"] == "argv"]) == 1, (r1, r2))

    # wake lock balance after every path, model check at press, and dex failure at hello
    def wake_counts():
        lines = AWAKELOG.read_text().splitlines() if AWAKELOG.exists() else []
        return (sum(1 for x in lines if " acquire " in x), sum(1 for x in lines if " release" in x))
    L.until(2, lambda: wake_counts()[0] == wake_counts()[1] and wake_counts()[0] > 0)
    acq, rel = wake_counts()
    L.check("every wake lock acquired was released", acq == rel and acq > 0, (acq, rel))
    model = (MODEL / "model.sums")
    model.rename(MODEL / "model.sums.off")
    r = press()
    p = h.ask("ping")
    L.check("model removed at press: missing and can no longer lists judge",
            r and r.get("error") == "missing" and "judge" not in p.get("can", []), (r, p))
    (MODEL / "model.sums.off").rename(MODEL / "model.sums")
    r = h.ask("hello", options=["judge"])
    L.check("restored model at hello offers judge again", r and "judge" in h.ask("ping").get("can", []), r)

    # watcher kills a server whose pid is still ours after WATCH_S
    prog = MODEL / "llama-server"
    shutil.copyfile(SLEEP_BIN, prog)
    prog.chmod(0o755)
    model_sums(prog.stat().st_size)
    reset_logs()
    write_cfg()
    ridw = "d" * 32
    h.send({"id": ridw, "do": "judge", "body": QUESTION_MARK})
    pidf = MODEL / "run" / "pid"
    pidw = None
    for _ in range(100):
        if pidf.exists():
            t = pidf.read_text().strip()
            if t.isdigit():
                pidw = int(t)
                break
        time.sleep(0.02)
    t_start = time.time()
    killed = False
    if pidw is not None:
        for _ in range(150):
            if not Path(f"/proc/{pidw}").exists():
                killed = True
                break
            time.sleep(0.02)
    took = time.time() - t_start
    h.ask("judge-stop")
    h.answer(ridw, 3)
    L.check("the watcher kills a server of ours after WATCH_S",
            killed and 1.2 <= took <= 3.5, (pidw, round(took, 2), killed))
    install_fake_server()

    # remove the dex: hello reports judge in failed, not model missing
    (h.bridge / "option-judge.dex").unlink(missing_ok=True)
    h.ask("hello", options=[])
    r = h.ask("hello", options=["judge"])
    p = h.ask("ping")
    L.check("a missing judge dex is in hello failed, not mistaken for a missing model",
            r and r.get("ok") is True and r.get("failed") == ["judge"] and "judge" not in p.get("can", []),
            (r, p))
finally:
    shutil.rmtree(WORK, ignore_errors=True)
    h.close()
L.finish()
