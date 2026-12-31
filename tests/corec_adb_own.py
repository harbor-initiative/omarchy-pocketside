#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Own adb server and phone helpers: every call uses port 5041, HOME=<config>/adb, ADB_MDNS_AUTO_CONNECT=0 and
ends with kill-server; a wrong serial is refused before anything is written. internet_arm writes a new 64-hex key
per arm and the three scripts through standard input, sets 700/600, writes the sorted version hash, verifies each
script sha256, starts svc.sh only when the version or running state differs, and never prints the key.
hotspot_credentials returns (ssid, key) or None from fixed dumpsys/cmd text and never logs it."""
import hashlib
import os
import re
import signal
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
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
def cleanup_svc():
    internet = box.stand / "files" / "internet"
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
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    for _ in range(20):
        if not Path(f"/proc/{pid}").exists():
            break
        time.sleep(0.1)
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def wait_pid(internet):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        pid_file = internet / "svc.pid"
        if pid_file.is_file() and pid_file.read_text().strip().isdigit():
            return int(pid_file.read_text().strip())
        time.sleep(0.05)
    return None


def version_of(key):
    files = dict(SCRIPTS)
    files["key"] = key + "\n"
    return hashlib.sha256("".join(n + files[n] for n in sorted(files)).encode()).hexdigest()


try:
    # 1. internet_arm: key, scripts via stdin, modes, version hash, proof-checked sha256, own adb server
    box.stand_phone()
    (box.stand / "calls.log").unlink(missing_ok=True)
    (box.stand / "files" / "internet").mkdir(parents=True, exist_ok=True)
    (box.stand / "files" / "internet" / "key").write_text("old-key\n")
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok, text, key = phone.internet_arm(p, SCRIPTS, said.append)
    calls = box.calls()
    internet = box.stand / "files" / "internet"
    argv_text = "\n".join(" ".join(c["argv"]) for c in calls)
    S.check("internet_arm succeeds with a 64-hex key not printed in its words",
            ok and isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key) is not None
            and key not in (text + " ".join(said)), (ok, text, said))
    S.check("the key file is 600 with the new key only (no old key), scripts are 700 with the exact texts",
            (internet / "key").read_text() == key + "\n"
            and (internet / "key").stat().st_mode & 0o777 == 0o600
            and all((internet / n).read_text() == t and (internet / n).stat().st_mode & 0o777 == 0o700
                    for n, t in SCRIPTS.items()))
    want_v = version_of(key)
    S.check("version is the sorted name+text SHA-256 of the three scripts and the key",
            (internet / "version").read_text() == want_v + "\n", (internet / "version").read_text())
    S.check("scripts and key are written through standard input, never in adb arguments",
            any(c.get("stdin") and (internet / "key").read_text().strip() in c["stdin"] for c in calls)
            and key not in argv_text and all(t.strip() not in argv_text for t in SCRIPTS.values()))
    S.check("every adb call uses port 5041, the config adb home and no mDNS, and kill-server is last",
            all(c["port"] == "5041" and c["mdns"] == "0" and c["home"].endswith("/pocketside/adb")
                for c in calls) and calls[-1]["argv"] == ["kill-server"], calls[-1:])
    pid1 = wait_pid(internet)
    S.check("svc.sh is started by a fresh arm", pid1 is not None and pid1 > 1, pid1)

    # 2. a new arm generates a new key and a new version, and replaces the old process
    (box.stand / "calls.log").unlink(missing_ok=True)
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok2, text2, key2 = phone.internet_arm(p, SCRIPTS, said.append)
    S.check("a second arm makes a different key and version and rewrites the files",
            ok2 and key2 != key and (internet / "key").read_text() == key2 + "\n"
            and (internet / "version").read_text() == version_of(key2) + "\n", (key, key2))
    pid2 = wait_pid(internet)
    S.check("the second arm starts a new svc.sh process", pid2 is not None and pid2 != pid1, (pid1, pid2))
    cleanup_svc()

    # 3. same key and version with svc.sh running: no write and no restart
    real_token = phone.secrets.token_hex
    phone.secrets.token_hex = lambda n: "ab" * 32
    try:
        with phone.Phone(S.SERIAL) as p:
            p.connect()
            said = []
            ok3, text3, key3 = phone.internet_arm(p, SCRIPTS, said.append)
        pid3 = wait_pid(internet)
        S.check("first arm with a fixed key starts svc.sh", ok3 and key3 == "ab" * 32 and pid3 is not None, pid3)
        (box.stand / "calls.log").unlink(missing_ok=True)
        with phone.Phone(S.SERIAL) as p:
            p.connect()
            said = []
            ok4, text4, key4 = phone.internet_arm(p, SCRIPTS, said.append)
        calls4 = box.calls()
        pid4 = wait_pid(internet)
        S.check("same version and running: no rewrite and no restart, says it is already on the phone",
                ok4 and key4 == key3 and text4 == phone.INTERNET_ALREADY and pid4 == pid3
                and not any("S=ok" in (c.get("stdin") or "") or "setsid" in (c.get("stdin") or "")
                            for c in calls4), (text4, pid3, pid4))
    finally:
        phone.secrets.token_hex = real_token
        cleanup_svc()

    # 4. a wrong serial is refused before anything is written to the phone
    (box.stand / "calls.log").unlink(missing_ok=True)
    for p in (box.stand / "files" / "internet").glob("*"):
        p.unlink(missing_ok=True)
    box.stand_phone(announced=[{"address": S.ADDRESS, "serial": S.SERIAL}])
    with phone.Phone(S.OTHER_SERIAL) as p:
        try:
            p.connect()
            refused = False
        except Refused:
            refused = True
    calls = box.calls()
    S.check("a wrong serial is refused before any connect push and still ends with kill-server",
            refused and not (box.stand / "files" / "internet" / "key").exists()
            and all(c["port"] == "5041" for c in calls) and calls[-1]["argv"] == ["kill-server"],
            [c["argv"] for c in calls])

    # 5. bad scripts mapping is refused without touching the phone
    (box.stand / "calls.log").unlink(missing_ok=True)
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        bad_ok, bad_text, bad_key = phone.internet_arm(p, {"svc.sh": "x"}, lambda x: None)
    S.check("internet_arm refuses a missing script without writing or returning a key",
            not bad_ok and bad_key is None and "read" in bad_text,
            (bad_ok, bad_text, bad_key))

    # 6. hotspot_credentials parses fixed text and never logs or accepts bad values
    class FakeSh:
        def __init__(self, text):
            self.text = text

        def sh(self, lines, timeout=15, limit=1 << 20):
            S.check("hotspot_credentials asks both fixed commands", "dumpsys wifi" in lines[1]
                    and "cmd wifi get-softap-configuration" in lines[3])
            return 0, self.text

    got = phone.hotspot_credentials(FakeSh(
        "Wifi ...\nSoftApConfiguration{ssid=\"Example Spot\", passphrase=\"example-pass 1\"}\nPKCFG\n"))
    S.check("hotspot_credentials reads ssid and passphrase from SoftAp text", got == ("Example Spot", "example-pass 1"),
            got)
    got = phone.hotspot_credentials(FakeSh("PKSOFT\nPKCFG\nssid=Example-AP\npreSharedKey=12345678\n"))
    S.check("hotspot_credentials reads the get-softap-configuration form", got == ("Example-AP", "12345678"), got)
    got = phone.hotspot_credentials(FakeSh("PKSOFT\nSoftApConfiguration{ssid=\"X\", passphrase=null}\nPKCFG\n"))
    S.check("hotspot_credentials returns None for a null key", got is None, got)
    got = phone.hotspot_credentials(FakeSh("PKSOFT\nSoftApConfiguration{ssid=\"X\x07\", passphrase=\"secret\"}\nPKCFG\n"))
    S.check("hotspot_credentials returns None for a control character", got is None, got)
    got = phone.hotspot_credentials(FakeSh("PKSOFT\nno hotspot here\nPKCFG\n"))
    S.check("hotspot_credentials returns None when Android does not expose them", got is None, got)
finally:
    cleanup_svc()

S.finish()
