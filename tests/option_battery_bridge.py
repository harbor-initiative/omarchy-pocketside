#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The battery bridge option, on a computer: hello loads Option_battery and wifi-mark in `can`; wifi-mark takes a
64 hex key and answers the first 32 hex digits of HMAC-SHA256 of the phone's Wi-Fi name, computed over the exact
name with quotes and spaces; null for not on Wi-Fi, a hidden name, the phone's own hotspot, a control character or
a name over 100 characters; bad_argument for a bad key or an extra field; repeat for a used id; failed when
`cmd wifi status` fails. The phone runs only the fixed command `cmd wifi status`, and neither the key nor the name
goes into its log or the answer. Off (not in hello) means the class is not loaded and the verb is unknown."""
import hashlib
import hmac
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
SRC = HERE.parent / "options" / "battery" / "phone"
KEY = "0123456789abcdef" * 4  # gitleaks:allow
NAME = 'Example "Home", 5'
EXPECTED = hmac.new(bytes.fromhex(KEY), NAME.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def wifi(text):
    return f'Wifi is connected to "{text}"\n'


h = hub.Hub().start(options=[])
try:
    h.install("battery", sorted(SRC.glob("*.java")))
    cmd = h.root / "bin" / "cmd"
    cmd.write_text('#!/bin/sh\n'
                   'mkdir -p "$PK_CALLS"; { printf "%s" "$(basename "$0")"; for a in "$@"; do '
                   'printf "\\037%s" "$a"; done; printf "\\n"; } >> "$PK_CALLS/calls.log"\n'
                   'case "$1" in\n'
                   '  wifi) [ -e "$PK_PHONE/wifi-fail.txt" ] && exit 1; cat "$PK_PHONE/wifi.txt" 2>/dev/null; exit 0 ;;\n'
                   '  *) exit 0 ;;\n'
                   'esac\n')
    cmd.chmod(0o755)
    r = h.ask("hello", options=["battery"])
    L.check("hello loads battery with no failure", r and r.get("ok") is True and r.get("failed") == [], r)
    ping = h.ask("ping")
    L.check("can lists wifi-mark for the loaded battery option",
            ping and "wifi-mark" in ping.get("can", []), ping and ping.get("can"))

    h.phone_file("wifi.txt", wifi(NAME))
    before = len(h.calls_of("cmd"))
    r = h.ask("wifi-mark", key=KEY)
    L.check("wifi-mark answers the HMAC-SHA256 first 32 hex of the Wi-Fi name",
            r and r.get("ok") is True and r.get("mark") == EXPECTED, r)
    L.check("the answer carries only re, ok and mark; no name or key",
            r is not None and set(r) == {"re", "ok", "mark"} and KEY not in str(r) and NAME not in str(r), r)
    made = h.calls_of("cmd")[before:]
    L.check("the phone runs only the fixed command cmd wifi status for wifi-mark",
            made == [["cmd", "wifi", "status"]] and KEY not in str(made) and NAME not in str(made), made)

    # key checking: bad argument and no command
    before = len(h.calls_of("cmd"))
    bad = [
        ("no key", {}),
        ("a numeric key", {"key": 123}),
        ("a 63-digit key", {"key": "0" * 63}),
        ("a 65-digit key", {"key": "0" * 65}),
        ("a non-hex key", {"key": "g" * 64}),
        ("an empty key", {"key": ""}),
        ("an extra field", {"key": KEY, "extra": 1}),
    ]
    for label, kw in bad:
        r = h.ask("wifi-mark", **kw)
        L.check(f"wifi-mark refuses {label}: bad_argument", r and r.get("error") == "bad_argument", r)
    L.check("no refused key ran cmd wifi", len(h.calls_of("cmd")) == before, h.calls_of("cmd")[before:])

    # an uppercase key is still 64 hex and the same HMAC
    h.phone_file("wifi.txt", wifi(NAME))
    r = h.ask("wifi-mark", key=KEY.upper())
    L.check("an uppercase 64 hex key is accepted and gives the same mark",
            r and r.get("ok") is True and r.get("mark") == EXPECTED, r)

    # a repeated id is answered repeat, and the command runs once
    rid = secrets.token_hex(16)
    h.messages.clear()
    before = len(h.calls_of("cmd"))
    h.send({"id": rid, "do": "wifi-mark", "key": KEY})
    h.send({"id": rid, "do": "wifi-mark", "key": KEY})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
    got = [m for m in h.messages if m.get("re") == rid]
    oks = [m for m in got if m.get("ok") is True]
    repeats = [m for m in got if m.get("error") == "repeat"]
    L.check("a repeated wifi-mark is answered repeat, and the first answer is ok",
            len(got) == 2 and len(oks) == 1 and oks[0].get("mark") == EXPECTED and len(repeats) == 1
            and repeats[0].get("ok") is False, got)
    L.check("the repeated request runs cmd wifi status only once",
            len(h.calls_of("cmd")) - before == 1, h.calls_of("cmd")[before:])

    # null marks: not on Wi-Fi, hidden name, own hotspot, control character, too long
    for label, text in (
        ("not on Wi-Fi", "Wifi is disabled\n"),
        ("a hidden name", wifi("<unknown ssid>")),
        ("the phone's own hotspot", wifi("ExampleNet") + 'SoftAp interface: "ExampleNet"\n'),
        ("a control character in the name", 'Wifi is connected to "Bad\x01Name"\n'),
        ("a name over 100 characters", wifi("x" * 101)),
    ):
        h.phone_file("wifi.txt", text)
        r = h.ask("wifi-mark", key=KEY)
        L.check(f"{label}: the answer is ok with mark null",
                r and r.get("ok") is True and "mark" in r and r.get("mark") is None
                and set(r) == {"re", "ok", "mark"}, r)

    # a failed `cmd wifi status` is failed, not mark null
    h.phone_file("wifi.txt", wifi(NAME))
    h.phone_file("wifi-fail.txt", "")
    r = h.ask("wifi-mark", key=KEY)
    L.check("a failed cmd wifi status is answered failed", r and r.get("error") == "failed", r)
    (h.phone / "wifi-fail.txt").unlink()

    # off on the phone: not in hello means the class is not loaded and the verb is unknown
    r = h.ask("hello", options=[])
    L.check("hello without battery answers ok with no failures", r and r.get("ok") is True and r.get("failed") == [], r)
    ping = h.ask("ping")
    L.check("off: can no longer lists wifi-mark", ping and "wifi-mark" not in ping.get("can", []),
            ping and ping.get("can"))
    before = len(h.calls_of("cmd"))
    r = h.ask("wifi-mark", key=KEY)
    L.check("off: wifi-mark is unknown and runs no command",
            r and r.get("error") == "unknown_verb" and len(h.calls_of("cmd")) == before, r)
    r = h.ask("hello", options=["battery"])
    L.check("hello loads battery again", r and r.get("ok") is True and r.get("failed") == [], r)
    h.phone_file("wifi.txt", wifi(NAME))
    r = h.ask("wifi-mark", key=KEY)
    L.check("loaded again: wifi-mark answers the mark again", r and r.get("mark") == EXPECTED, r)

    log = h.log()
    L.check("neither the Wi-Fi name nor the key nor the mark is in the phone's log",
            NAME not in log and KEY not in log and EXPECTED not in log and '<unknown' not in log, log[-400:])
    r = h.ask("stop")
    L.check("stop is answered ok", r and r.get("ok") is True, r)
    try:
        code = h.proc.wait(10)
    except Exception:
        code = None
    L.check("stop ends the program with code 0", code == 0, code)
finally:
    h.close()
L.finish()
