#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stand-in for the phone's helper, for the update and uninstall tests. `launch` starts a process named
pocketside-bridge, as the phone's helper is named, and `dial` is what that process runs: it dials the computer's
service with the helper's own key and certificate (bridge.key, bridge.crt) and trusts only the computer's certificate
(computer.crt), all three in the phone's folder. It says its first line (protocol and version), answers hello and ping
as the phone does, and dials again whenever the connection ends, until it is stopped."""
import json
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANSWERS = {
    "hello": {"ok": True, "name": "Example phone", "model": "Example 1", "sdk": 35, "width": 1080, "height": 2340,
              "corner": None, "dialer": None, "can": ["screen"], "battery": 80, "charging": False, "net": "wifi",
              "sound": False},
    "ping": {"ok": True, "battery": 80, "charging": False, "net": "wifi", "sound": False},
}


def start(folder, port, version, proto):
    """Start a dialer as a process named pocketside-bridge; its pid and start time go to folder/pid and folder/started,
    as the phone's own start writes them, so the phone's check of the helper passes."""
    proc = subprocess.Popen(["pocketside-bridge", "-I", str(HERE / "_stand_helper.py"), "dial", str(folder), str(port),
                             str(version), str(proto)], executable=sys.executable, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    folder = Path(folder)
    (folder / "pid").write_text(str(proc.pid))
    for _ in range(50):
        try:
            (folder / "started").write_text(Path(f"/proc/{proc.pid}/stat").read_text().split()[21] + "\n")
            return proc.pid
        except (OSError, IndexError):
            time.sleep(0.02)
    raise SystemExit("the stand helper did not start")


def answer(m):
    verb = ANSWERS.get(m.get("do"))
    if verb is None:
        return {"re": m.get("id"), "ok": False, "error": "unknown_verb"}
    return {"re": m["id"], **verb}


def serve(tls):
    buf = b""
    while data := tls.recv(65536):
        buf += data
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            m = json.loads(line)
            if "id" in m:
                tls.sendall(json.dumps(answer(m)).encode() + b"\n")


def dial(folder, port, version, proto):
    folder = Path(folder)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(folder / "computer.crt")
    ctx.load_cert_chain(folder / "bridge.crt", folder / "bridge.key")
    first = json.dumps({"v": 1, "proto": proto, "version": version, "who": "bridge", "stream": "control",
                        "boot": "stand"}).encode() + b"\n"
    while True:
        try:
            tls = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), 3), server_hostname=None)
            tls.sendall(first)
            serve(tls)
        except (OSError, ssl.SSLError, ValueError):
            pass
        time.sleep(0.3)


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    if cmd == "launch":
        start(rest[0], int(rest[1]), rest[2], int(rest[3]))
    elif cmd == "dial":
        dial(rest[0], int(rest[1]), rest[2], int(rest[3]))
