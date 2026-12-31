#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The calls system files and the option's installed(): the fixed files, modes, checksums and root records, the
generated phone-bt only from one address, the device-scoped WirePlumber rule without global or echo-canceller rules,
installed() false without files or with a wrong rule, another device untouched, boot unit enabled/disabled by undo,
undo reading phone-bt then calls.json and unblocking BlueZ or refusing with files and records left, a changed root file
left and named, shared folders and a person's files kept, and changed or missing sources refused before any copy."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "setup"))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import _stand_root as R  # noqa: E402
import option_calls_bus as FB  # noqa: E402
import common  # noqa: E402
import placed  # noqa: E402
import parts  # noqa: E402
import system  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
OTHER = "AA:BB:CC:DD:EE:99"
BT_DEST = FB.PHONE_BT
RULE_DEST = FB.SOUND_RULE
BOOT_DEST = FB.BOOT_SCRIPT
UNIT_DEST = FB.BOOT_UNIT
FILES = (BOOT_DEST, BT_DEST, UNIT_DEST, RULE_DEST)

work = Path(tempfile.mkdtemp(prefix="option-calls-system-"))
state_dir = work / "state"
run_dir = work / "run"
state_dir.mkdir(parents=True, exist_ok=True)
run_dir.mkdir(parents=True, exist_ok=True)
common.STATE = state_dir
common.RUN = run_dir
common.EVENTS = work / "events.log"
ORIG_SYSTEM, ORIG_JSON = system.SYSTEM, system.SYSTEM_JSON


def write_calls(address):
    FB.write_calls_json(state_dir, address)
    common.EVENTS.write_text("") if common.EVENTS.exists() else None


def clear_calls():
    (state_dir / "calls.json").unlink(missing_ok=True)


class Svc:
    def __init__(self):
        self.locked_value = True

    def locked(self):
        return self.locked_value

    def publish(self):
        pass

    def part(self, name):
        return None

    def tell(self, *a):
        pass

    def spawn(self, coro):
        return None


folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_system_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_system_check"]


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def installed_in(root):
    path = Path(root.base) if hasattr(root, "base") else Path(root)
    mod.ROOT = path
    opt = mod.Option(Svc())
    return opt, opt.installed()


# 1. the static system/calls templates and SHA256SUMS
sums = {}
for line in (L.SRC / "system" / "SHA256SUMS").read_text().splitlines():
    if line.strip():
        digest, size, rel = line.split()
        sums[rel] = (digest, int(size))
for rel in ("calls/boot-block.sh", "calls/pocketside-boot-block.service", "calls/zz-pocketside-calls.conf"):
    p = L.SRC / "system" / rel
    L.check(f"system/SHA256SUMS has the sha256 and size of {rel}",
            sums.get(rel) == (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size), sums.get(rel))
rule_text = (L.SRC / "system" / "calls" / "zz-pocketside-calls.conf").read_text()
L.check("the rule template is device-scoped only, with the placeholder, no global property and no echo-canceller target",
        "@DEVICE@" in rule_text and "bluez_card.@DEVICE@" in rule_text
        and "bluez5.telephony.default-reject-sco = true" in rule_text
        and "bluez5.auto-connect = [ hfp_ag ]" in rule_text
        and "monitor.bluez.properties" not in rule_text and "target.object" not in rule_text
        and "phonelink.ec" not in rule_text and rule_text.count("matches =") == 1, rule_text)
boot_text = (L.SRC / "system" / "calls" / "boot-block.sh").read_text()
L.check("the boot block reads /etc/pocketside/phone-bt, blocks only that address and prints nothing",
        "/etc/pocketside/phone-bt" in boot_text and "org.bluez.Device1 Blocked b true" in boot_text
        and "phone-link" not in boot_text and "dev_" in boot_text, boot_text[:120])
unit_text = (L.SRC / "system" / "calls" / "pocketside-boot-block.service").read_text()
L.check("the boot unit runs the fixed script before login, hardened, 20 s, only with phone-bt",
        "ExecStart=/bin/sh /usr/local/lib/pocketside/boot-block.sh" in unit_text
        and "Before=display-manager.service greetd.service systemd-user-sessions.service" in unit_text
        and "ConditionPathExists=/etc/pocketside/phone-bt" in unit_text
        and "TimeoutStartSec=20" in unit_text and "NoNewPrivileges=yes" in unit_text
        and "ProtectSystem=strict" in unit_text and "ProtectHome=yes" in unit_text
        and "PrivateTmp=yes" in unit_text and "RestrictAddressFamilies=AF_UNIX" in unit_text, unit_text[:200])

# 2. install into a stand-in root tree: files, modes, records, generated contents, installed()
with R.world() as W:
    write_calls(ADDR)
    rec = W.rec("placed.json")
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    L.check("system calls install succeeds with one address", code == 0 and out == [system.INSTALLED.format(name="calls")],
            (code, out))
    L.check("each fixed file is placed with its named mode",
            mode(W.root.path(BOOT_DEST)) == 0o755 and mode(W.root.path(BT_DEST)) == 0o600
            and mode(W.root.path(UNIT_DEST)) == 0o644 and mode(W.root.path(RULE_DEST)) == 0o644,
            {d: oct(mode(W.root.path(d))) for d in FILES})
    L.check("each file has a root record with side computer and its sha256 mark",
            len(rec.items()) == 4 and all(
                any(it["kind"] == "root" and it["what"] == d and it["side"] == "computer"
                    and it["mark"] == hashlib.sha256(W.root.path(d).read_bytes()).hexdigest() for it in rec.items())
                for d in FILES), rec.items())
    L.check("phone-bt holds the one valid address and a newline",
            W.root.path(BT_DEST).read_text() == ADDR + "\n", W.root.path(BT_DEST).read_text())
    rule = W.root.path(RULE_DEST).read_text()
    L.check("the generated WirePlumber rule has this phone's card, no placeholder, no other device, no global or target rule",
            f"bluez_card.{ADDR.replace(':', '_')}" in rule and "@DEVICE@" not in rule
            and "bluez5.telephony.default-reject-sco = true" in rule
            and OTHER not in rule and OTHER.replace(":", "_") not in rule
            and "monitor.bluez.properties" not in rule and "target.object" not in rule
            and "phonelink.ec" not in rule, rule)
    calls = W.calls("systemctl")
    L.check("the boot unit is reloaded and enabled",
            any(c["argv"] == ["daemon-reload"] for c in calls)
            and any(c["argv"] == ["enable", "pocketside-boot-block.service"] for c in calls), calls)

    opt, ok = installed_in(W.root)
    L.check("installed() is true with the installed files and the scoped rule; the option is ready and takes calls",
            ok is True and opt.names() == ["calls"] and opt.need() is None and opt.takes_call() is True,
            (ok, opt.names(), opt.need()))
    # installed() false without each file
    for dest in FILES:
        saved = W.root.path(dest).read_bytes()
        W.root.path(dest).unlink()
        opt_x, ok_x = installed_in(W.root)
        L.check(f"installed() is false without {dest}", ok_x is False and opt_x.names() == []
                and opt_x.need()["code"] == "sound_rule_missing", (ok_x, opt_x.names(), opt_x.need()))
        W.root.path(dest).write_bytes(saved)
    # break: rule without address, global reject line, target.object rule
    saved_rule = W.root.path(RULE_DEST).read_text()
    for why, bad in (
            ("rule without address", "monitor.bluez.rules = [ { matches = [ { device.name = \"bluez_card.\" } ]\n"
             "actions = { update-props = { bluez5.telephony.default-reject-sco = true } } } ]\n"),
            ("global reject line", "monitor.bluez.properties = { bluez5.telephony.default-reject-sco = true }\n"),
            ("target.object echo-canceller rule", f"bluez_card.{ADDR.replace(':', '_')}\n"
             "bluez5.telephony.default-reject-sco = true\ntarget.object = \"phonelink.ec.sink\"\n")):
        W.root.path(RULE_DEST).write_text(bad)
        opt_b, ok_b = installed_in(W.root)
        L.check(f"break: a {why} in the root rule is not accepted as installed",
                ok_b is False and opt_b.names() == [] and opt_b.need()["code"] == "sound_rule_missing",
                (ok_b, opt_b.need()))
    W.root.path(RULE_DEST).write_text(saved_rule)
    # missing or ambiguous calls.json
    clear_calls()
    L.check("installed() is false without STATE/calls.json", installed_in(W.root)[1] is False)
    write_calls("AA:BB:CC:DD:EE:01")
    (state_dir / "calls.json").write_text(json.dumps({"address": [ADDR, OTHER]}))
    L.check("installed() is false with an ambiguous calls.json", installed_in(W.root)[1] is False)
    (state_dir / "calls.json").write_text(json.dumps({"address": "not-an-address"}))
    L.check("installed() is false with a malformed address", installed_in(W.root)[1] is False)
    write_calls(ADDR)
    # install refuses missing/ambiguous calls.json and changes nothing
    clear_calls()
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    L.check("system calls with no calls.json refuses and changes nothing", code == 1 and not out[0].startswith("Installed"),
            (code, out))
    write_calls(ADDR)

# 3. changed source refuses all before any copy
with R.world() as W:
    write_calls(ADDR)
    temp_sys = work / "system-copy"
    shutil.copytree(L.SRC / "system", temp_sys)
    system.SYSTEM = temp_sys
    system.SYSTEM_JSON = temp_sys / "internet" / "system.json"
    p = temp_sys / "calls" / "boot-block.sh"
    p.write_bytes(p.read_bytes() + b"\n# changed\n")
    rec = W.rec("placed.json")
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    L.check("break: copy from changed source: a changed source refuses all before any copy",
            code == 1 and out == [system.BAD_SOURCES] and not rec.items() and not list(W.root.base.rglob("*")), out)
    p.write_bytes(p.read_bytes().replace(b"\n# changed\n", b""))
    (temp_sys / "calls" / "pocketside-boot-block.service").unlink()
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    L.check("a missing source refuses all before any copy",
            code == 1 and out == [system.BAD_SOURCES] and not rec.items() and not list(W.root.base.rglob("*")), out)
    system.SYSTEM, system.SYSTEM_JSON = ORIG_SYSTEM, ORIG_JSON

# 4. undo: address from phone-bt then calls.json, BlueZ unblock, files and records removed, person's files kept
with R.world() as W:
    write_calls(ADDR)
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.root.path("/etc/systemd/system/person.service").write_text("[Unit]\n")
    W.root.path("/usr/local/lib/pocketside/person-other").write_text("mine\n")
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-One"},
                 {"address": OTHER, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-Other"}])
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    devices = {d["address"]: d for d in W.bluez()}
    L.check("undo unblocks only the paired phone, not another device",
            code == 0 and out == [system.REMOVED.format(name="calls")]
            and devices[ADDR]["blocked"] is False and devices[OTHER]["blocked"] is True, (code, out, devices))
    L.check("undo removes exactly our files and records and keeps shared folders and a person's files",
            not any(it for it in rec.items()) and not any(W.root.path(d).exists() for d in FILES)
            and W.root.path("/etc/systemd/system/person.service").exists()
            and W.root.path("/usr/local/lib/pocketside/person-other").exists()
            and W.root.path("/etc/systemd/system").is_dir()
            and W.root.path("/etc/wireplumber/wireplumber.conf.d").is_dir(), rec.items())
    calls = W.calls("systemctl")
    L.check("undo disables the boot unit and reloads systemd",
            any(c["argv"] == ["disable", "pocketside-boot-block.service"] for c in calls), calls)

# 5. undo address sources: phone-bt first, then calls.json; neither valid refuses with files and records left
with R.world() as W:
    write_calls(ADDR)
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-One"}])
    # calls.json now holds ANOTHER address: undo reads phone-bt first and unblocks that one
    write_calls(OTHER)
    W.set_bluez([{"address": OTHER, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-Other"},
                 {"address": ADDR, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-One"}])
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    devices = {d["address"]: d for d in W.bluez()}
    L.check("undo reads phone-bt before calls.json and unblocks the address it names",
            code == 0 and devices[ADDR]["blocked"] is False and devices[OTHER]["blocked"] is True, (code, out, devices))

with R.world() as W:
    write_calls(ADDR)
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-One"}])
    W.root.path(BT_DEST).unlink()
    (state_dir / "calls.json").write_text("{bad\n")
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    L.check("break: undo removing files when no address is known: refused with the fixed sentence, files and records left",
            code == 1 and out == [system.NO_UNBLOCK]
            and all(W.root.path(d).exists() for d in FILES if d != BT_DEST)
            and len(rec.items()) == 4 and W.bluez()[0]["blocked"] is True, (code, out, rec.items()))
    L.check("break: BlueZ left blocked after undo: a refused undo leaves the phone blocked, not falsely unblocked",
            W.bluez()[0]["blocked"] is True)
    # calls.json as the fallback when phone-bt is gone
    write_calls(ADDR)
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    L.check("undo falls back to calls.json when phone-bt is gone, and unblocks the phone",
            code == 0 and W.bluez()[0]["blocked"] is False and not rec.items(), (code, out, rec.items()))

# 6. changed root file left and named; root item not recorded break (a person's file with no record is not removed)
with R.world() as W:
    write_calls(ADDR)
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True}])
    W.root.path(BOOT_DEST).write_bytes(b"changed by the person\n")
    W.root.path("/usr/local/lib/pocketside/person-other").write_text("mine\n")
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    left = rec.items()
    L.check("break: undo removing someone else's file: only our recorded files are taken, a changed one left and named",
            code == 1 and any(BOOT_DEST in x for x in out)
            and W.root.path(BOOT_DEST).read_text() == "changed by the person\n"
            and W.root.path("/usr/local/lib/pocketside/person-other").read_text() == "mine\n"
            and [it["what"] for it in left] == [BOOT_DEST], (code, out, left))
    L.check("break: root item not recorded: place_root records before the copy (checked in the core test) and undo removes only records",
            not W.root.path(RULE_DEST).exists() and not W.root.path(BT_DEST).exists())

L.finish()
