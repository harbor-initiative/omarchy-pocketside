# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""shape() accepts every command row and refuses each near miss; the setup-side handoffs are not service
commands; stdin limits; model non-tty and system root/tty rules exit 2 with their sentences."""
import importlib.machinery
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

cli = importlib.machinery.SourceFileLoader("pocketside_cli_c32",
                                           str(HERE.parent / "service" / "pocketside")).load_module()

VALID = [
    ["add"], ["add", "open"], ["add", "closed"], ["add", "undo"],
    ["search"], ["search", "open"], ["search", "close"],
    ["judge"], ["judge", "stop"], ["judge", "clear"],
    *([["call", "0123abcd", v] for v in ("show", "answer-phone", "decline", "hangup", "answer-here", "mute",
                                          "unmute")]),
    ["internet", "phone"], ["internet", "wifi"], ["internet", "cancel"],
    ["internet-arm"],
    ["model", "get"], ["model", "put"], ["model", "put", "/tmp/example/model"], ["model", "remove"],
    ["system"], ["system", "calls"], ["system", "internet"], ["system", "calls", "--undo"],
]
bad = [a for a in VALID if not cli.shape(a)]
L.check("every command shape is accepted", not bad, bad)

INVALID = [
    ["add", "start"], ["add", "open", "x"], ["search", "receipt"], ["search", "open", "x"],
    ["judge", "now"], ["judge", "stop", "x"],
    ["call", "0123ABCD", "show"], ["call", "0123abc", "show"], ["call", "0123abcde", "show"],
    ["call", "0123456g", "show"], ["call", "0123abcd"], ["call", "0123abcd", "answer"], ["call", "0123abcd", "show", "x"],
    ["internet", "bluetooth"], ["internet"], ["internet-arm", "x"],
    ["model"], ["model", "check"], ["model", "get", "x"], ["model", "remove", "x"],
    ["model", "put", ""], ["model", "put", "x" * 4097],
    ["system", "--undo"], ["system", "--undo", "calls"], ["system", "calls", "x"], ["system", "Calls"],
    ["system", "calls", "--undo", "x"],
]
wrong = [a for a in INVALID if cli.shape(a)]
L.check("every near miss is refused, including a search word on the command line", not wrong, wrong)

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    for cmd in (["model", "get"], ["model", "put"], ["model", "remove"], ["internet-arm"], ["system", "calls"]):
        ok, text = box.command(cmd)
        L.check(f"the service does not take setup-side handoff {cmd[0]}", not ok and text == "That command wasn't understood.",
                (ok, text))
    r = box.cli("search", "receipt")
    L.check("a search word as a command-line argument exits 2 with the usage", r.returncode == 2
            and "Exit 0 done" in r.stderr and not r.stdout.strip(), (r.returncode, r.stdout, r.stderr[:60]))
    r = box.cli("model", "get")
    L.check("model get without a terminal prints the terminal line and exits 2",
            r.returncode == 2 and r.stdout.strip() == "Run it in a terminal: pocketside model get",
            (r.returncode, r.stdout, r.stderr[:60]))
    r = box.cli("model", "put", "/tmp/example/model")
    L.check("model put DIR without a terminal prints the terminal line and exits 2",
            r.returncode == 2
            and r.stdout.strip() == "Run it in a terminal: pocketside model put /tmp/example/model",
            (r.returncode, r.stdout))
    if os.geteuid() != 0:
        r = box.cli("system", "calls")
        L.check("system NAME without root prints the sudo line and exits 2",
                r.returncode == 2 and r.stdout.strip() == "Run it with sudo: sudo pocketside system calls",
                (r.returncode, r.stdout, r.stderr[:60]))
    r = box.cli("system", "internet")
    L.check("system internet without a tty prints the terminal line and exits 2 before any copy",
            r.returncode == 2 and r.stdout.strip() == "Run it in a terminal: sudo pocketside system internet",
            (r.returncode, r.stdout, r.stderr[:60]))
    r = box.cli("system", "--undo")
    L.check("system --undo without NAME is wrong use (2)", r.returncode == 2
            and "Exit 0 done" in r.stderr, (r.returncode, r.stdout, r.stderr[:60]))
    r = box.cli("add", text="x" * 12001)
    L.check("add refuses an order over 12,000 bytes on standard input",
            r.returncode == 1 and "too long" in r.stdout, (r.returncode, r.stdout))
    r = box.cli("search", text="x" * 61)
    L.check("search refuses a word over 60 characters on standard input",
            r.returncode == 1 and "too long" in r.stdout, (r.returncode, r.stdout))
finally:
    box.close()
L.finish()
