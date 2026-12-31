# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone program on a real phone. A journal on this computer lets a run that stops at any point put the phone back.

    python3 -I tests/phone/bridge_live.py SERIAL PORT            the checks and the steps; changes nothing
    python3 -I tests/phone/bridge_live.py SERIAL PORT --go       run them (--dex FILE: use this bridge.dex, no build)
    python3 -I tests/phone/bridge_live.py SERIAL --restore       put back what the journal names, and nothing else

PORT is a free port on this computer; the phone reaches it through adb reverse. The phone's files are in one folder,
/data/local/tmp/pocketside/live-test. This computer keeps its journal and work files in ~/.cache/pocketside-live.
Nothing is written to Downloads or to an app's data, no PIN is set or removed, and the clipboard text is made up here.
The person does one thing: lock the phone and unlock it, about 1 minute.
"""
import argparse
import fcntl
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

OWN = Path.home() / ".cache" / "pocketside-live"
JOURNAL = OWN / "journal.json"
WORK = OWN / "work"
os.environ["PK_SCRATCH"] = str(WORK)              # the link's own files go in this folder too
TEST_DIR = "/data/local/tmp/pocketside/live-test"
PACKAGE = "io.github.harbor_initiative.pocketside"
TEST_NAME = "Example phone; it's a test"
HOT_TENTHS = 380                                  # 38.0 degrees, as dumpsys battery counts
LINK_WAIT = float(os.environ.get("PK_LIVE_LINK_WAIT", "20"))    # seconds for the first link; the tests shorten it
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent), str(HERE.parent / "_java")]
import hub  # noqa: E402
import javalib as J  # noqa: E402

FAILED = []


class Stop(Exception):
    """A signal asked for the end: the run puts the phone back."""


def say(text):
    print(text, flush=True)


def check(name, ok):
    """Prints the name of a check that failed, and nothing else: an answer of the phone is never printed."""
    if not ok:
        FAILED.append(name)
        print(f"  FAILED: {name}", flush=True)
    return bool(ok)


def alert_mode(text):
    m = re.search(r"SYSTEM_ALERT_WINDOW: (\w+)", text or "")
    return m.group(1) if m else None


def tenths(text):
    m = re.search(r"temperature:\s*(-?\d+)", text or "")
    return int(m.group(1)) if m else None


def secure_of_phone(text):
    m = re.search(r"mSecure=(true|false)", text or "")
    return None if m is None else m.group(1) == "true"


def secure_from_lock_settings(text):
    """Android 17 no longer prints mSecure in dumpsys window policy; the lock settings state names the credential."""
    m = re.search(r"CredentialType:\s*(\w+)", text or "")
    if m is None:
        return None
    return m.group(1).lower() not in ("none", "")


def wait_until(pred, limit):
    end = time.time() + limit
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.2)
    return False


class Phone:
    """adb for one serial: the only way this script talks to the phone."""

    def __init__(self, serial):
        self.serial = serial

    def adb(self, *args, check_rc=True, timeout=120):
        p = subprocess.run(["adb", "-s", self.serial, *args], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=timeout)
        if check_rc and p.returncode != 0:
            raise RuntimeError(f"adb {args[0]} failed")
        return p.stdout

    def raw(self, command, check_rc=True):
        """A command for the phone's shell, written by this script with its own constant paths and checked numbers."""
        return self.adb("shell", command, check_rc=check_rc)

    def sh(self, *words, check_rc=True):
        """A command whose words may hold anything (a name, a sentence): each word is quoted for the phone's shell."""
        return self.raw(shlex.join(words), check_rc=check_rc)


def snapshot(phone, port):
    """What the phone is before the first change. The journal holds this and nothing else for the restore."""
    name = phone.sh("settings", "get", "global", "device_name", check_rc=False).strip()
    alert = alert_mode(phone.sh("cmd", "appops", "get", PACKAGE, "SYSTEM_ALERT_WINDOW", check_rc=False))
    folder = bool(phone.raw(f"ls -d {TEST_DIR} 2>/dev/null; true", check_rc=False).strip())
    forward = bool(re.search(rf"tcp:{port}\b", phone.adb("reverse", "--list", check_rc=False)))
    return {"serial": phone.serial, "port": port,
            "was": {"device_name": None if name in ("", "null") else name, "alert": alert,
                    "folder": folder, "forward": forward},
            "will": ["test folder", "device name", "port forward", "program", "alert permission (its window)"],
            "done": []}


def installed_port():
    """The port the installed Pocketside uses, from its settings; default 47561."""
    paths = []
    if os.environ.get("XDG_CONFIG_HOME"):
        paths.append(Path(os.environ["XDG_CONFIG_HOME"]) / "pocketside" / "settings.json")
    paths.append(Path.home() / ".config" / "pocketside" / "settings.json")
    for p in paths:
        try:
            v = json.loads(p.read_text()).get("port")
            if type(v) is int and 1024 <= v <= 65535:
                return v
        except (OSError, ValueError, AttributeError):
            pass
    return 47561


def bridge_process(phone, folder):
    pid = phone.raw(f"cat {folder}/pid 2>/dev/null; true", check_rc=False).strip()
    if not pid.isdigit():
        return False
    return "alive" in phone.raw(f"kill -0 {pid} 2>/dev/null && echo alive; true", check_rc=False)


def write_journal(j):
    OWN.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = OWN / "journal.tmp"
    with open(tmp, "w") as f:
        json.dump(j, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, JOURNAL)


def refusals(phone, port):
    """Names of what stops a start. Nothing here changes the phone or this computer."""
    bad = []
    if port == installed_port():
        bad.append("the port is the installed Pocketside's port")
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
    except OSError:
        bad.append("the port is in use on this computer")
    if re.search(rf"tcp:{port}\b", phone.adb("reverse", "--list", check_rc=False)):
        bad.append("the port already has an adb reverse rule")
    t = tenths(phone.raw("dumpsys battery", check_rc=False))
    if t is None:
        bad.append("the phone's temperature could not be read")
    elif t >= HOT_TENTHS:
        bad.append("the phone is 38 degrees or hotter: let it cool first")
    if bridge_process(phone, TEST_DIR):
        bad.append("a program of this test is running on the phone")
    elif phone.raw(f"ls -d {TEST_DIR} 2>/dev/null; true", check_rc=False).strip():
        bad.append("the test folder is on the phone already: run --restore first")
    if bridge_process(phone, "/data/local/tmp/pocketside"):
        bad.append("a program of the installed Pocketside is running on the phone")
    if alert_mode(phone.sh("cmd", "appops", "get", PACKAGE, "SYSTEM_ALERT_WINDOW", check_rc=False)) not in (None, "default"):
        bad.append("the alert permission of the installed app is not default: it is not changed here")
    return bad


def put_back(phone, j):
    """Each step on its own: a step that fails is named at the end, and the others still run. Returns True when every
    step and every check against the journal holds; the journal goes only then."""
    was, port, failed = j["was"], j["port"], []

    def step(name, fn):
        try:
            fn()
        except Exception:
            failed.append(name)

    def stop_helpers():
        # the helper shell of open-window carries this fixed command; never this shell itself
        phone.raw("for p in /proc/[0-9]*; do [ \"$p\" = /proc/$$ ] && continue; "
                  "c=$(tr '\\0' ' ' < $p/cmdline 2>/dev/null); "
                  "case \"$c\" in *'SYSTEM_ALERT_WINDOW default'*) "
                  "kill -9 ${p#/proc/} 2>/dev/null;; esac; done; true", check_rc=False)

    def stop_program():
        stop_helpers()
        pid = phone.raw(f"cat {TEST_DIR}/pid 2>/dev/null; true", check_rc=False).strip()
        if pid.isdigit():
            phone.raw(f"kill {pid} 2>/dev/null; true", check_rc=False)
            for _ in range(50):
                if "alive" not in phone.raw(f"kill -0 {pid} 2>/dev/null && echo alive; true", check_rc=False):
                    break
                time.sleep(0.1)
            else:
                phone.raw(f"kill -9 {pid} 2>/dev/null; true", check_rc=False)
                for _ in range(50):
                    if "alive" not in phone.raw(f"kill -0 {pid} 2>/dev/null && echo alive; true", check_rc=False):
                        break
                    time.sleep(0.1)

    def forward():
        if not was["forward"]:
            phone.adb("reverse", "--remove", f"tcp:{port}", check_rc=False)

    def alert():
        if was["alert"] is not None:
            phone.sh("cmd", "appops", "set", PACKAGE, "SYSTEM_ALERT_WINDOW", was["alert"])

    def device_name():
        if was["device_name"] is None:
            phone.sh("settings", "delete", "global", "device_name")
        else:
            phone.sh("settings", "put", "global", "device_name", was["device_name"])

    def folder():
        if not was["folder"]:
            phone.raw(f"rm -rf {TEST_DIR}")

    step("the program", stop_program)
    step("the port forward", forward)
    step("the alert permission", alert)
    step("the device name", device_name)
    step("the test folder", folder)

    try:
        now = phone.sh("settings", "get", "global", "device_name", check_rc=False).strip()
        alert_now = alert_mode(phone.sh("cmd", "appops", "get", PACKAGE, "SYSTEM_ALERT_WINDOW", check_rc=False))
        exists = bool(phone.raw(f"ls -d {TEST_DIR} 2>/dev/null; true", check_rc=False).strip())
        forward = bool(re.search(rf"tcp:{port}\b", phone.adb("reverse", "--list", check_rc=False)))
        checks = [("the device name matches the start", now == (was["device_name"] or "null")),
                  ("the test folder matches the start", exists == bool(was["folder"])),
                  ("the port forward matches the start", forward == bool(was["forward"]))]
        if was["alert"] is not None:
            checks.append(("the alert permission matches the start", alert_now == was["alert"]))
        for name, ok in checks:
            if not ok:
                failed.append(name)
    except Exception:
        failed.append("the check against the journal")
    if failed:
        for name in failed:
            print(f"  NOT PUT BACK: {name}", flush=True)
        print("The journal is kept: run --restore again after the phone is reachable.", flush=True)
        return False
    JOURNAL.unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    say("Put back: every item is as it was at the start. The journal is removed.")
    return True


def arm():
    def handler(signum, _frame):
        raise Stop(signal.Signals(signum).name)
    for s in SIGNALS:
        signal.signal(s, handler)


def disarm():
    """Once the restore starts, a signal is ignored: a second Ctrl+C does not stop a restore half way."""
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


class LiveHub(hub.Hub):
    """The computer's end of the link, with the program run on the phone."""

    def __init__(self, phone, port, dex):
        super().__init__()
        self.dev, self.port = phone, port
        self.bridge.mkdir(exist_ok=True)
        self._certificates()
        self.push(f"{TEST_DIR}/bridge.dex", dex)
        cert = self.dev.raw(f"POCKETSIDE_DIR={TEST_DIR} CLASSPATH={TEST_DIR}/bridge.dex "
                            "app_process /system/bin Bridge keys", check_rc=False)
        if "BEGIN CERTIFICATE" not in cert:
            raise RuntimeError("the program on the phone made no keys")
        self.bridge_cert = cert
        self._listen_on(port)

    def _listen_on(self, port):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.num_tickets = 0
        ctx.load_cert_chain(self.bridge / "computer.crt", self.bridge / "computer.key")
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(cadata=self.bridge_cert)
        self.ctx = ctx
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", port))
        self.listener.listen(8)
        self.port = port
        threading.Thread(target=self._serve, daemon=True).start()

    def push(self, remote, path):
        self.dev.adb("push", str(path), remote)

    def start(self):
        config = self.bridge / "config"
        config.write_text(f"host=127.0.0.1\nport={self.port}\nlost=60\nbuild=live\n")
        self.push(f"{TEST_DIR}/config", config)
        self.push(f"{TEST_DIR}/computer.crt", self.bridge / "computer.crt")
        self.dev.raw(f"cd {TEST_DIR}; POCKETSIDE_DIR={TEST_DIR} CLASSPATH={TEST_DIR}/bridge.dex "
                     "setsid app_process -Xmx32m / --nice-name=pocketside-bridge Bridge run </dev/null >/dev/null 2>&1 &",
                     check_rc=False)


def build_dex():
    """The bridge.dex of this checkout, from phone/build.sh, under the heavy lock: one Java program at a time."""
    WORK.mkdir(parents=True, exist_ok=True)
    with open("/tmp/pk-heavy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        out = WORK / "build"
        subprocess.run(["bash", str(J.REPO / "phone" / "build.sh"), "--out", str(out)], check=True,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900)
        archive = next(out.glob("pocketside-phone-*.zip"))
        dex = WORK / "bridge.dex"
        dex.write_bytes(zipfile.ZipFile(archive).read("bridge.dex"))
        return dex


def steps(hub_, phone):
    if not check("the program on the phone makes its first link", wait_until(lambda: hub_.links >= 1, LINK_WAIT)):
        return
    say("Step 1 of 3: the phone's answer to hello, no action needed.")
    r = hub_.ask("hello", limit=20) or {}
    check("hello answers", isinstance(r, dict) and "error" not in r)
    disp = phone.raw("dumpsys display", check_rc=False)
    radii = [int(x) for x in re.findall(r"RoundedCorner\{[^}]*\bradius=(\d+)", disp)]
    corner = max(radii) if radii and max(radii) > 0 else None
    check("hello: corner matches the phone's rounded corners, null when there are none", r.get("corner") == corner)
    check("hello: sdk is 34 to 37", isinstance(r.get("sdk"), int) and 34 <= r["sdk"] <= 37)
    check("hello: the name is the test's name", r.get("name") == TEST_NAME)
    check("hello: battery is null or 0 to 100",
          r.get("battery") is None or (isinstance(r.get("battery"), int) and 0 <= r["battery"] <= 100))

    say("Step 2 of 3: the program opens and then closes its alert window, no action needed.")
    check("open-window answers ok", (hub_.ask("open-window", limit=20) or {}).get("ok") is True)
    check("with the window open the alert permission is allow",
          alert_mode(phone.sh("cmd", "appops", "get", PACKAGE, "SYSTEM_ALERT_WINDOW", check_rc=False)) == "allow")
    check("close-window answers ok", (hub_.ask("close-window", limit=20) or {}).get("ok") is True)
    check("after the close the alert permission is default",
          alert_mode(phone.sh("cmd", "appops", "get", PACKAGE, "SYSTEM_ALERT_WINDOW", check_rc=False)) == "default")

    def locks(**want):
        return len([m for m in hub_.messages if m.get("type") == "lock"
                    and all(m.get(k) == v for k, v in want.items())])

    say("Step 3 of 3: lock the phone with the power button, then unlock it; about 1 minute, 40 s at most each time.")
    n = locks(locked=True)
    check("a lock line with locked true comes after the lock", wait_until(lambda: locks(locked=True) > n, 40))
    n = locks(locked=False)
    check("a lock line with locked false comes after the unlock", wait_until(lambda: locks(locked=False) > n, 40))
    lines = [m for m in hub_.messages if m.get("type") == "lock"]
    own = secure_of_phone(phone.raw("dumpsys window policy", check_rc=False))
    if own is None:
        own = secure_from_lock_settings(phone.raw("dumpsys lock_settings", check_rc=False))
    check("the secure flag of the lock line is the phone's own answer",
          own is not None and bool(lines) and lines[-1].get("secure") is own)

    clip = f"Example clip {secrets.token_hex(4)}"
    check("the clipboard watch answers ok", (hub_.ask("clip", op="watch", on=True, limit=20) or {}).get("ok") is True)
    before_clip = sum(1 for m in hub_.messages if m.get("type") == "clip")
    phone.sh("cmd", "clipboard", "set-primary-clip", clip)
    check("a clip line comes after the made-up text was put on the phone",
          wait_until(lambda: sum(1 for m in hub_.messages if m.get("type") == "clip") > before_clip, 30))
    rid, sock = hub_.stream("clip", op="read", limit=20)
    got = hub_.drain(sock) if sock else b""
    if sock:
        sock.close()
    answer = hub_.answer(rid)
    _, _, text = got.partition(b"\n")
    check("the clipboard read returns the made-up text",
          answer and answer.get("ok") is True and text.decode("utf-8", "replace") == clip)
    hub_.ask("clip", op="watch", on=False, limit=20)


def changes(phone, port, dex, j):
    def done(name):
        j["done"].append(name)
        write_journal(j)

    if not j["was"]["folder"]:
        phone.raw(f"mkdir -p {TEST_DIR}")
    done("test folder")
    phone.sh("settings", "put", "global", "device_name", TEST_NAME)
    done("device name")
    if not j["was"]["forward"]:
        phone.adb("reverse", f"tcp:{port}", f"tcp:{port}")
    done("port forward")
    hub_ = LiveHub(phone, port, dex)
    hub_.start()
    wait_until(lambda: phone.raw(f"cat {TEST_DIR}/pid 2>/dev/null; true", check_rc=False).strip().isdigit(), 3)
    done("program")
    steps(hub_, phone)
    return hub_


def run(serial, port, dex):
    phone = Phone(serial)
    arm()
    j = hub_ = None
    stopped = False
    try:
        dex = dex or build_dex()
        j = snapshot(phone, port)
        write_journal(j)                          # the journal is on this computer before the first change
        hub_ = changes(phone, port, dex, j)
    except Stop as e:
        stopped = True
        say(f"Stopped ({e}): putting the phone back.")
    except Exception as e:
        check(f"the run ({type(e).__name__})", False)
    finally:
        disarm()
        if hub_ is not None:
            try:
                hub_.close()
            except Exception:
                pass
        restored = put_back(phone, j) if j is not None else True
    return 0 if restored and not FAILED and not stopped else 1


def read_journal():
    try:
        j = json.loads(JOURNAL.read_text())
        return j if isinstance(j, dict) and isinstance(j.get("was"), dict) else None
    except (OSError, ValueError):
        return None


def restore_only(serial):
    if not JOURNAL.exists():
        say("No journal: nothing to put back.")
        return 0
    j = read_journal()
    if j is None:
        say("The journal here cannot be read: it is not put back; look at it and remove it by hand.")
        return 1
    if j.get("serial") != serial:
        say("The journal is for another phone: it is not put back from this command.")
        return 2
    disarm()
    return 0 if put_back(Phone(serial), j) else 1


PLAN = ("make the test folder, set the device name, add the port forward, start the program, then check hello, the "
        "alert window, one lock and unlock (the person's part), the secure flag and a made-up clipboard line")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("serial")
    ap.add_argument("port", nargs="?", type=int)
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--dex", type=Path)
    a = ap.parse_args(argv)
    if a.restore:
        return restore_only(a.serial)
    if a.port is None:
        ap.error("PORT is needed")
    bad = refusals(Phone(a.serial), a.port)
    if not a.go:
        for name in bad:
            print(f"Would refuse: {name}")
        say(f"Nothing was changed. The run would: {PLAN}. Add --go to run it.")
        return 0 if not bad else 2
    if JOURNAL.exists():
        say("A journal from an earlier run is here: putting it back first.")
        j = read_journal()
        if j is None:
            say("The journal here cannot be read: nothing is changed; look at it and remove it by hand.")
            return 1
        if not put_back(Phone(j.get("serial", a.serial)), j):
            return 1
        bad = refusals(Phone(a.serial), a.port)
    for name in bad:
        print(f"Refused: {name}")
    return 2 if bad else run(a.serial, a.port, a.dex)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
