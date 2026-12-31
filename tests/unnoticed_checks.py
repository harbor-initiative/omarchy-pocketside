# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Checks that no test made before: the command's argument length on the socket, the top of an Android range, the
picture table, a log line that only contains a form, a phone's model as it is planted, a line break in typed text,
three seen alerts, and which alerts the state keeps when it is too long."""
import json
import socket
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402


def argument_limit():
    box = L.Box().start()
    try:
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(box.pocketside_run / "ctl.sock"))
        s.sendall(json.dumps({"cmd": ["option", "a" * 300, "on"]}).encode() + b"\n")
        s.settimeout(5)
        reply = json.loads(s.makefile("rb").readline())
        s.close()
        L.check("an argument of 300 characters on the socket is refused as not understood",
                reply.get("text") == "That command wasn't understood.", reply)
    finally:
        box.close()


def android_top():
    import json as _j
    root = L.make_options(tempfile.mkdtemp(prefix="unnoticed-android-"))
    spec = root / "lock" / "option.json"
    d = _j.loads(spec.read_text())
    d["android"] = [36, 37]
    spec.write_text(_j.dumps(d))
    box = L.Box(settings={"on": {"lock": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                patch={"parts.OPTIONS_DIR": str(root)})
    (box.config / "phone.json").write_text(_j.dumps({"serial": "EXAMPLE0001", "model": "Example 1"}))
    box.start()
    p = L.Peer(box)
    answer = p.answer

    def said(m):
        r = answer(m)
        if r and m.get("do") == "hello":
            r["sdk"] = 37                      # the top of the range
        return r
    p.answer = said
    p.dial()
    try:
        box.wait_state(lambda s: s["phone"]["bridge"], 8)
        time.sleep(2)                                   # the greeting is answered and the options are read by now
        s = box.state()
        L.check("an API level equal to the top of the range fits: the option is ready",
                bool(s) and "lock" in s.get("ready", []) and "lock" not in s.get("impossible", []),
                s and (s.get("ready"), s.get("impossible")))
    finally:
        p.close()
        box.close()


def picture_table():
    import settings
    L.check("the high quality at home is 1920 px, 60 a second, 16 Mbit", settings.picture("high", True)
            == (1920, 60, 16_000_000), settings.picture("high", True))


def log_line_with_extra_text():
    import report
    kept = report.keep_log([
        "2026-12-30 00:00:01 refused a connection: bad_first_line",
        "2026-12-30 00:00:02 refused a connection: bad_first_line and a planted sentence",
    ])
    L.check("a log line that only contains a form is dropped; the form alone is kept",
            kept == ["2026-12-30 00:00:01 refused a connection: bad_first_line"], kept)


def planted_model():
    class Planted(L.Peer):
        def answer(self, m):
            r = super().answer(m)
            if isinstance(r, dict) and m.get("do") == "hello":
                r["model"] = "Planted /srv/example model"          # the phone's own words, as it sends them
            return r
    box = L.Box().start()
    p = None
    try:
        p = Planted(box).dial()
        seen = L.until(8, lambda: ((box.state() or {}).get("phone") or {}).get("model") == "Planted /srv/example model")
        r = box.cli("report")
        L.check("a planted model is not reported as the phone sends it", bool(seen) and "Planted" not in r.stdout
                and "/srv/example" not in r.stdout and "phone model: unknown" in r.stdout, r.stdout[:300])
    finally:
        if p:
            p.close()
        box.close()


def line_break_in_typed_text():
    box = L.Box().start()
    try:
        r = box.cli("say", text="a\u2028b\n")
        L.check("a line separator in the typed text: refused, one line only, exit 1",
                r.returncode == 1 and "one line" in r.stdout, r.stdout)
        r = box.cli("say", text="a\rb\n")
        L.check("a carriage return in the typed text: refused, exit 1", r.returncode == 1, r.stdout)
    finally:
        box.close()


def three_seen_alerts():
    box = L.Box().start()
    try:
        r = box.cli("alert", "open", "1", "2", "3")
        L.check("an alert with three seen ids is not understood: exit 2", r.returncode == 2, r.returncode)
    finally:
        box.close()


def state_keeps_newest_alerts():
    import service as S
    stub = type("Stub", (), {"over_logged": True})()
    alerts = [{"when": t, "id": str(t), "text": "x" * 2500} for t in range(1, 81)]     # over STATE_MAX
    text = S.Service.shrink(stub, {"v": 1, "alerts": alerts})
    kept = [a["when"] for a in json.loads(text).get("alerts", [])]
    L.check("a state over its size keeps the newest alerts", bool(kept) and kept == sorted(kept)
            and max(kept) == 80 and len(kept) < 80, kept[:3])


argument_limit()
android_top()
picture_table()
log_line_with_extra_text()
planted_model()
line_break_in_typed_text()
three_seen_alerts()
state_keeps_newest_alerts()
L.finish()
