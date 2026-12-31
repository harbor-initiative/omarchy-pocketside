# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's certificate: the right one gets in, a stranger's and none are refused, and the warning about a
stranger comes at most once in an hour."""
import socket
import ssl
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(patch={"link.WRONG_CERT_WARNING": 4}).start()     # the warning stands for 4 s here
try:
    p = L.Peer(box).dial()
    s = box.wait_state(lambda s: s["phone"]["bridge"], 8)
    L.check("the right certificate: the helper is connected", bool(s))
    s = box.wait_state(lambda s: s["phone"]["name"] == "Example phone", 8)     # the greeting comes after the connection
    L.check("the greeting gives the phone's name", bool(s) and s["phone"]["name"] == "Example phone", s and s["phone"]["name"])
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    stranger = Path(box.dir / "stranger.crt")
    try:
        q = L.Peer(box, cert=stranger, key=box.dir / "stranger.key").dial()
        q.closed.wait(5)
    except (OSError, ssl.SSLError):
        pass
    s = box.wait_state(lambda s: (s["phone"]["reason"] or {}).get("code") == "wrong_cert", 8)
    L.check("a stranger's certificate: refused, and the state says so", bool(s))
    L.check("a stranger's certificate: the log names the refusal", "refused a connection: wrong_certificate"
            in box.log())
    L.check("a stranger's certificate: no helper", bool(s) and not s["phone"]["bridge"])

    L.until(5, lambda: (box.state() or {}).get("phone", {}).get("reason", {}).get("code") != "wrong_cert")
    try:
        q = L.Peer(box, cert=stranger, key=box.dir / "stranger.key").dial()
        q.closed.wait(5)
    except (OSError, ssl.SSLError):
        pass
    time.sleep(1)                     # the refusal is recorded a moment after the client sees it close
    reason = (box.state() or {}).get("phone", {}).get("reason") or {}     # a warning would still stand: 4 s
    L.check("a second stranger within the hour: the warning does not come back", reason.get("code") != "wrong_cert",
            reason.get("code"))

    raw = socket.create_connection(("127.0.0.1", box.port), 3)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    ctx.load_verify_locations(box.config / "link" / "computer.crt")
    try:
        with ctx.wrap_socket(raw, server_hostname=None) as tls:
            tls.sendall(b'{"v":1,"proto":1,"who":"bridge","stream":"control"}\n')
            tls.settimeout(3)
            tls.recv(10)
    except (OSError, ssl.SSLError):
        pass
    L.until(3, lambda: "no_certificate" in box.log())
    L.check("no certificate: refused with its own words", "refused a connection: no_certificate" in box.log())
    L.check("no certificate: no helper", not (box.state() or {}).get("phone", {}).get("bridge"))
finally:
    box.close()
L.finish()
