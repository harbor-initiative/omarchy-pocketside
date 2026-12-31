# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Hostile lines on the command socket: whatever arrives, one answer comes back, the service keeps running, and a
line too long for the socket is refused without a crash."""
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()


def raw(data):
    """Send raw bytes to the command socket and read the answer (None when the service sent none)."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        s.connect(str(box.pocketside_run / "ctl.sock"))
        try:
            s.sendall(data)
        except OSError:
            return None
        try:
            return json.loads(s.makefile("rb").readline(65536))
        except (OSError, ValueError):
            return None


try:
    cases = {
        "not JSON": b"this is not json\n",
        "a JSON list": b'["status"]\n',
        "an empty command": b'{"cmd": []}\n',
        "a command that is not a list": b'{"cmd": "status"}\n',
        "a word that is not text": b'{"cmd": [1, 2]}\n',
        "an argument of 201 characters": json.dumps({"cmd": ["status", "x" * 201]}).encode() + b"\n",
        "typed words that are not text": b'{"cmd": ["say"], "input": 5}\n',
        "a nested object": b'{"cmd": [["x"]]}\n',
        "a word no part takes": b'{"cmd": ["frobnicate"]}\n',
        "a command with no keys": b'{}\n',
        "a line of 20000 bytes": b'{"cmd": ["status"], "x": "' + b"y" * 20000 + b'"}\n',
    }
    for name, data in cases.items():
        d = raw(data)
        ok = d is not None and d.get("ok") is False and isinstance(d.get("text"), str)
        L.check(f"{name}: refused, with one sentence", ok, d)
    d = raw(json.dumps({"cmd": ["status"]}).encode() + b"\n")
    L.check("after all of them the service still answers", d is not None and d.get("ok") is True, d)
    d = raw(b'{"cmd": ["say"], "input": "' + b"z" * 13000 + b'"}\n')
    L.check("a typed text over the line limit is refused", d is None or d.get("ok") is False, d and d.get("text"))
    d = raw(json.dumps({"cmd": ["status"]}).encode() + b"\n")
    L.check("and the service still answers after the long line", d is not None and d.get("ok") is True)
    L.check("the service is still running", box.proc.poll() is None)
    L.check("no crash is logged", "internal error" not in box.log())
finally:
    box.close()
L.finish()
