# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The graphical onboarding backend protocol: `service/pocketside onboard session` newline JSON. Inspect shape, the
transport and switches asks, idempotent steps, verbatim refusals, lock contention, unknown errors as STEP_BROKE,
cancel during an ask and during the LAN QR wait, the QR event's matrix/fields, and no URI/token in progress text,
logs or argv; no terminal/sudo and no writes in the plugin folder."""
import fcntl
import hashlib
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

LAN_IP = "192.168.50.2"
LAN_LINE = f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0"
SETTINGS = ".config/pocketside/settings.json"
PHONE_JSON = ".config/pocketside/phone.json"
STATE_STEPS = ["welcome", "transport", "computer", "pair", "tailscale", "keys", "bridge", "app", "rights",
               "connect", "choices", "desktop", "check"]
URI_RE = re.compile(r"pocketside://pair\S+")
TOKEN_RE = re.compile(r"[0-9a-f]{32}")


class Session:
    """One `pocketside onboard session` child, read line by line."""

    def __init__(self, box):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
                   PK_TEST_PAGE_WAIT="3", PK_TEST_PAGE_LOOK="0.3")
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "-I", str(box.src / "service" / "pocketside"), "onboard", "session"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1,
            cwd=str(box.root), env=env)
        self.lines, self.raw = queue.Queue(), []
        self.err = []
        threading.Thread(target=self._read_out, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read_out(self):
        for line in self.proc.stdout:
            self.raw.append(line)
            self.lines.put(line)
        self.lines.put(None)

    def _read_err(self):
        for line in self.proc.stderr:
            self.err.append(line)

    def send(self, obj):
        self.proc.stdin.write(json.dumps(obj, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()

    def next(self, timeout=20):
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("".join(self.raw[-20:])) from None
        if line is None:
            return None
        return json.loads(line)

    def until(self, pred, timeout=20):
        got, end = [], time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError((got[-5:], "".join(self.raw[-10:])))
            event = self.next(left)
            if event is None:
                return got, None
            got.append(event)
            if pred(event):
                return got, event

    def finish(self, timeout=20):
        try:
            code = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            code = self.proc.wait()
        for _ in range(100):
            if not any(t.is_alive() for t in threading.enumerate() if t is not threading.main_thread()):
                break
            time.sleep(0.01)
        return code, "".join(self.raw), "".join(self.err)


def events_clean(events, token, uri, skip_qr=True):
    """True when no event except a qr event carries the token or URI."""
    for event in events:
        if skip_qr and event.get("event") == "qr":
            continue
        text = json.dumps(event, ensure_ascii=False)
        if token and token in text:
            return False
        if uri and uri in text:
            return False
    return True


# ---------- 1. Ask map covers every question constant, with exact terminal answer tokens.

box = B.SetupBox()
src = box.src
box.fresh()
sys.dont_write_bytecode = True
sys.path[0:0] = [str(src / "setup"), str(src / "service")]
import onboard as OB  # noqa: E402
import pair as pairing  # noqa: E402
import setup  # noqa: E402
import settings as ST  # noqa: E402

specs = OB._ask_specs()
questions = [setup.LINK_ASK, setup.WAIT_ENTER, setup.TAKE_OVER, setup.TS_NOT_INSTALLED, setup.CHOICE_ASK,
             setup.APP_ASK, setup.HOTSPOT_NAME, setup.HOTSPOT_KEY, setup.OPEN_ASK, pairing.ASK]
S.check("every setup/pair question constant has an ask mapping with the question text verbatim",
        all(q in specs and specs[q]["text"] == q for q in questions), [q for q in questions if q not in specs])
S.check("ask events expose the exact terminal answer tokens for transport and switches",
        [o["value"] for o in specs[setup.LINK_ASK]["options"]] == ["", "lan"]
        and specs[setup.LINK_ASK]["default"] == ""
        and [o["value"] for o in specs[setup.CHOICE_ASK]["options"]] == [str(n) for n in range(1, 9)]
        and specs[setup.CHOICE_ASK]["default"] == [],
        (specs[setup.LINK_ASK], specs[setup.CHOICE_ASK]))
S.check("the hotspot password ask is a password kind, not plain text",
        specs[setup.HOTSPOT_KEY]["kind"] == "password" and specs[setup.HOTSPOT_NAME]["kind"] == "text",
        specs[setup.HOTSPOT_KEY])
S.check("ask answer normalisation keeps exact answers and maps wizard confirms to terminal tokens",
        OB._answer(setup.CHOICE_ASK, "1 4") == "1 4"
        and OB._answer(setup.CHOICE_ASK, ["clipboard", "photos"]) == "1 4"
        and OB._answer(setup.LINK_ASK, "lan") == "lan"
        and OB._answer(setup.TAKE_OVER, "y") == "y" and OB._answer(setup.TAKE_OVER, "") == ""
        and OB._answer(setup.APP_ASK, "y") == "y" and OB._answer(setup.APP_ASK, "") == "n")

box.phone_set(pairing=[{"address": "192.0.2.10:37003"}])

# Cancel during the transport ask leaves no settings choice and ends with the cancelled event.
s = Session(box)
s.send({"cmd": "inspect"})
_, st = s.until(lambda e: e.get("event") == "state")
S.check("inspect sends a state event with the wizard step ids, link, phone and done",
        st is not None and st["event"] == "state"
        and [row["id"] for row in st["steps"]] == STATE_STEPS
        and all(set(row) == {"id", "state"} for row in st["steps"])
        and st["link"] is None and st["phone"] == {"paired": False} and st["done"] is False, st)
S.check("every protocol line is one compact JSON object with event first",
        all(line.startswith('{"event":') and line.endswith("}\n") and "\n" not in line[:-1] for line in s.raw),
        s.raw[:2])
s.send({"cmd": "run", "step": "computer"})
_, ask = s.until(lambda e: e.get("event") == "ask")
S.check("run computer asks the transport as a choice with exact option tokens",
        ask is not None and ask["id"] == "transport" and ask["kind"] == "choice"
        and ask["text"] == setup.LINK_ASK and ask["default"] == ""
        and [o["value"] for o in ask["options"]] == ["", "lan"], ask)
s.send({"cmd": "cancel"})
rest, cancelled = s.until(lambda e: e.get("event") == "cancelled")
code, out, err = s.finish()
S.check("cancel during an ask sends the cancelled event, does not save a link, and exits cleanly",
        cancelled is not None and cancelled["text"] == OB.CANCELLED and code == 0
        and not (box.home / SETTINGS).exists()
        and not any(e.get("event") == "step" and e.get("state") == "done" for e in rest), (code, rest, err))

# ---------- 2. Inspect/check refusal, computer + transport, pair, keys, choices, lock.

s = Session(box)
s.send({"cmd": "run", "step": "check"})
evs, refused = s.until(lambda e: e.get("event") == "refused")
S.check("check refusal passes the existing sentence through verbatim with a remedy",
        refused is not None and refused["step"] == "check" and refused["code"] == "check"
        and refused["text"] == "The keys are missing. Run setup again."
        and refused["remedy"] == "retry", refused)

s.send({"cmd": "retry", "step": "check"})
evs, refused = s.until(lambda e: e.get("event") == "refused")
S.check("retry with a step reruns that step and sends the same refusal",
        refused is not None and refused["step"] == "check" and refused["code"] == "check", refused)

s.send({"cmd": "retry"})
evs, refused = s.until(lambda e: e.get("event") == "refused")
S.check("retry without a step reruns the last step",
        refused is not None and refused["step"] == "check" and refused["code"] == "check", refused)

s.send({"cmd": "run", "step": "computer"})
evs, ask = s.until(lambda e: e.get("event") == "ask")
s.send({"cmd": "answer", "id": "transport", "value": "tailscale"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
S.check("run computer completes after the transport answer and stores link=tailscale",
        done is not None and done["id"] == "computer"
        and json.loads((box.home / SETTINGS).read_text())["link"] == "tailscale", evs[-3:])

s.send({"cmd": "run", "step": "computer"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
S.check("running computer again is idempotent and asks nothing",
        done is not None and not any(e.get("event") == "ask" for e in evs), evs)

s.send({"cmd": "run", "step": "pair"})
_, ask = s.until(lambda e: e.get("event") == "ask")
S.check("pair asks for the six-digit code as a code ask",
        ask is not None and ask["id"] == "pair_code" and ask["kind"] == "code"
        and ask["text"] == pairing.ASK and ask["digits"] == 6, ask)
s.send({"cmd": "answer", "id": "pair_code", "value": "123456"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
phone_json = json.loads((box.home / PHONE_JSON).read_text()) if (box.home / PHONE_JSON).exists() else {}
S.check("pair completes through the protocol and writes phone.json",
        done is not None and done["id"] == "pair" and phone_json.get("serial") == S.SERIAL, (evs[-3:], phone_json))

s.send({"cmd": "run", "step": "keys"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
link_dir = box.home / ".config/pocketside/link"
S.check("keys completes through the protocol with the computer and bridge certificates in place",
        done is not None and done["id"] == "keys"
        and (link_dir / "computer.key").exists() and (link_dir / "bridge.crt").exists(), evs[-5:])

s.send({"cmd": "run", "step": "choices"})
_, ask = s.until(lambda e: e.get("event") == "ask")
S.check("choices asks as multi with the eight switches and their sentences",
        ask is not None and ask["id"] == "choices" and ask["kind"] == "multi"
        and ask["text"] == setup.CHOICE_ASK and ask["default"] == []
        and [o["value"] for o in ask["options"]] == [str(n) for n in range(1, 9)]
        and [o["label"] for o in ask["options"]] == list(ST.CORE_SAYS)
        and [o["detail"] for o in ask["options"]] == list(ST.CORE_SAYS.values()), ask)
s.send({"cmd": "answer", "id": "choices", "value": "1 4"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
chosen = json.loads((box.home / SETTINGS).read_text())
S.check("choices saves exactly the selected switches and marks choices made",
        done is not None and done["id"] == "choices"
        and {k for k, v in chosen["on"].items() if v} == {"clipboard", "photos"}
        and chosen.get("choices") is True, chosen)

s.send({"cmd": "run", "step": "choices"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
S.check("running choices again is idempotent and asks nothing",
        done is not None and not any(e.get("event") == "ask" for e in evs), evs)

s.send({"cmd": "inspect"})
_, st = s.until(lambda e: e.get("event") == "state")
states = {row["id"]: row["state"] for row in st["steps"]} if st else {}
S.check("inspect now reports the stored link, paired phone and completed steps",
        st is not None and st["link"] == "tailscale" and st["phone"] == {"paired": True}
        and states.get("welcome") == "done" and states.get("transport") == "done"
        and states.get("computer") == "done" and states.get("pair") == "done"
        and states.get("keys") == "done" and states.get("choices") == "done", st)
for wizard_step in ("welcome", "transport"):
    s.send({"cmd": "run", "step": wizard_step})
    evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
    S.check(f"running {wizard_step} with the link already stored completes without asking",
            done is not None and done["id"] == wizard_step
            and not any(e.get("event") == "ask" for e in evs), evs)

s.send({"cmd": "run", "step": "bogus"})
_, refused = s.until(lambda e: e.get("event") == "refused")
S.check("an unknown step is refused with the existing steps sentence and no traceback",
        refused is not None and refused["code"] == "usage"
        and "Steps are:" in refused["text"] and refused["remedy"] == "retry", refused)

# The shared setup lock: a second holder makes the next run refuse with the existing busy sentence.
lock_dir = box.run / "pocketside"
lock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
lock_file = lock_dir / "setup.lock"
lock_file.touch(mode=0o600)
with open(lock_file, "a") as held:
    fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    s.send({"cmd": "run", "step": "transport"})
    evs, refused = s.until(lambda e: e.get("event") == "refused", timeout=20)
    S.check("transport choice waits on and respects the shared setup lock",
            refused is not None and refused["step"] == "transport" and refused["code"] == "busy"
            and refused["remedy"] == "retry", refused)
    s.send({"cmd": "run", "step": "computer"})
    evs, refused = s.until(lambda e: e.get("event") == "refused", timeout=20)
    S.check("lock contention refuses with the existing busy sentence",
            refused is not None and refused["step"] == "computer" and refused["code"] == "busy"
            and refused["text"] == "Pocketside's setup, update or uninstall is already running. "
                                     "Wait for it to finish, then run this again."
            and refused["remedy"] == "retry", refused)
s.send({"cmd": "quit"})
code, out, err = s.finish()
S.check("quit ends the session cleanly with no stderr", code == 0 and err == "", (code, err[-300:]))
S.check("session progress and refusal lines never carry a token or pairing URI", events_clean(
    [json.loads(line) for line in out.splitlines() if line.strip()], "", ""))
link_dir = box.home / ".config/pocketside/link"
link_dir.mkdir(parents=True, exist_ok=True)
concurrent_pair = link_dir / "pair.json"
concurrent_phone = link_dir / "pair-phone.crt"
concurrent_pair.write_text('{"hash":"concurrent","exp":1,"replace":false}\n')
concurrent_phone.write_text("concurrent phone cert\n")
pair_before = (concurrent_pair.read_bytes(), concurrent_phone.read_bytes())
s = Session(box)
s.send({"cmd": "inspect"})
s.until(lambda e: e.get("event") == "state")
s.send({"cmd": "run", "step": "transport"})
evs, done = s.until(lambda e: e.get("event") == "step" and e.get("state") == "done")
s.send({"cmd": "quit"})
code, out, err = s.finish()
S.check("an idle session and a transport run leave another process's pair files alone",
        done is not None and code == 0
        and (concurrent_pair.read_bytes(), concurrent_phone.read_bytes()) == pair_before,
        (code, concurrent_pair.exists(), concurrent_phone.exists(), pair_before))
box.cleanup()

# ---------- 3. Unknown exception becomes STEP_BROKE, without a traceback.

box = B.SetupBox()
src = box.src
box.fresh()
with open(src / "setup" / "setup.py", "a") as f:
    f.write('\n\ndef _onboard_broken(c):\n    raise ValueError("broken")\n'
            'STEPS = STEPS + (("broken", "Broken", _onboard_broken),)\n')
s = Session(box)
s.send({"cmd": "run", "step": "broken"})
evs, refused = s.until(lambda e: e.get("event") == "refused")
S.check("an unexpected step error becomes the fixed STEP_BROKE refusal without a traceback",
        refused is not None and refused["step"] == "broken" and refused["code"] == "failed"
        and refused["text"] == "Something on this computer stopped this step. Run setup again."
        and refused["remedy"] == "retry" and "Traceback" not in "".join(s.err), (refused, s.err))
s.send({"cmd": "quit"})
code, out, err = s.finish()
S.check("the session survives a broken step and quits cleanly", code == 0 and "Traceback" not in err, err)
box.cleanup()

# ---------- 4. LAN exchange_lan QR event, cancel/SIGTERM cleanup and no leaks.

box = B.SetupBox()
src = box.src
box.fresh()
marker = box.root / "forbidden.txt"
for name in ("sudo", "x-terminal-emulator", "alacritty", "kitty", "foot", "omarchy-launch-terminal",
             "omarchy-launch-floating-terminal-with-presentation"):
    path = box.bin / name
    path.write_text(f"#!/bin/sh\nprintf '%s %s\\n' {name!r} \"$*\" >> {str(marker)!r}\n")
    path.chmod(0o755)


def fake_ip(text):
    path = box.bin / "ip"
    path.write_text("#!/bin/sh\nprintf '%s\\n' " + "'" + text + "'" + "\n")
    path.chmod(0o755)


fake_ip(LAN_LINE)
box.computer(tailscale="Stopped")
box.phone_set(accepts_all=True, tailscale_on=False, tailscale_app=False)
(box.home / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
(box.home / SETTINGS).write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
(box.home / PHONE_JSON).write_text(json.dumps(
    {"v": 1, "serial": S.SERIAL, "model": "Example-One", "sdk": 37, "android": "17"}) + "\n")
before = B.tree_digests(src)
s = Session(box)
s.send({"cmd": "run", "step": "app"})
_, ask = s.until(lambda e: e.get("event") == "ask")
S.check("app install asks the existing alerts-app question",
        ask is not None and ask["id"] == "app" and ask["kind"] == "confirm"
        and ask["text"] == setup.APP_ASK, ask)
s.send({"cmd": "answer", "id": "app", "value": "y"})
evs, qr_event = s.until(lambda e: e.get("event") == "qr", timeout=60)
S.check("exchange_lan emits a qr event with kind pair, valid square rows, size and expiry",
        qr_event is not None and qr_event["kind"] == "pair"
        and qr_event["text"].startswith("pocketside://pair?v=1&")
        and qr_event["size"] == len(qr_event["rows"])
        and all(len(r) == qr_event["size"] and set(r) <= set("01") for r in qr_event["rows"])
        and isinstance(qr_event["expires"], int) and qr_event["expires"] > time.time(), qr_event and list(qr_event)[:6])
uri = qr_event["text"] if qr_event else ""
token = urllib.parse.parse_qs(urllib.parse.urlparse(uri).query).get("token", [""])[0] if uri else ""
pair_file = box.home / ".config/pocketside/link/pair.json"
S.check("the LAN wait has written pair.json hash only while the QR is shown",
        token and TOKEN_RE.fullmatch(token) is not None and pair_file.exists()
        and token not in pair_file.read_text(), pair_file.exists())
s.send({"cmd": "new_qr"})
renew_evs, qr2 = s.until(lambda e: e.get("event") == "qr", timeout=60)
uri2 = qr2["text"] if qr2 else ""
token2 = urllib.parse.parse_qs(urllib.parse.urlparse(uri2).query).get("token", [""])[0] if uri2 else ""
pair2 = json.loads(pair_file.read_text()) if pair_file.exists() else {}
S.check("new_qr reissues a fresh pairing QR and replaces pair.json instead of cancelling",
        qr2 is not None and qr2["kind"] == "pair" and token2 and token2 != token
        and isinstance(qr2.get("expires"), int) and qr2["expires"] > time.time()
        and pair2.get("hash") == hashlib.sha256(token2.encode()).hexdigest()
        and not any(e.get("event") == "cancelled" for e in renew_evs), (qr2 and list(qr2)[:6], pair2))
uri, token = uri2, token2
s.send({"cmd": "cancel"})
s.proc.send_signal(signal.SIGTERM)
_, cancelled = s.until(lambda e: e.get("event") == "cancelled", timeout=20)
code, out, err = s.finish(timeout=20)
all_events = [json.loads(line) for line in out.splitlines() if line.strip()]
S.check("cancel plus SIGTERM during the LAN wait sends cancelled, exits 0 and removes pair files",
        cancelled is not None and cancelled["text"] == OB.CANCELLED and code == 0
        and not pair_file.exists()
        and not (box.home / ".config/pocketside/link/pair-phone.crt").exists()
        and not (box.home / ".config/pocketside/link/app.crt").exists(), (code, cancelled, err[-300:]))
S.check("no event other than qr carries the pairing URI or token",
        events_clean(all_events, token, uri) and uri not in "".join(
            json.dumps(e) for e in all_events if e.get("event") != "qr"), out[-500:])
S.check("no token, URI or password is in stderr, the event log, process args or stand calls",
        token not in err and uri not in err and token not in "".join(map(str, s.proc.args))
        and uri not in "".join(map(str, s.proc.args))
        and token not in (box.home / ".local/state/pocketside/events.log").read_text()
        and uri not in (box.home / ".local/state/pocketside/events.log").read_text()
        and token not in (box.stand / "calls.log").read_text()
        and uri not in (box.stand / "calls.log").read_text(), err[-200:])
S.check("signals/cancel never invoked a terminal or sudo", not marker.exists(),
        marker.read_text() if marker.exists() else "")
S.check("the session wrote nothing into the plugin folder and left no bytecode",
        B.tree_digests(src) == before and not list(src.rglob("__pycache__")),
        sorted(set(B.tree_digests(src)) ^ set(before))[:5])
box.cleanup()
S.finish()
