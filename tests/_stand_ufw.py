#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stand-in for ufw, chosen by the name it is started under (a symlink called `ufw`). It keeps rules in
`<world>/stand/ufw.json` and every call in `<world>/stand/ufw.log`, where <world> is the folder above the bin
folder that holds the symlink. It understands the forms the product uses (`allow in on IFACE ... comment NAME`,
`--force delete allow ...`, `show added`) and accepts a plain `allow` for a person's own rule too. A refusal is
simulated by a non-empty PK_UFW_REFUSE or a file `<world>/stand/ufw-refuse`: every add or delete then fails with
ufw's own error text, as a firewall that cannot write its rules does."""
import json
import os
import sys
from pathlib import Path

WORLD = Path(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0]))))
STATE = WORLD / "stand"
RULES = STATE / "ufw.json"
LOG = STATE / "ufw.log"
REFUSE = STATE / "ufw-refuse"


def load():
    try:
        data = json.loads(RULES.read_text())
    except (OSError, ValueError):
        data = []
    return data if isinstance(data, list) else []


def save(rules):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = RULES.with_name(RULES.name + ".new")
    tmp.write_text(json.dumps(rules, indent=1))
    os.replace(tmp, RULES)


def log(argv, code):
    STATE.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps({"argv": argv, "code": code}) + "\n")


def refused():
    return bool(os.environ.get("PK_UFW_REFUSE")) or REFUSE.exists()


def normalize(args):
    """('allow' rule tokens after `allow`) as (key tokens with the comment value bare, display tokens)."""
    tokens = list(args)
    key, shown = [], []
    i = 0
    while i < len(tokens):
        word = tokens[i]
        if word == "comment" and i + 1 < len(tokens):
            value = tokens[i + 1]
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            key.extend(["comment", value])
            shown.extend(["comment", "'" + value.replace("'", "") + "'"])
            i += 2
        else:
            key.append(word)
            shown.append(word)
            i += 1
    return tuple(key), shown


def parse_allow(args):
    """The tokens of one allow rule after the verb `allow`; None when the form is not an allow rule."""
    if not args:
        return None
    if len(args) >= 2 and args[0] in ("in", "out") and args[1] == "on":
        return list(args)
    if args[0] in ("from", "to", "proto", "comment"):
        return list(args)
    if len(args) == 1:
        return list(args)          # e.g. 22/tcp or 53
    return list(args)              # ufw accepts several plain forms; the stand-in keeps them as given


def main(argv):
    args = list(argv)
    force = False
    while args and args[0] in ("--force", "-f"):
        force = True
        args.pop(0)
    if not args or args[0] in ("--help", "-h"):
        print("Usage: ufw [--force] COMMAND", file=sys.stderr)
        return 2
    verb = args[0]
    if verb in ("--version", "version"):
        print("ufw 0.36.2")
        return 0
    if verb == "show":
        if args[1:] == ["added"]:
            print("Added user rules (see 'ufw status' for running firewall):")
            for key, shown in load():
                print("ufw allow " + " ".join(shown))
            return 0
        return 2
    if verb == "status":
        rules = load()
        print("Status: active" if rules else "Status: inactive")
        if rules:
            print("To                         Action      From")
            print("--                         ------      ----")
            for key, shown in rules:
                print("                          ALLOW       " + " ".join(shown))
        return 0
    if verb == "allow":
        spec = parse_allow(args[1:])
        if spec is None:
            print("ERROR: Invalid syntax", file=sys.stderr)
            return 1
        if refused():
            print("ERROR: problem running iptables: Permission denied", file=sys.stderr)
            return 1
        key, shown = normalize(spec)
        rules = load()
        if not any(k == key for k, _ in rules):
            rules.append([list(key), shown])
            save(rules)
        print("Rule added")
        return 0
    if verb == "delete":
        rest = args[1:]
        if rest[:1] == ["allow"]:
            rest = rest[1:]
        spec = parse_allow(rest)
        if spec is None:
            print("ERROR: Invalid syntax", file=sys.stderr)
            return 1
        if not force:
            print("Command may disrupt existing ssh connections. Proceed with operation (y|n)? Aborted", file=sys.stderr)
            return 1
        if refused():
            print("ERROR: problem running iptables: Permission denied", file=sys.stderr)
            return 1
        key, _ = normalize(spec)
        rules = load()
        left = [r for r in rules if r[0] != list(key)]
        if len(left) == len(rules):
            print("Could not delete non-existent rule")
            return 0
        save(left)
        print("Rule deleted")
        return 0
    print(f"ERROR: Invalid syntax: {verb}", file=sys.stderr)
    return 2


def run():
    code = main(sys.argv[1:])
    log(sys.argv[1:], code)
    return code


if __name__ == "__main__":
    sys.exit(run())
