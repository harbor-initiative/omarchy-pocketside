#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The child program and the calls guard socket: a Bluetooth lease holds the connection open (closing gives it
back), status asks and closes, a refused lease or a phone BlueZ has blocked (with no calls guard) fails the
Bluetooth route with the phone-away sentence and never unblocks it, and bt_down leaves the Bluetooth link alone
while the guard says held. The helper key is read from STATE/internet.json (600) and never printed."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="option-internet-guard-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
sys.path.insert(0, str(L.SERVICE))
import common  # noqa: E402

SRC = L.SRC / "options" / "internet"
loader = importlib.machinery.SourceFileLoader("option_internet_guard_child", str(SRC / "internet"))
spec = importlib.util.spec_from_loader("option_internet_guard_child", loader)
child = importlib.util.module_from_spec(spec)
spec.loader.exec_module(child)

failed = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        failed.append(what)


class Guard:
    """A stand-in calls guard socket answering one fixed word per connection and recording each word."""

    def __init__(self, answer):
        self.answer = answer
        self.words = []
        self.closed = threading.Event()
        common.private_dir(common.RUN)
        self.path = common.RUN / "guard.sock"
        self.path.unlink(missing_ok=True)
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self.sock.listen(4)
        self.running = True
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while self.running:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.one, args=(conn,), daemon=True).start()

    def one(self, conn):
        try:
            word = conn.recv(32).decode("ascii", "replace").strip()
            self.words.append(word)
            answer = self.answer if not callable(self.answer) else self.answer(word)
            conn.sendall(answer.encode() + b"\n")
            if word == "lease" and answer.startswith("ok"):
                while conn.recv(32):
                    pass
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.running = False
        self.sock.close()
        self.path.unlink(missing_ok=True)


def memory(bt="AA:BB:CC:DD:EE:01"):
    common.private_dir(common.STATE)
    p = common.STATE / "internet.json"
    p.write_text(json.dumps({"month": "2026-12", "bytes": 0, "key": "ab" * 32, "bt": bt}))
    os.chmod(p, 0o600)


calls = []


def fake_run(*cmd, t=10, quiet=False, stdin=None, env=None):
    calls.append(list(cmd))
    if cmd[:2] == ("bluetoothctl", "info"):
        return False, ""
    return True, ""


child.run = fake_run

try:
    memory()
    check("the key and address are read from STATE/internet.json (600)",
          child.memory() == ("ab" * 32, "AA:BB:CC:DD:EE:01") and child.bt_address() == "AA:BB:CC:DD:EE:01",
          child.memory())

    # 1. a lease keeps the connection open; releasing gives it back
    g = Guard("ok held")
    try:
        check("a guard lease starting with ok is kept and recorded as the word lease",
              child.bt_claim() is True and g.words == ["lease"] and child._lease is not None, g.words)
        check("break: a second bt_claim keeps the same lease without asking again",
              child.bt_claim() is True and g.words == ["lease"], g.words)
        lease = child._lease
        child.bt_release()
        check("break: bt_release closes the lease connection (giving permission back)",
              child._lease is None and lease.fileno() == -1, child._lease)
    finally:
        g.close()

    # 2. guard says no: Bluetooth route fails and is never unblocked
    calls.clear()
    g = Guard("no")
    try:
        check("break: a refused lease (no) fails the Bluetooth claim and asks for no unblock",
              child.bt_claim() is False and g.words == ["lease"]
              and not any("unblock" in c for c in calls), (g.words, calls))
    finally:
        g.close()

    # 3. without calls on: a blocked phone is not unblocked and the Bluetooth route fails with phone_away
    memory()
    calls.clear()
    child.run = lambda *cmd, t=10, quiet=False, stdin=None, env=None: (
        calls.append(list(cmd)) or (True, "Blocked: yes") if cmd[:2] == ("bluetoothctl", "info") else (True, ""))
    check("break: without a guard, a phone BlueZ blocked is not unblocked and bt_claim fails",
          child.bt_claim() is False and not any("unblock" in c for c in calls)
          and any(c[:2] == ["bluetoothctl", "info"] for c in calls), calls)
    check("break: the Bluetooth route then fails with the phone-away sentence code",
          child.route_bluetooth() == "phone_away", child.route_bluetooth())

    # a blocked-free phone with no guard can use Bluetooth (no unblock needed)
    calls.clear()
    child.run = lambda *cmd, t=10, quiet=False, stdin=None, env=None: (
        calls.append(list(cmd)) or (True, "Blocked: no") if cmd[:2] == ("bluetoothctl", "info") else (True, ""))
    check("without a guard, an unblocked phone is allowed and nothing is unblocked",
          child.bt_claim() is True and not any("unblock" in c for c in calls), calls)

    # 4. bt_down: guard held keeps the Bluetooth link (only the profile goes down); free disconnects
    calls.clear()
    g = Guard("held")
    try:
        child.run = lambda *cmd, t=10, quiet=False, stdin=None, env=None: (calls.append(list(cmd)) or (True, ""))
        child.bt_down()
        check("break: bt_down with the guard held drops the profile but does not disconnect Bluetooth",
              any(c[:2] == ["nmcli", "con"] and "down" in c for c in calls)
              and not any(c[:1] == ["bluetoothctl"] for c in calls), calls)
    finally:
        g.close()
    calls.clear()
    g = Guard("free")
    try:
        child.bt_down()
        check("bt_down with the guard free disconnects the phone's Bluetooth address",
              any(c[:2] == ["bluetoothctl", "disconnect"] and "AA:BB:CC:DD:EE:01" in c for c in calls), calls)
    finally:
        g.close()

    # 5. status asks once and closes; no lease is kept
    calls.clear()
    g = Guard("free")
    try:
        s, ans = child.ask_guard("status")
        check("status asks the guard once, gets its word and closes the connection",
              ans == "free" and s is None and g.words == ["status"], (ans, g.words))
    finally:
        g.close()

    # 6. a socket that answers with a wrong proof word or is absent does not grant a lease
    g = Guard("held")
    try:
        check("break: a lease answer not starting with ok is not treated as a lease",
              child.bt_claim() is False and child._lease is None, g.words)
    finally:
        g.close()

    # 7. the helper key never travels and the proof is the double SHA-256 vector
    key, bt = child.memory()
    h = lambda s: __import__("hashlib").sha256(s.encode()).hexdigest()
    check("the child proof is the exact double SHA-256 of key, nonce and command",
          child.proof("ab" * 32, "cd" * 16, "on")
          == "ecace884e02beb07278b7cbf4bc945c901bceec6a11fd75b994ab89074c4f853")
    check("break: ask_helper refuses any command outside status/on/off without opening a socket",
          child.ask_helper("127.0.0.1", "reboot") == "ERR request", child.ask_helper("127.0.0.1", "reboot"))
finally:
    child._lease = None
    shutil.rmtree(WORK, ignore_errors=True)

for f in failed:
    print("  " + f)
print("all passed" if not failed else f"{len(failed)} FAILED", flush=True)
sys.exit(1 if failed else 0)
