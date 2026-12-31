#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's doors (Doors.java) on a computer: door-open's checks and answers (bad_argument, browser, many, taken);
three doors at most; a closed door keeps its port and takes it again; only the standard browser's Chrome uid gets
through, every other connection is closed with no byte; a connection let through waits for the computer's + before
any byte goes on and then moves bytes both ways; ownerIn matches both ends of a /proc/net/tcp row."""
import json
import select
import shutil
import socket
import ssl
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

DOORS_DEVICE = r'''import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import org.json.*;
final class DoorsDevice implements Doors.Phone {
    static JSONObject cfg() {
        try {
            return new JSONObject(new String(Files.readAllBytes(Paths.get(System.getenv("PK_PHONE"), "doors.json")),
                    StandardCharsets.UTF_8));
        } catch (Exception e) { return new JSONObject(); }
    }
    DoorsDevice() throws Exception {
        String tcp = "0: 0100007F:1F90 0100007F:C350 01 0 0 0 4242 0 77\n";
        int uid = Doors.ownerIn(tcp, "", new InetSocketAddress("127.0.0.1", 50000),
                new InetSocketAddress("127.0.0.1", 8080));
        if (uid != 4242) throw new Exception("ownerIn positive");
        int other = Doors.ownerIn(tcp, "", new InetSocketAddress("127.0.0.1", 50001),
                new InetSocketAddress("127.0.0.1", 8080));
        if (other != -1) throw new Exception("ownerIn other port");
        String tcp6 = "0: 00000000000000000000000001000000:1F90 00000000000000000000000001000000:C350 01 0 0 0 77 0 88\n";
        int v6 = Doors.ownerIn("", tcp6, new InetSocketAddress("::1", 50000), new InetSocketAddress("::1", 8080));
        if (v6 != 77) throw new Exception("ownerIn v6");
    }
    public int browser() throws Exception {
        int v = cfg().optInt("browser", 1000);
        if (v == -999) throw new Exception("browser");
        return v;
    }
    public int owner(InetSocketAddress peer, InetSocketAddress ours) throws Exception {
        int v = cfg().optInt("owner", 1000);
        if (v == -999) throw new Exception("owner");
        return v;
    }
}
'''

TOOL = r'''#!%(py)s
import json, os, sys
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
if sys.argv[1:] and sys.argv[-1] == "look-back":
    print('{"ok":true}'); sys.exit(0)
try: m = json.loads(sys.stdin.readline())
except Exception: print('{"ok":false,"error":"failed"}'); sys.exit(0)
if m.get("do") == "check": print('{"ok":true}')
elif m.get("do") == "state": print('{"ok":true,"locked":false,"user":0}')
else: print('{"ok":true}')
'''

work = Path(J.scratch() / "option-kit-doors-bridge")
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
(work / "DoorsDevice.java").write_text(DOORS_DEVICE)
h = hub.Hub().start(options=[])
p = h.root / "bin" / "app_process"
p.write_text(TOOL % {"py": sys.executable})
p.chmod(0o755)
src = sorted((HERE.parent / "options" / "kit" / "phone").glob("*.java"))
own = [p for p in src if p.name not in ("DoorsDevice.java", "KitTool.java")] + [work / "DoorsDevice.java"]
h.install("kit", own)


def cfg(**kw):
    h.phone_file("doors.json", {"browser": 1000, "owner": 1000, **kw})


def raw_client(port):
    s = socket.create_connection(("127.0.0.1", port), 3)
    s.settimeout(3)
    return s


def read_eof(s, limit=3):
    s.settimeout(limit)
    out = b""
    try:
        while True:
            b = s.recv(4096)
            if not b:
                return out, True
            out += b
    except (socket.timeout, TimeoutError, OSError):
        return out, False


try:
    cfg()
    r = h.ask("hello", options=["kit"], limit=10)
    L.check("hello loads Option_kit with its doors", r and r.get("ok") is True and r.get("failed") == []
            and {"kit", "doors"} <= set(r.get("can") or []), r)

    # bad arguments
    for label, kw in (("no port", {}), ("a string port", {"port": "8080"}), ("a low port", {"port": 80}),
                      ("a high port", {"port": 65536}), ("an extra field", {"port": 8080, "x": 1})):
        r = h.ask("door-open", **kw)
        L.check(f"door-open refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)
    r = h.ask("door-close", port=65536)
    L.check("door-close refuses a port above 65535: bad_argument", r and r.get("error") == "bad_argument", r)
    r = h.ask("door-close", port=80)
    L.check("door-close refuses a port under 1024: bad_argument", r and r.get("error") == "bad_argument", r)

    # browser not Chrome, and browser/owner throwing
    cfg(browser=-1)
    p1 = L.free_port()
    r = h.ask("door-open", port=p1)
    L.check("without Chrome as the standard browser door-open answers browser", r and r.get("error") == "browser", r)
    cfg(browser=-999)
    r = h.ask("door-open", port=p1)
    L.check("a browser question that throws answers failed", r and r.get("error") == "failed", r)
    cfg()

    # taken: another program listens on the port
    blocker = socket.socket()
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    taken = blocker.getsockname()[1]
    r = h.ask("door-open", port=taken)
    L.check("a port another program listens on answers taken", r and r.get("error") == "taken", r)
    blocker.close()

    # open, limits, one connection through
    ports = []
    for _ in range(3):
        port = L.free_port()
        ports.append(port)
    for port in ports:
        r = h.ask("door-open", port=port)
        L.check(f"door-open on {port} answers ok", r and r.get("ok") is True, r)
    extra = L.free_port()
    r = h.ask("door-open", port=extra)
    L.check("a fourth open door answers many", r and r.get("error") == "many", r)

    # a non-Chrome connection is closed with no byte and never dials the computer
    port = ports[0]
    cfg(owner=9999)
    c = raw_client(port)
    data, done = read_eof(c)
    L.check("break: a non-Chrome uid gets through: a connection of another uid is closed with no byte",
            data == b"" and done, (data, done))
    c.close()
    L.check("the refused connection did not dial the computer", None not in h.tickets, h.tickets)

    # Chrome's connection waits for the computer's +, then moves bytes both ways
    cfg(owner=1000)
    c = raw_client(port)
    c.sendall(b"GET / HTTP/1.0\r\n\r\n")
    svc = h.wait(lambda: h.tickets.pop(None, None), 5)
    L.check("a connection of Chrome's uid dials the computer with a door data stream", svc is not None)
    if svc is not None:
        time.sleep(0.3)
        c.settimeout(0.2)
        early = b""
        try:
            early = c.recv(100)
        except (socket.timeout, TimeoutError):
            pass
        L.check("before the computer's + the browser gets no byte", early == b"", early)
        svc.settimeout(2)
        svc.sendall(b"+")
        got = svc.recv(4096)
        L.check("after the + the browser's request reaches the computer", got == b"GET / HTTP/1.0\r\n\r\n", got)
        svc.sendall(b"HTTP/1.0 200 OK\r\n\r\nhello")
        c.settimeout(3)
        back = c.recv(4096)
        L.check("the service's bytes reach the browser", back == b"HTTP/1.0 200 OK\r\n\r\nhello", back)
        svc.close()
    c.close()

    # close one door, all doors; a closed door keeps its port and takes it again
    r = h.ask("door-close", port=ports[1])
    L.check("door-close of one port answers ok", r and r.get("ok") is True, r)
    cfg(owner=9999)
    c = raw_client(ports[1])
    data, done = read_eof(c)
    L.check("a closed door closes a new connection with no byte", data == b"" and done, (data, done))
    c.close()
    cfg(owner=1000)
    r = h.ask("door-open", port=ports[1])
    L.check("the closed port can be taken again", r and r.get("ok") is True, r)
    r = h.ask("door-close", port=0)
    L.check("door-close port 0 answers ok", r and r.get("ok") is True, r)
    r = h.ask("door-open", port=extra)
    L.check("after closing all doors a new door opens", r and r.get("ok") is True, r)
    h.ask("door-close", port=0)

    # an open door whose browser is no longer Chrome closes on the next door-open
    p2 = L.free_port()
    cfg(browser=1000)
    r = h.ask("door-open", port=p2)
    L.check("door opens while Chrome is standard", r and r.get("ok") is True, r)
    cfg(browser=-1)
    r = h.ask("door-open", port=p2)
    L.check("pressing an open door when Chrome is no longer standard answers browser and closes it",
            r and r.get("error") == "browser", r)

    # repeat id
    cfg()
    rid = "d" * 16
    h.messages.clear()
    port = L.free_port()
    h.send({"id": rid, "do": "door-open", "port": port})
    h.send({"id": rid, "do": "door-open", "port": port})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 6)
    got = sorted(m.get("ok") is True for m in h.messages if m.get("re") == rid)
    L.check("a repeated door-open id is answered ok once and repeat the second time",
            len(got) == 2 and got.count(True) == 1, [m for m in h.messages if m.get("re") == rid])
    # phone silence: under 75 s the listener stays; after 75 s it closes, and a new press opens it again
    cfg()
    p3 = L.free_port()
    r = h.ask("door-open", port=p3)
    L.check("a door is open before the silence test", r and r.get("ok") is True, r)
    h.paused = True
    try:
        time.sleep(2)
        c = raw_client(p3)
        c.close()
        L.check("within 75 s of silence the phone keeps the door listener open", True)
        time.sleep(81)
        try:
            c = raw_client(p3)
            data, done = read_eof(c)
            c.close()
            kept = not (data == b"" and done)
        except OSError:
            data, done, kept = b"", True, False
        L.check("break: after 75 s of silence a connection through the door gets no byte and closes",
                not kept, (data, done))
    finally:
        h.paused = False
    L.check("the phone log says the computer was silent",
            "kit: nothing from the computer for 75 s: ending the log and putting the look back" in h.log(),
            h.log()[-400:])
    r = h.ask("door-open", port=p3)
    c = raw_client(p3) if r and r.get("ok") is True else None
    if c is not None:
        c.close()
    L.check("a new press after 75 s of silence opens the door again", r and r.get("ok") is True and c is not None, r)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
