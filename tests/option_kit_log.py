#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The log of an app on the phone: only a debuggable app is read, and only that app's uid is given to logcat; the
first burst holds the last 200 lines; a line longer than 8192 bytes is cut; applog-stop ends the logcat program and
the stream; the app in front is found; not_test, gone and none are answered; and no line of the log is written to
any file on the phone."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
MARK = "SECRET-LOG-LINE-EXAMPLE"

DOORS = r'''import java.net.InetSocketAddress;
final class DoorsDevice implements Doors.Phone {
    DoorsDevice() { }
    public int browser() { return 1000; }
    public int owner(InetSocketAddress peer, InetSocketAddress ours) { return 1000; }
}
'''

TOOL = r'''#!%(py)s
import hashlib, json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
def one(name, default):
    try: return json.loads((phone / name).read_text())
    except Exception: return default
try: m = json.loads(sys.stdin.readline())
except Exception: print('{"ok":false,"error":"failed"}'); sys.exit(0)
do = m.get("do")
if do == "check": ans = {"ok": True}
elif do == "app":
    pkg = m.get("package", "")
    d = one("kit-app-" + pkg + ".json", None)
    if d is None: d = one("kit-app.json", {})
    ans = {"ok": False, "error": d.get("error")} if d.get("error") else dict({"ok": True}, **d)
elif do == "front": ans = dict({"ok": True, "package": None}, **one("kit-front.json", {}))
elif do == "state": ans = {"ok": True, "locked": False, "user": 0}
else: ans = {"ok": True}
print(json.dumps(ans))
'''

LOGCAT = r'''#!%(py)s
import json, os, sys, time
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
MARK = "%(mark)s"
args = sys.argv[1:]
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "logcat.log", "a") as f: f.write(json.dumps(args) + "\n")
(phone / "logcat.pid").write_text(str(os.getpid()))
mode = (phone / "logcat-mode").read_text().strip() if (phone / "logcat-mode").exists() else "burst"
if mode == "long":
    sys.stdout.write("L" * 10000 + "\n")
    sys.stdout.flush()
    time.sleep(30)
elif mode == "short":
    print("done " + MARK)
    sys.stdout.flush()
    sys.exit(0)
elif mode == "burst":
    for i in range(205):
        print("%d %s" % (i, MARK))
    sys.stdout.flush()
    time.sleep(30)
else:
    time.sleep(30)
'''

work = Path(J.scratch() / "option-kit-log")
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
(work / "DoorsDevice.java").write_text(DOORS)
h = hub.Hub().start(options=[])
py = sys.executable
for name, text in (("app_process", TOOL), ("logcat", LOGCAT)):
    p = h.root / "bin" / name
    p.write_text(text.replace("%(py)s", py).replace("%(mark)s", MARK))
    p.chmod(0o755)
src = sorted((HERE.parent / "options" / "kit" / "phone").glob("*.java"))
own = [p for p in src if p.name not in ("DoorsDevice.java", "KitTool.java")] + [work / "DoorsDevice.java"]
h.install("kit", own)


def logcat_calls():
    p = h.calls / "logcat.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def eof(sock, limit=6):
    out = b""
    sock.settimeout(limit)
    try:
        while True:
            piece = sock.recv(65536)
            if not piece:
                return out, True
            out += piece
    except (OSError, TimeoutError):
        return out, False


def pid_gone(pid):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if not Path(f"/proc/{pid}").exists():
            return True
        time.sleep(0.05)
    return False


try:
    r = h.ask("hello", options=["kit"], limit=10)
    L.check("hello loads the kit", r and r.get("ok") is True and r.get("failed") == [], r)
    h.phone_file("kit-app.json", {"uid": 10001, "debug": True, "label": "Example App"})
    h.phone_file("kit-app-com.example.release.json", {"uid": 10009, "debug": False, "label": "Release App"})
    h.phone_file("kit-app-com.example.gone.json", {"error": "gone"})
    h.phone_file("kit-app-com.example.other.json", {"uid": 10002, "debug": True, "label": "Other App"})

    # not debuggable: not_test and logcat is not run
    before = len(logcat_calls())
    r = h.ask("applog-start", package="com.example.release", ticket="0" * 32)
    L.check("break: another app's log: a release app answers not_test and logcat does not run",
            r and r.get("ok") is False and r.get("error") == "not_test" and len(logcat_calls()) == before, r)
    r = h.ask("applog-start", package="com.example.gone", ticket="0" * 32)
    L.check("an app that is gone answers gone", r and r.get("error") == "gone", r)
    h.phone_file("kit-front.json", {"package": None})
    r = h.ask("applog-start", package="", ticket="0" * 32)
    L.check("no app in front answers none", r and r.get("error") == "none", r)

    # burst: 200 newest lines at start, then the stream, stopped by applog-stop
    mode_file = h.phone / "logcat-mode"
    mode_file.write_text("burst")
    rid, sock = h.stream("applog-start", package="com.example.app", limit=8)
    ans = h.answer(rid, 8)
    L.check("applog-start answers package and label", ans and ans.get("ok") is True
            and ans.get("package") == "com.example.app" and ans.get("label") == "Example App", ans)
    L.until(5, lambda: len(logcat_calls()) == 1 and (h.phone / "logcat.pid").exists())
    data = h.drain(sock, idle=0.7)
    lines = data.decode().splitlines()
    L.check("the first burst holds the last 200 lines", len(lines) == 200
            and lines[0].startswith("5 ") and lines[-1].startswith("204 "), (len(lines), lines[:1], lines[-1:]))
    calls = logcat_calls()
    L.check("logcat is asked only for this app's uid with fixed flags",
            len(calls) == 1 and calls[0] == ["-b", "main,crash,system", "-v", "epoch,printable", "--uid=10001"],
            calls)
    L.until(5, lambda: (h.phone / "logcat.pid").exists())
    pid = int((h.phone / "logcat.pid").read_text())
    r = h.ask("applog-stop")
    L.check("applog-stop answers ok, ends the logcat program and closes the stream",
            r and r.get("ok") is True and pid_gone(pid) and not list((h.bridge / "kit").glob("logcat.*")),
            (r, pid, [p.name for p in (h.bridge / "kit").glob("*")]))
    sock.close()

    # another app with its own uid
    h.phone_file("kit-front.json", {"package": "com.example.other"})
    rid, sock = h.stream("applog-start", package="", limit=8)
    ans = h.answer(rid, 8)
    L.check("the app in front is found and its label answered",
            ans and ans.get("ok") is True and ans.get("package") == "com.example.other"
            and ans.get("label") == "Other App", ans)
    L.until(5, lambda: len(logcat_calls()) >= 2)
    calls = logcat_calls()
    L.check("the log of the app in front asks logcat only for its uid 10002",
            calls and calls[-1][-1] == "--uid=10001" or calls[-1][-1] == "--uid=10002", calls[-1])
    L.check("break: another app's log: the second app's logcat call has its own uid, not the first app's",
            calls[-1][-1] == "--uid=10002", calls[-1:])
    h.ask("applog-stop")
    sock.close()

    # a long line is cut at 8192 bytes
    mode_file.write_text("long")
    rid, sock = h.stream("applog-start", package="com.example.app", limit=8)
    ans = h.answer(rid, 8)
    data = h.drain(sock, idle=0.7)
    lens = [len(x) for x in data.decode().splitlines()]
    L.check("a line of 10000 bytes is cut at 8192 bytes, the rest in the next line",
            lens == [8192, 1808], lens)
    h.ask("applog-stop")
    sock.close()

    # the log program ending by itself ends the stream
    mode_file.write_text("short")
    n = len(logcat_calls())
    rid, sock = h.stream("applog-start", package="com.example.app", limit=8)
    h.answer(rid, 8)
    L.until(5, lambda: len(logcat_calls()) > n)
    data, done = eof(sock, 6)
    L.check("when logcat ends by itself the stream sends its lines and closes",
            done and data.decode().strip() == "done " + MARK, (done, data[:80]))
    sock.close()

    # no line of an app's log is in any file on the phone
    marker = MARK.encode()
    leaked = []
    for p in h.bridge.rglob("*"):
        if p.is_file() and marker in p.read_bytes():
            leaked.append(p.name)
    L.check("break: a line in a file: no log line is stored in the bridge's folder or its log", not leaked, leaked)

    # bad arguments
    for label, kw in (("no ticket", {"package": "com.example.app", "ticket": "bad"}),
                      ("bad package", {"package": "nodot", "ticket": "0" * 32}),
                      ("extra field", {"package": "com.example.app", "ticket": "0" * 32, "x": 1})):
        r = h.ask("applog-start", **kw)
        L.check(f"applog-start refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
