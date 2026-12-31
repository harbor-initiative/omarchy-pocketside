# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Host QR enrollment protocol: a separate TLS 1.3 pairing context, one-time token hash, phone certificate pin,
wrong/expired token and bad-line replies, replace rules, replay rejection and normal pinned links kept unchanged."""
import base64
import hashlib
import json
import os
import shutil
import socket
import ssl
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

HOST_ID = "0123456789abcdef"
TOKEN = "a" * 32


def write_pair(box, token, exp=None, replace=False, mode=0o600):
    path = box.config / "link" / "pair.json"
    path.write_text(json.dumps({"hash": hashlib.sha256(token.encode()).hexdigest(),
                                "exp": int(time.time()) + 600 if exp is None else exp,
                                "replace": replace}) + "\n")
    os.chmod(path, mode)
    return path


def cert_b64(path):
    pem = Path(path).read_text()
    return base64.b64encode(ssl.PEM_cert_to_DER_cert(pem)).decode()


def dial(box, line=None, cert=None, key=None, timeout=6):
    """Connect to the service over TLS 1.3 and send the given line. Returns (tls_version, reply or None, ssl_error)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(box.config / "link" / "computer.crt")
    if cert:
        ctx.load_cert_chain(cert, key)
    raw = socket.create_connection(("127.0.0.1", box.port), 3)
    raw.settimeout(timeout)
    try:
        sock = ctx.wrap_socket(raw, server_hostname=None)
    except ssl.SSLError as e:
        raw.close()
        return None, None, e
    version = sock.version()
    try:
        if line is None:
            return version, None, None
        sock.sendall(line)
        data = b""
        while not data.endswith(b"\n"):
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
        return version, data.decode(errors="replace"), None
    except (OSError, ssl.SSLError) as e:
        return version, None, e
    finally:
        sock.close()


def make_phone(folder):
    L.make_key(folder, "phone")
    return folder / "phone.crt", folder / "phone.key"


def box_with_link(keys=False):
    box = L.Box(settings={"link": "lan"},
                patch={"common.lan_addresses": {"returns": ["127.0.0.1"]}}).start()
    if not keys:
        (box.config / "link" / "app.crt").unlink(missing_ok=True)
    (box.config / "link" / "host.id").write_text(HOST_ID + "\n")
    os.chmod(box.config / "link" / "host.id", 0o600)
    return box


# 1. Success with no client certificate; pin file, host id reply, token consumed, no secrets logged.
box = box_with_link(keys=False)
phone_dir = Path(tempfile.mkdtemp(prefix="pair-phone-"))
try:
    phone_cert, phone_key = make_phone(phone_dir)
    pair_file = write_pair(box, TOKEN)
    version, reply, err = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode())
    L.check("pairing succeeds over TLS 1.3 without a client TLS certificate",
            err is None and version == "TLSv1.3" and reply == f"OK {HOST_ID}\n", (version, reply, err))
    pin = box.config / "link" / "pair-phone.crt"
    L.check("the phone certificate is pinned atomically as pair-phone.crt 0600",
            pin.exists() and (pin.stat().st_mode & 0o777) == 0o600
            and ssl.PEM_cert_to_DER_cert(pin.read_text()) == ssl.PEM_cert_to_DER_cert(phone_cert.read_text()),
            pin.stat().st_mode if pin.exists() else "missing")
    L.check("the one-time pair.json is removed after success", not pair_file.exists())
    log = box.log()
    L.check("pairing success logs the fixed form and no token, certificate or address",
            "pairing token used, phone paired" in log and TOKEN not in log
            and cert_b64(phone_cert) not in log and HOST_ID not in log and "127.0.0.1" not in log, log[-300:])

    # Replay after pair.json is removed: normal pinned TLS rejects the unknown certificate.
    version2, reply2, err2 = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("replay after pair.json is removed is rejected, never enrolled",
            not (reply2 or "").startswith("OK")
            and L.until(2, lambda: "refused a connection: wrong_certificate" in box.log()),
            (version2, reply2, err2, box.log()[-300:]))

    # Even after setup pins app.crt, the enrollment line is only a bad normal first line, never served as pairing.
    shutil.copyfile(pin, box.config / "link" / "app.crt")
    time.sleep(0.2)
    version3, reply3, err3 = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("a normal pinned connection never serves enrollment again",
            reply3 in ("", None) and not (reply3 or "").startswith("OK"), (version3, reply3, err3))
finally:
    box.close()
    shutil.rmtree(phone_dir, ignore_errors=True)

# 2. Wrong token, bad line, bad certificate, and no normal bridge/app over the pairing context.
box = box_with_link(keys=False)
phone_dir = Path(tempfile.mkdtemp(prefix="pair-phone-"))
try:
    phone_cert, phone_key = make_phone(phone_dir)
    pair_file = write_pair(box, TOKEN)
    other = "b" * 32
    _, reply, _ = dial(box, f"PAIR {other} {cert_b64(phone_cert)}\n".encode())
    L.check("a wrong token answers ERR token and keeps the pairing record",
            reply == "ERR token\n" and pair_file.exists() and not (box.config / "link" / "pair-phone.crt").exists(),
            reply)
    _, reply, _ = dial(box, b"HELLO {}\n")
    L.check("a non-enrollment first line answers ERR protocol", reply == "ERR protocol\n", reply)
    _, reply, _ = dial(box, f"PAIR {TOKEN} not-base64!!\n".encode())
    L.check("a bad certificate encoding answers ERR protocol", reply == "ERR protocol\n", reply)
    _, reply, _ = dial(box, b"PAIR " + TOKEN.encode() + b" " + b"A" * 5000 + b"\n")
    L.check("an over-long enrollment line answers ERR protocol", reply == "ERR protocol\n", reply)
    _, reply, _ = dial(box, json.dumps({"v": 1, "who": "app", "stream": "control", "proto": 1}).encode() + b"\n")
    L.check("normal app/bridge JSON is never served over the pairing context",
            reply == "ERR protocol\n" and (box.state() or {}).get("phone", {}).get("app") is not True, reply)
    log = box.log()
    L.check("refusals use fixed log forms and leak no token, cert or address",
            "pairing refused: token" in log and "pairing refused: protocol" in log
            and TOKEN not in log and other not in log and "127.0.0.1" not in log, log[-400:])

    # Expired while connected: the record is valid at accept time and expired when the line is checked.
    exp = int(time.time()) + 1
    write_pair(box, TOKEN, exp=exp)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(box.config / "link" / "computer.crt")
    raw = socket.create_connection(("127.0.0.1", box.port), 3)
    raw.settimeout(6)
    sock = ctx.wrap_socket(raw, server_hostname=None)
    while time.time() <= exp:
        time.sleep(0.05)
    sock.sendall(f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode())
    reply = sock.recv(4096).decode(errors="replace")
    sock.close()
    L.check("an expired token answers ERR token and writes no pin",
            reply == "ERR token\n" and not (box.config / "link" / "pair-phone.crt").exists()
            and "pairing refused: expired" in box.log(), reply)

    # No pair.json: normal startup paths reject an unknown certificate.
    pair_file.unlink(missing_ok=True)
    mark = len(box.log())
    _, reply, err = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("without pair.json the normal link rejects an unknown certificate",
            not (reply or "").startswith("OK") and not (box.config / "link" / "pair-phone.crt").exists()
            and L.until(2, lambda: "refused a connection: wrong_certificate" in box.log()[mark:]),
            (reply, err, box.log()[mark:]))
finally:
    box.close()
    shutil.rmtree(phone_dir, ignore_errors=True)

# 3. Replace rule with an existing app.crt pin.
box = box_with_link(keys=True)
phone_dir = Path(tempfile.mkdtemp(prefix="pair-phone-"))
try:
    phone_cert, phone_key = make_phone(phone_dir)
    old_pin = (box.config / "link" / "app.crt").read_bytes()
    pair_file = write_pair(box, TOKEN, replace=False)
    _, reply, err = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("with an existing pin and replace false, pairing answers ERR pair and changes nothing",
            err is None and reply == "ERR pair\n" and pair_file.exists()
            and (box.config / "link" / "app.crt").read_bytes() == old_pin
            and not (box.config / "link" / "pair-phone.crt").exists(), (reply, err))
    write_pair(box, TOKEN, replace=True)
    _, reply, err = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("with replace true, pairing succeeds and logs a replacement",
            err is None and reply == f"OK {HOST_ID}\n" and not pair_file.exists()
            and (box.config / "link" / "pair-phone.crt").exists()
            and "pairing token used, phone replaced" in box.log(), (reply, err))
    _, reply2, err2 = dial(box, f"PAIR {TOKEN} {cert_b64(phone_cert)}\n".encode(), phone_cert, phone_key)
    L.check("after replacement the consumed token cannot replay", not (reply2 or "").startswith("OK"),
            (reply2, err2))
finally:
    box.close()
    shutil.rmtree(phone_dir, ignore_errors=True)

L.finish()
