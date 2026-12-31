#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Arming the phone's internet helper: the exact serial and ro.serialno check, a new 64-hex key per arm, the three
scripts and the key through standard input, 700/600 modes, the sorted version hash, sha256 verification, only
the own adb server on 5041 with kill-server in every ending (success, refusal, exception), never 5037, no key in
arguments, stdout or the log, and the CLI putting the new key into STATE/internet.json (600) while keeping month,
bytes and bt. The child program has no adb at all and the same proof vector as h.sh."""
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import phone  # noqa: E402
from placed import Refused  # noqa: E402

SCRIPTS = {
    "svc.sh": "#!/bin/sh\necho $$ > \"$(dirname \"$0\")/svc.pid\"\nsleep 30\n",
    "h.sh": "#!/bin/sh\n# handler\n",
    "hs.sh": "#!/bin/sh\n# hotspot\n",
}
PHONE_SCRIPTS = SRC / "options" / "internet" / "phone"
KEY = "ab" * 32
NONCE = "cd" * 16
VECTORS = {
    "on": "ecace884e02beb07278b7cbf4bc945c901bceec6a11fd75b994ab89074c4f853",
    "off": "fb6b31bd06bd75789761bf1e909745d18ef820c4a960861c11570d4e406c6d6b",
    "status": "dc98eb228097e1ba9aff66392985c56d7a6168f55599ea3d1e3ccaff3af9f4f3",
}


def internet_dir():
    return box.stand / "files" / "internet"


def cleanup_svc():
    internet = internet_dir()
    pid_file = internet / "svc.pid"
    try:
        pid = int(pid_file.read_text().strip())
    except (OSError, ValueError):
        return
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return
    if b"svc.sh" not in cmd:
        return
    for fn in (lambda: os.killpg(pid, signal.SIGTERM), lambda: os.kill(pid, signal.SIGTERM)):
        try:
            fn()
            break
        except (ProcessLookupError, PermissionError):
            continue
    for _ in range(30):
        if not Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.1)
    for fn in (lambda: os.killpg(pid, signal.SIGKILL), lambda: os.kill(pid, signal.SIGKILL)):
        try:
            fn()
            break
        except (ProcessLookupError, PermissionError):
            continue


def version_of(scripts, key):
    files = dict(scripts)
    files["key"] = key + "\n"
    return hashlib.sha256("".join(n + files[n] for n in sorted(files)).encode()).hexdigest()


def stat_mode(path):
    return os.stat(path).st_mode & 0o777


def wait_pid(internet):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        pid_file = internet / "svc.pid"
        if pid_file.is_file() and pid_file.read_text().strip().isdigit():
            return int(pid_file.read_text().strip())
        time.sleep(0.05)
    return None


try:
    # 0. no adb in the child program, and no 5037 anywhere in the option
    child_text = (SRC / "options" / "internet" / "internet").read_text()
    child_code = "\n".join(line.split("#", 1)[0] for line in child_text.splitlines())
    S.check("break: the child program has no adb call and no port 5037",
            "adb" not in child_code.lower() and "5037" not in child_code)
    S.check("break: no file of options/internet names port 5037",
            all("5037" not in p.read_text(errors="replace")
                for p in (SRC / "options" / "internet").rglob("*") if p.is_file()))
    # the same proof vector in the child program
    sys.path.insert(0, str(SRC / "service"))
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("option_internet_child_arm", str(SRC / "options" / "internet" / "internet"))
    spec = importlib.util.spec_from_loader("option_internet_child_arm", loader)
    child_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(child_mod)
    S.check("the child program computes the same proof vector as h.sh",
            all(child_mod.proof(KEY, NONCE, c) == v for c, v in VECTORS.items()),
            {c: child_mod.proof(KEY, NONCE, c) for c in VECTORS})

    # 1. direct internet_arm: new key per arm, via stdin, modes, version hash, own adb server, kill-server
    box.reset()
    box.stand_phone()
    (box.stand / "calls.log").unlink(missing_ok=True)
    (internet_dir()).mkdir(parents=True, exist_ok=True)
    (internet_dir() / "key").write_text("old-key\n")
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok, text, key = phone.internet_arm(p, SCRIPTS, said.append)
    calls = box.calls()
    internet = internet_dir()
    argv_text = "\n".join(" ".join(c["argv"]) for c in calls)
    S.check("internet_arm succeeds with a new 64-hex key not printed in its words",
            ok and isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key) is not None
            and key != "old-key" and key not in (text + " ".join(said)), (ok, text, said))
    S.check("the key file is 600 with the new key only; scripts are 700 with the exact texts",
            (internet / "key").read_text() == key + "\n"
            and (internet / "key").stat().st_mode & 0o777 == 0o600
            and all((internet / n).read_text() == t and (internet / n).stat().st_mode & 0o777 == 0o700
                    for n, t in SCRIPTS.items()))
    S.check("version is the sorted name+text SHA-256 of the three scripts and the key",
            (internet / "version").read_text() == version_of(SCRIPTS, key) + "\n",
            (internet / "version").read_text())
    S.check("scripts and key go through standard input, never in adb arguments",
            any(c.get("stdin") and key in c["stdin"] for c in calls)
            and key not in argv_text and all(t.strip() not in argv_text for t in SCRIPTS.values()))
    S.check("every adb call uses port 5041, the config adb home and ADB_MDNS_AUTO_CONNECT=0, kill-server last",
            all(c["port"] == "5041" and c["mdns"] == "0" and c["home"].endswith("/pocketside/adb")
                for c in calls) and calls[-1]["argv"] == ["kill-server"], calls[-1:])
    pid1 = wait_pid(internet)

    # a second arm: new key, new version, old key overwritten
    (box.stand / "calls.log").unlink(missing_ok=True)
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        ok2, text2, key2 = phone.internet_arm(p, SCRIPTS, lambda x: None)
    S.check("break: a second arm makes a new key and version and overwrites the old key",
            ok2 and key2 != key and (internet / "key").read_text() == key2 + "\n"
            and (internet / "version").read_text() == version_of(SCRIPTS, key2) + "\n", (key, key2))
    cleanup_svc()

    # same key and running svc.sh: no rewrite and no restart (key not reused from an old arm)
    real_token = phone.secrets.token_hex
    phone.secrets.token_hex = lambda n: "ab" * 32
    try:
        with phone.Phone(S.SERIAL) as p:
            p.connect()
            ok3, text3, key3 = phone.internet_arm(p, SCRIPTS, lambda x: None)
        pid3 = wait_pid(internet)
        (box.stand / "calls.log").unlink(missing_ok=True)
        with phone.Phone(S.SERIAL) as p:
            p.connect()
            ok4, text4, key4 = phone.internet_arm(p, SCRIPTS, lambda x: None)
        calls4 = box.calls()
        S.check("same version and running: no rewrite, no restart, says it is already on the phone",
                ok4 and key4 == key3 and text4 == phone.INTERNET_ALREADY and pid3 is not None
                and not any("S=ok" in (c.get("stdin") or "") or "setsid" in (c.get("stdin") or "") for c in calls4),
                (text4, pid3))
    finally:
        phone.secrets.token_hex = real_token
        cleanup_svc()

    # 2. a wrong serial is refused before anything is written, and still ends with kill-server
    (box.stand / "calls.log").unlink(missing_ok=True)
    for p in internet.glob("*"):
        p.unlink(missing_ok=True)
    box.stand_phone(announced=[{"address": S.ADDRESS, "serial": S.SERIAL}])
    with phone.Phone(S.OTHER_SERIAL) as p:
        try:
            p.connect()
            refused = False
        except Refused:
            refused = True
    calls = box.calls()
    S.check("break: a wrong serial is refused before a key is pushed and still ends with kill-server",
            refused and not (internet / "key").exists()
            and all(c["port"] == "5041" for c in calls) and calls[-1]["argv"] == ["kill-server"],
            [c["argv"] for c in calls])

    # 3. an exception in the middle still ends with kill-server (exception ending)
    box.reset()
    box.stand_phone()
    (box.stand / "calls.log").unlink(missing_ok=True)
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        real_sh = p.sh

        def boom(*a, **k):
            raise RuntimeError("made to fail")
        p.sh = boom
        try:
            phone.internet_arm(p, SCRIPTS, lambda x: None)
            raised = False
        except RuntimeError:
            raised = True
        finally:
            p.sh = real_sh
    calls = box.calls()
    S.check("break: an exception during arming still ends with kill-server and no key file",
            raised and calls and calls[-1]["argv"] == ["kill-server"] and not (internet_dir() / "key").exists(),
            [c["argv"] for c in calls])

    # 4. the CLI `pocketside internet-arm` writes the key into STATE/internet.json (600), keeps month/bytes/bt,
    #    never prints the key, and uses the real phone scripts
    box.reset()
    box.stand_phone()
    (box.stand / "calls.log").unlink(missing_ok=True)
    cfg = box.home / ".config" / "pocketside"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "phone.json").write_text(json.dumps({"serial": S.SERIAL, "model": "Example-One"}))
    state = box.home / ".local" / "state" / "pocketside"
    state.mkdir(parents=True, exist_ok=True)
    mem = state / "internet.json"
    old = {"month": "2026-01", "bytes": 42, "key": "0" * 64, "bt": "AA:BB:CC:DD:EE:01"}
    mem.write_text(json.dumps(old))
    os.chmod(mem, 0o600)
    r = subprocess.run([sys.executable, "-I", str(SRC / "service" / "pocketside"), "internet-arm"],
                       env=dict(os.environ), capture_output=True, text=True, timeout=60)
    data = json.loads(mem.read_text())
    key = data.get("key", "")
    calls = box.calls()
    argv_text = "\n".join(" ".join(c["argv"]) for c in calls)
    real_scripts = {n: (PHONE_SCRIPTS / n).read_text() for n in ("svc.sh", "h.sh", "hs.sh")}
    stand_internet = internet_dir()
    S.check("the CLI internet-arm exits 0 with fixed words and prints no key or address",
            r.returncode == 0 and isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key) is not None
            and key not in r.stdout and key not in r.stderr and "AA:BB" not in r.stdout, (r.returncode, r.stdout, r.stderr))
    S.check("the CLI keeps month, bytes and bt in internet.json (600) and writes the new key only",
            stat_mode(mem) == 0o600 and data["month"] == "2026-01" and data["bytes"] == 42
            and data["bt"] == "AA:BB:CC:DD:EE:01" and data["key"] != old["key"], data)
    S.check("the CLI wrote the three real scripts and key to the phone, with 700/600 and the version hash",
            all((stand_internet / n).read_text() == t and (stand_internet / n).stat().st_mode & 0o777 == 0o700
                for n, t in real_scripts.items())
            and (stand_internet / "key").read_text() == key + "\n"
            and (stand_internet / "version").read_text() == version_of(real_scripts, key) + "\n")
    S.check("the CLI used only port 5041, its own adb home and kill-server last, with no key in arguments",
            calls and all(c["port"] == "5041" and c["mdns"] == "0" and c["home"].endswith("/pocketside/adb")
                          for c in calls) and calls[-1]["argv"] == ["kill-server"]
            and key not in argv_text and "AA:BB:CC:DD:EE:01" not in argv_text, calls[-1:])
    events = state / "events.log"
    S.check("the CLI did not write the key to the events log",
            not events.exists() or key not in events.read_text())
    pid = wait_pid(stand_internet)
    S.check("the CLI's internet-arm starts the helper on the phone", pid is not None, pid)
    cleanup_svc()
finally:
    cleanup_svc()

S.finish()
