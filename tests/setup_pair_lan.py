# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""LAN setup QR enrollment: host id, one-time pair.json hash/expiry, URI and in-process terminal QR fields, phone
certificate pinning, TAKE_OVER on replacement, timeout cleanup, and no token in argv, logs or adb calls."""
import hashlib
import json
import os
import queue
import re
import signal
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402
import _stand_setup as SS  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "setup"))
import qr  # noqa: E402

LAN_IP = "192.168.50.2"
LAN_LINE = f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0"
SETTINGS = ".config/pocketside/settings.json"
URI_RE = re.compile(r"pocketside://pair\S+")


def prepare(box):
    box.fresh()
    box.bin.joinpath("ip").write_text("#!/bin/sh\nprintf '%s\\n' '" + LAN_LINE + "'\n")
    box.bin.joinpath("ip").chmod(0o755)
    marker = box.root / "qrencode-called.txt"
    trap = box.bin / "qrencode"
    trap.write_text(f"#!/bin/sh\nprintf 'called\\n' > {marker}\nprintf 'QR-EXTERNAL\\n'\n")
    trap.chmod(0o755)
    box.phone_set(pairing=[{"address": "192.0.2.10:37003"}], tailscale_on=False, tailscale_app=False)
    box.computer(tailscale="Stopped")
    (box.home / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
    (box.home / SETTINGS).write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
    return marker


def wait_qr():
    """A collect stop predicate: wait until the full in-process QR after the pairing URI has been printed."""
    state = {"expect": None, "seen": 0}

    def stop(line):
        if state["expect"] is None:
            found = URI_RE.search(line)
            if found is not None:
                state["expect"] = qr.ansi(qr.encode(found.group(0), "M")).splitlines()
            return False
        state["seen"] += 1
        return state["seen"] >= len(state["expect"])

    return stop


def strip_ansi(text):
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


RUNNER = (
    "import os, sys; "
    "sys.path[0:0] = [os.environ['PK_SERVICE'], os.environ['PK_SETUP']]; "
    "import pair; pair.PAGE_WAIT = float(os.environ.get('PK_TEST_PAGE_WAIT', pair.PAGE_WAIT)); "
    "pair.PAGE_LOOK = float(os.environ.get('PK_TEST_PAGE_LOOK', pair.PAGE_LOOK)); "
    "import setup; setup.PAIR_WAIT = float(os.environ.get('PK_TEST_PAIR_WAIT', setup.PAIR_WAIT)); "
    "code = setup.run(); print('code=' + (code or ''), flush=True); "
    "sys.exit(130 if code == 'interrupted' else (1 if code else 0))"
)


def spawn(box, stdin_text="", step="", pair_wait=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PK_TEST_PAGE_WAIT="3",
               PK_TEST_PAGE_LOOK="0.3", PK_SERVICE=str(box.src / "service"), PK_SETUP=str(box.src / "setup"))
    if pair_wait is not None:
        env["PK_TEST_PAIR_WAIT"] = str(pair_wait)
    code = RUNNER if not step else RUNNER.replace("setup.run()", f"setup.run(step={step!r})")
    proc = subprocess.Popen([sys.executable, "-u", "-I", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
    lines = queue.Queue()

    def reader():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    proc.stdin.write(stdin_text)
    proc.stdin.flush()
    proc.stdin.close()
    return proc, lines


def collect(lines, stop=None, timeout=30):
    got, end = [], time.monotonic() + timeout
    while True:
        left = end - time.monotonic()
        if left <= 0:
            raise TimeoutError("".join(got))
        try:
            line = lines.get(timeout=left)
        except queue.Empty:
            raise TimeoutError("".join(got)) from None
        if line is None:
            return got, True
        got.append(line)
        if stop is not None and stop(line):
            return got, False


def phone_cert(box):
    folder = box.root / "phone-cert"
    folder.mkdir(exist_ok=True)
    cert, _ = S.make_cert(folder, "phone")
    return cert


def pin_phone(box, cert, publish=True, replace=False):
    """Act as the service's successful enrollment: pin app.crt atomically 0600, remove pair.json, drop the old
    bridge pin on replacement, then publish the app connection."""
    link = box.home / ".config/pocketside/link"
    tmp = link / ".app.crt.tmp"
    tmp.write_text(cert.read_text())
    os.chmod(tmp, 0o600)
    os.replace(tmp, link / "app.crt")
    (link / "pair-phone.crt").unlink(missing_ok=True)
    (link / "pair.json").unlink(missing_ok=True)
    if replace:
        (link / "bridge.crt").unlink(missing_ok=True)
    if publish:
        box.phone_set(app_up=True)
        SS.publish(SS.base.load())


box = B.SetupBox()
src = box.src

# 1. Full LAN setup with QR enrollment: URI fields, host id, pair.json hash, in-process QR, app.crt and cleanup.
qr_trap = prepare(box)
proc, lines = spawn(box, "123456\n\n\n")
got, closed = collect(lines, wait_qr())
out = "".join(got)
uri_match = URI_RE.search(out)
S.check("LAN setup prints the pairing URI while waiting", not closed and uri_match is not None, out[-500:])
uri = uri_match.group(0) if uri_match else ""
u = urllib.parse.urlparse(uri)
q = urllib.parse.parse_qs(u.query)
link_dir = box.home / ".config/pocketside/link"
host_id = q.get("id", [""])[0]
computer_der = ssl.PEM_cert_to_DER_cert((link_dir / "computer.crt").read_text())
settings_now = json.loads((box.home / SETTINGS).read_text())
port = settings_now["port"]
S.check("URI has the contract scheme, version and all fields",
        u.scheme == "pocketside" and u.netloc == "pair" and u.path == "" and q.get("v") == ["1"]
        and re.fullmatch(r"[0-9a-f]{16}", host_id) is not None
        and re.fullmatch(r"[0-9a-f]{64}", q.get("fp", [""])[0]) is not None
        and q.get("ep") == [f"{LAN_IP}:{port}"]
        and re.fullmatch(r"[0-9a-f]{32}", q.get("token", [""])[0]) is not None
        and q.get("exp", [""])[0].isdigit(), uri)
token = q.get("token", [""])[0]
exp = int(q.get("exp", ["0"])[0])
S.check("URI fingerprint and expiry are the host certificate DER hash and about 600 s ahead",
        q.get("fp") == [hashlib.sha256(computer_der).hexdigest()] and 580 <= exp - int(time.time()) <= 620,
        (q.get("fp"), exp - int(time.time())))
host_file = link_dir / "host.id"
S.check("host.id is 16 lowercase hex in a private 0600 file and matches the URI",
        host_file.is_file() and (host_file.stat().st_mode & 0o777) == 0o600
        and host_file.read_text().strip() == host_id, host_file.read_text() if host_file.exists() else "missing")
pair_file = link_dir / "pair.json"
pair = json.loads(pair_file.read_text()) if pair_file.exists() else {}
S.check("pair.json is 0600 and stores only the token hash, expiry and replace false",
        pair_file.exists() and (pair_file.stat().st_mode & 0o777) == 0o600
        and pair == {"hash": hashlib.sha256(token.encode()).hexdigest(), "exp": exp, "replace": False},
        pair)
expected_qr = qr.ansi(qr.encode(uri, "M"))
S.check("the terminal QR is rendered in-process for the pairing URI, without calling qrencode",
        expected_qr in out and "QR-EXTERNAL" not in out and not qr_trap.exists(),
        (qr_trap.read_text() if qr_trap.exists() else out[-700:]))
S.check("the terminal QR has the expected half-block shape and does not contain the raw URI text",
        len(strip_ansi(expected_qr).splitlines()) == (len(qr.encode(uri, "M")) + 1) // 2
        and uri not in expected_qr and token not in expected_qr)

cert = phone_cert(box)
pin_phone(box, cert)
rest, closed = collect(lines, timeout=30)
out += "".join(rest)
rc = proc.wait(timeout=30)
S.check("LAN setup finishes after the phone certificate appears",
        rc == 0 and closed and "code=" in out and "Pocketside is ready" in out, out[-600:])
app = link_dir / "app.crt"
S.check("the phone certificate is pinned atomically as app.crt 0600",
        app.exists() and (app.stat().st_mode & 0o777) == 0o600
        and ssl.PEM_cert_to_DER_cert(app.read_text()) == ssl.PEM_cert_to_DER_cert(cert.read_text()))
S.check("pair-phone.crt and pair.json are removed after placing app.crt",
        not (link_dir / "pair-phone.crt").exists() and not pair_file.exists())
placed_file = box.home / ".local/state/pocketside/placed.json"
placed_text = placed_file.read_text() if placed_file.exists() else ""
S.check("setup records the service-written app.crt in placed.json",
        '"what": "~/.config/pocketside/link/app.crt"' in placed_text
        and '"kind": "file"' in placed_text and '"had": true' in placed_text, placed_text[-400:])
events = box.home / ".local" / "state" / "pocketside" / "events.log"
log_text = events.read_text() if events.exists() else ""
calls = box.stand / "calls.log"
calls_text = calls.read_text() if calls.exists() else ""
S.check("pairing issue is logged with a fixed form and no token, URI, address or certificate in logs or adb calls",
        "pairing token issued" in log_text and token not in log_text and LAN_IP not in log_text
        and uri not in log_text and token not in calls_text and "pairing" not in calls_text,
        (log_text[-300:], calls_text[-200:]))

# 2. Replacement: an existing app.crt asks TAKE_OVER; refusal changes nothing, yes writes replace=true and updates pin.
old_pin = app.read_bytes()
proc, lines = spawn(box, "n\n")
rest, _ = collect(lines, timeout=30)
out = "".join(rest)
rc = proc.wait(timeout=30)
S.check("with an existing pin, setup asks TAKE_OVER and 'n' refuses with the plain sentence",
        rc != 0 and "set up for another computer. Type y" in out and "is set up for another computer" in out
        and app.read_bytes() == old_pin and not pair_file.exists(),
        (rc, out[-500:]))
S.check("refusing replacement shows no QR and leaves no token", URI_RE.search(out) is None and not host_file.is_symlink())

box.phone_set(app_up=False)
proc, lines = spawn(box, "y\n")
got, closed = collect(lines, wait_qr())
out = "".join(got)
m = URI_RE.search(out)
uri2 = m.group(0) if m else ""
q2 = urllib.parse.parse_qs(urllib.parse.urlparse(uri2).query)
pair_now = json.loads(pair_file.read_text()) if pair_file.exists() else {}
S.check("'y' writes replace=true with a fresh token and hash",
        pair_now.get("replace") is True and pair_now.get("hash") == hashlib.sha256(q2.get("token", [""])[0].encode()).hexdigest()
        and q2.get("id") == [host_id], (pair_now, uri2))
cert2 = phone_cert(box)
pin_phone(box, cert2, replace=True)
rest, closed = collect(lines, timeout=30)
out += "".join(rest)
rc = proc.wait(timeout=30)
S.check("replacement completes and pins the new phone certificate",
        rc == 0 and ssl.PEM_cert_to_DER_cert(app.read_text()) == ssl.PEM_cert_to_DER_cert(cert2.read_text())
        and not pair_file.exists(), out[-400:])
S.check("replacement re-establishes bridge.crt for the new phone pin",
        (link_dir / "bridge.crt").exists() and (link_dir / "bridge.crt").stat().st_mode & 0o777 == 0o600,
        (link_dir / "bridge.crt").exists())

# 3. Timeout: no phone scans; setup stops with a plain sentence, clears pair.json and logs expiry.
qr_trap = prepare(box)
proc, lines = spawn(box, "123456\n\n\n", pair_wait=1)
rest, closed = collect(lines, timeout=30)
out = "".join(rest)
rc = proc.wait(timeout=30)
events = box.home / ".local" / "state" / "pocketside" / "events.log"
log_text = events.read_text() if events.exists() else ""
S.check("timeout says the pairing code ran out and ends the run",
        rc != 0 and "pairing code ran out before your phone paired" in out, (rc, out[-500:]))
S.check("timeout removes pair.json and writes no app.crt",
        not (box.home / ".config/pocketside/link/pair.json").exists()
        and not (box.home / ".config/pocketside/link/app.crt").exists())
m = URI_RE.search(out)
token3 = urllib.parse.parse_qs(urllib.parse.urlparse(m.group(0)).query).get("token", [""])[0] if m else ""
S.check("timeout logs the fixed expiry form without the token",
        "pairing token expired" in log_text and token3 not in log_text, log_text[-300:])

# 4. Cancellation: SIGTERM during the wait stops setup, clears pair.json and says what is done stays.
qr_trap = prepare(box)
proc, lines = spawn(box, "123456\n\n\n", pair_wait=60)
got, closed = collect(lines, wait_qr())
out = "".join(got)
m = URI_RE.search(out)
token4 = urllib.parse.parse_qs(urllib.parse.urlparse(m.group(0)).query).get("token", [""])[0] if m else ""
proc.send_signal(signal.SIGTERM)
rest, closed = collect(lines, timeout=30)
out += "".join(rest)
rest_text = "".join(rest)
rc = proc.wait(timeout=30)
events = box.home / ".local" / "state" / "pocketside" / "events.log"
log_text = events.read_text() if events.exists() else ""
S.check("SIGTERM during the LAN wait stops setup with the interrupted sentence and code 130",
        rc == 130 and "Setup stopped. What is done stays" in out and "code=interrupted" in out, (rc, out[-400:]))
S.check("cancellation removes pair.json and leaves no app.crt",
        not (box.home / ".config/pocketside/link/pair.json").exists()
        and not (box.home / ".config/pocketside/link/app.crt").exists())
S.check("cancellation puts no token or URI in the interrupted tail or the event log",
        token4 not in rest_text and "pocketside://" not in rest_text
        and token4 not in log_text and "pocketside://" not in log_text, (token4, rest_text[-300:], log_text[-300:]))

box.cleanup()
S.finish()
