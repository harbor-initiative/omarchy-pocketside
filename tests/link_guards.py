# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The link's guards with their production numbers: 32 unproven connections in all, however many addresses hold
them; a silent helper is dropped after 3 misses; a refusal is logged once a minute; TLS 1.2 is refused."""
import socket
import ssl
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def unproven_in_all():
    box = L.Box(network="wifi", patch={"link.COMMAND_LIMIT": 20}).start()    # held connections outlast the loop that opens them
    held = []
    try:
        for i in range(2, 34):                     # 32 addresses of this computer, one connection each
            s = socket.socket()
            s.bind((f"127.0.0.{i}", 0))
            s.connect(("127.0.0.1", box.port))
            held.append(s)
        time.sleep(0.3)
        extra = socket.socket()
        extra.bind(("127.0.0.60", 0))
        extra.connect(("127.0.0.1", box.port))
        extra.settimeout(3)
        t0 = time.monotonic()
        try:
            got = extra.recv(10)
        except OSError:
            got = None
        waited = time.monotonic() - t0
        L.check("the 33rd unproven connection from another address is closed at once",
                got == b"" and waited < 1, (got, round(waited, 2)))
        extra.close()
    finally:
        for s in held:
            s.close()
        box.close()


def silent_helper_dropped():
    box = L.Box(network="wifi")
    box.patch.pop("link.MISSES", None)              # the number in the code, not the quick one the other tests use
    box.start()
    p = None
    try:
        p = L.Peer(box, silent=True).dial()
        L.check("the helper is connected", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))
        ok = L.until(20, lambda: "missed 3" in box.log())
        L.check("a silent helper is dropped after 3 misses", bool(ok) and "missed 4" not in box.log(), box.log()[-200:])
    finally:
        if p:
            p.close()
        box.close()


def refusals_once_a_minute():
    box = L.Box(network="wifi").start()
    try:
        for _ in range(5):
            p = L.Peer(box, first=b"this is not a first line\n").dial(reading=False)
            time.sleep(0.2)
            p.close()
        L.until(5, lambda: "refused a connection: bad_first_line" in box.log())
        n = box.log().count("refused a connection: bad_first_line")
        L.check("five refusals in a minute: the reason is logged once, not five times", n == 1, n)
    finally:
        box.close()


def tls_12_refused():
    box = L.Box(network="wifi").start()
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(box.config / "link" / "computer.crt")
        ctx.load_cert_chain(box.config / "link" / "bridge.crt", box.config / "link" / "bridge.key")
        raw = socket.create_connection(("127.0.0.1", box.port), 3)
        raw.settimeout(5)
        try:
            ctx.wrap_socket(raw, server_hostname=None)     # the handshake itself: it completes only if TLS 1.2 is taken
            shaken = True
        except (ssl.SSLError, OSError):
            shaken = False
        raw.close()
        L.check("a TLS 1.2 client is refused: the handshake does not succeed", shaken is False)
    finally:
        box.close()


unproven_in_all()
silent_helper_dropped()
refusals_once_a_minute()
tls_12_refused()
L.finish()
