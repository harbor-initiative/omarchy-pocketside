#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The administrator's installer and the record's root API: dry run, checksum refusal before any copy,
closed destinations, root records with marks before copies, modes, generated phone-bt and WirePlumber rule, the
three internet profiles with the beacon secret shown once, internet-install.conf checks and deletion, idempotence,
person-changed files refused, undo with BlueZ unblock and UFW cleanup, and system/SHA256SUMS over every file."""
import contextlib
import hashlib
import io
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402
import _stand_root as R  # noqa: E402

box = S.Box()
import common  # noqa: E402
import placed  # noqa: E402
import system  # noqa: E402

ORIG_SYSTEM, ORIG_JSON = system.SYSTEM, system.SYSTEM_JSON
ADDR = "AA:BB:CC:DD:EE:01"
ADDR2 = "AA:BB:CC:DD:EE:02"
OTHER_BT = "AA:BB:CC:DD:EE:99"
HOT = ("ExampleHotspot", "example-password-1")
HOT2 = "ExampleHotspotTwo"
BEACON_DEST = "/etc/NetworkManager/system-connections/pocketside-beacon.nmconnection"
PAN_DEST = "/etc/NetworkManager/system-connections/pocketside-pan.nmconnection"
HOT_DEST = "/etc/NetworkManager/system-connections/pocketside-hotspot.nmconnection"
BT_DEST = "/etc/pocketside/phone-bt"
RULE_DEST = "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf"
BOOT_DEST = "/usr/local/lib/pocketside/boot-block.sh"
UNIT_DEST = "/etc/systemd/system/pocketside-boot-block.service"
FILES = (BOOT_DEST, BT_DEST, UNIT_DEST, RULE_DEST)
IFILES = (PAN_DEST, HOT_DEST, BEACON_DEST,
          "/etc/NetworkManager/dispatcher.d/90-pocketside-internet",
          "/usr/local/lib/pocketside/internet-fw.sh")


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def write_state(path, data, umask_mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n")
    os.chmod(path, umask_mode)
    return path


def fresh_box():
    box.reset()


def use_system(W):
    W.system = W.dir / "system"
    shutil.copytree(SRC / "system", W.system)
    system.SYSTEM = W.system
    system.SYSTEM_JSON = W.system / "internet" / "system.json"
    return W.system


def restore_system():
    system.SYSTEM, system.SYSTEM_JSON = ORIG_SYSTEM, ORIG_JSON


def place_checks(prefix, root, rec, dests, files):
    missing = [d for d in dests if not root.root.path(d).exists()]
    S.check(f"{prefix}: every destination exists", not missing, missing)
    S.check(f"{prefix}: every destination has a file mode",
            all(mode(root.root.path(d)) == ({BT_DEST: 0o600, PAN_DEST: 0o600, HOT_DEST: 0o600,
                                             BEACON_DEST: 0o600,
                                             RULE_DEST: 0o644, UNIT_DEST: 0o644}.get(d, 0o755))
                for d in dests if root.root.path(d).exists()),
            {d: oct(mode(root.root.path(d))) for d in dests if root.root.path(d).exists()})
    S.check(f"{prefix}: every destination is an ordinary file owned by this process",
            all(root.root.path(d).is_file() and not root.root.path(d).is_symlink()
                and os.stat(root.root.path(d)).st_uid == os.getuid() for d in dests))
    S.check(f"{prefix}: every destination has a root item with side computer and its sha256 mark",
            all(any(it["kind"] == "root" and it["what"] == d and it["side"] == "computer"
                    and it["mark"] == files[d]["sha"] for it in rec.items()) for d in dests),
            [it for it in rec.items() if it["kind"] != "root"])
    ok_schema = True
    for it in rec.items():
        if not set(it) <= {"n", "kind", "what", "mark", "had", "side"}:
            ok_schema = False
    S.check(f"{prefix}: root items use the documented schema", ok_schema, [set(it) for it in rec.items()])


# 1. system/SHA256SUMS covers every file of system/ with its size and sha256
sums = {}
for line in (SRC / "system" / "SHA256SUMS").read_text().splitlines():
    if line.strip():
        parts = line.split()
        sums[parts[2]] = (parts[0], int(parts[1]))
files = sorted(p.relative_to(SRC / "system").as_posix() for p in (SRC / "system").rglob("*")
               if p.is_file() and p.name != "SHA256SUMS")
S.check("SHA256SUMS lists exactly every file of system/ (including calls/** and internet/**)",
        sorted(sums) == files, (sorted(sums), files))
bad = [rel for rel in files if sums.get(rel) != (__import__("hashlib").sha256(
    (SRC / "system" / rel).read_bytes()).hexdigest(), (SRC / "system" / rel).stat().st_size)]
S.check("SHA256SUMS sha256 and size match every file", not bad, bad)

# 2. the dry run: exact files, modes, owners and why; changes nothing
fresh_box()
tmp_before = sorted(str(p) for p in Path(box.root).rglob("*"))
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    code = system.run()
desc = buf.getvalue()
S.check("dry run prints both parts with paths, modes, owners and why",
        code == 0 and all(x in desc for x in ("calls:", "internet:", "/etc/pocketside/phone-bt", "0600",
                                             "root:root",
                                             "blocks the paired phone in Bluetooth at boot until you log in",
                                             "lets the phone join a temporary network of this computer")),
        desc[:200])
S.check("dry run changes nothing",
        sorted(str(p) for p in Path(box.root).rglob("*")) == tmp_before, desc[:100])

# 3. no NAME with --undo is wrong use (exit 2)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    code = system.run(undo=True)
S.check("system --undo without NAME is wrong use (exit 2)", code == 2 and system.USE in buf.getvalue())

# 4. without root / without SUDO_USER the checks refuse with their sentences and exit 2
saved = system._euid, system._sudo_user, system._tty, system._person_paths, dict(os.environ)
try:
    system._euid = lambda: 1000
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = system.run("calls")
    S.check("without root: Run it with sudo sentence, exit 2",
            code == 2 and buf.getvalue().strip() == system.NEED_SUDO.format(name="calls"), buf.getvalue())
    system._euid = lambda: 0
    system._sudo_user = lambda: None
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = system.run("calls")
    S.check("root without SUDO_USER: Run it as your own user sentence, exit 2",
            code == 2 and buf.getvalue().strip() == system.NEED_OWNER.format(name="calls"), buf.getvalue())
    system._sudo_user = lambda: "root"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = system.run("calls")
    S.check("root with SUDO_USER root: Run it as your own user sentence, exit 2",
            code == 2 and buf.getvalue().strip() == system.NEED_OWNER.format(name="calls"), buf.getvalue())
    # the invoking user's home and XDG folders, never root's environment
    me = pwd.getpwuid(os.getuid()).pw_name
    my_home = pwd.getpwnam(me).pw_dir
    system._sudo_user = lambda: me
    os.environ.update(HOME="/nonexistent/root-home", XDG_CONFIG_HOME="/nonexistent/root-home/.config",
                      XDG_STATE_HOME="/nonexistent/root-home/.local/state",
                      XDG_RUNTIME_DIR="/nonexistent/root-home/run")
    person = system._person_paths()
    S.check("person paths come from SUDO_USER's home and uid, not root's environment",
            person is not None and person["home"] == my_home and person["uid"] == os.getuid()
            and person["config"] == my_home + "/.config"
            and person["state"] == my_home + "/.local/state"
            and person["run"] == f"/run/user/{os.getuid()}", person)
finally:
    system._euid, system._sudo_user, system._tty, system._person_paths = saved[:4]
    os.environ.clear()
    os.environ.update(saved[4])

# 5. the internet command without a terminal exits 2 before any copy and prints no secret
fresh_box()
with R.world() as W:
    use_system(W)
    conf = box.run / "pocketside" / "internet-install.conf"
    write_state(common.STATE / "internet.json", {"month": "2026-12", "bytes": 0, "key": None, "bt": ADDR})
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]})
    out = []
    code = system.install("internet", root=W.root, rec=W.rec("placed.json"), out=out.append, tty=False)
    S.check("internet without tty: exit 2, the terminal sentence, no copy and the conf stays",
            code == 2 and out == [system.NEED_TTY] and not list(W.root.base.rglob("*"))
            and conf.exists(), out)
    S.check("the beacon secret is in no output when no tty", HOT[0] not in "\n".join(out) and HOT[1] not in "\n".join(out))
    saved_tty = system._tty
    system._tty = lambda: False
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = system.run("internet")
    finally:
        system._tty = saved_tty
    S.check("the system internet command without a tty prints the terminal sentence and exits 2",
            code == 2 and buf.getvalue().strip() == system.NEED_TTY
            and not any(W.root.base.rglob("*")), buf.getvalue())

# 6. changed source after the list was written refuses everything before any copy
fresh_box()
with R.world() as W:
    fsys = use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    orig = (fsys / "calls" / "boot-block.sh").read_bytes()
    (fsys / "calls" / "boot-block.sh").write_bytes(orig + b"\n# changed\n")
    out = []
    rec = W.rec("placed.json")
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    S.check("a changed source refuses before any copy (exit 1, one sentence, no records/files)",
            code == 1 and out == [system.BAD_SOURCES] and not rec.items()
            and not list(W.root.base.rglob("*")), out)
    (fsys / "calls" / "boot-block.sh").write_bytes(orig)
    # missing from the list
    sl = fsys / "SHA256SUMS"
    orig_sl = sl.read_text()
    sl.write_text("\n".join(x for x in orig_sl.splitlines() if "boot-block.sh" not in x) + "\n")
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    S.check("a file missing from SHA256SUMS refuses before any copy", code == 1 and out == [system.BAD_SOURCES]
            and not list(W.root.base.rglob("*")), out)
    sl.write_text(orig_sl)

# 7. calls: missing or ambiguous calls.json refuses; unknown destination refuses before writing
fresh_box()
with R.world() as W:
    use_system(W)
    rec = W.rec("placed.json")
    code = system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    S.check("calls install with no calls.json refuses and changes nothing",
            code == 1 and not rec.items() and not list(W.root.base.rglob("*")))
    write_state(common.STATE / "calls.json", {"address": ["one", "two"]})
    code = system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    S.check("calls install with more than one address refuses and changes nothing",
            code == 1 and not rec.items() and not list(W.root.base.rglob("*")))
    write_state(common.STATE / "calls.json", {"address": ADDR})
    try:
        rec.place_root("calls", "/etc/passwd", b"x", 0o644, root=W.root)
        refused = False
    except placed.Refused as e:
        refused = "does not write" in e.text
    S.check("place_root refuses an unknown destination before writing",
            refused and not rec.items() and not (W.root.base / "etc" / "passwd").exists())
    try:
        rec.place_root("other", BT_DEST, b"x", 0o600, root=W.root)
        refused = False
    except placed.Refused:
        refused = True
    S.check("place_root refuses an unknown owner before writing", refused and not rec.items())

# 8. calls: record before copy, content, modes, device-scoped rule, second run, update, undo
fresh_box()
with R.world() as W:
    fsys = use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    rec = W.rec("placed.json")
    snap = []
    orig_step = placed.STEP

    def step(label):
        if label == "root-fsync" and not snap:
            data = json.loads((W.dir / "placed.json").read_text())
            snap.append((len(data["items"]), W.root.path(BOOT_DEST).exists()))

    placed.STEP = step
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    placed.STEP = orig_step
    S.check("calls install succeeds and says installed", code == 0 and system.INSTALLED.format(name="calls") in out, out)
    S.check("the root record is written before the copy it describes",
            snap == [(1, False)], snap)
    contents = {d: W.root.path(d).read_bytes() for d in FILES}
    files = {d: {"sha": __import__("hashlib").sha256(contents[d]).hexdigest()} for d in FILES}
    place_checks("calls", W, rec, FILES, files)
    S.check("phone-bt holds the one address and a newline",
            contents[BT_DEST] == (ADDR + "\n").encode(), contents[BT_DEST])
    rule = contents[RULE_DEST].decode()
    S.check("the WirePlumber rule is device-scoped only for this phone, without global or echo-canceller rules",
            f'bluez_card.{ADDR.replace(":", "_")}' in rule and "bluez5.telephony.default-reject-sco = true" in rule
            and "monitor.bluez.properties" not in rule and "target.object" not in rule
            and "phonelink.ec" not in rule and "@DEVICE@" not in rule
            and rule.count("matches =") == 1, rule)
    boot = contents[BOOT_DEST].decode()
    S.check("the boot block reads /etc/pocketside/phone-bt and blocks only that address",
            "/etc/pocketside/phone-bt" in boot and "org.bluez.Device1 Blocked b true" in boot
            and "phone-link" not in boot)
    unit = contents[UNIT_DEST].decode()
    S.check("the boot unit runs the fixed script before login, hardened and with a 20 s limit",
            "ExecStart=/bin/sh /usr/local/lib/pocketside/boot-block.sh" in unit
            and "Before=display-manager.service" in unit and "TimeoutStartSec=20" in unit
            and "NoNewPrivileges=yes" in unit and "ConditionPathExists=/etc/pocketside/phone-bt" in unit)
    calls = W.calls("systemctl")
    S.check("calls install reloads systemd and enables the boot unit",
            any(c["argv"] == ["daemon-reload"] for c in calls)
            and any(c["argv"] == ["enable", "pocketside-boot-block.service"] for c in calls), calls)
    # second run: same, no duplicate record
    out = []
    before = {d: (W.root.path(d).read_bytes(), W.root.path(d).stat().st_mtime_ns) for d in FILES}
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    after = {d: (W.root.path(d).read_bytes(), W.root.path(d).stat().st_mtime_ns) for d in FILES}
    S.check("a second calls run is idempotent: already installed, same files, same four records",
            code == 0 and out == [system.ALREADY.format(name="calls")] and before == after
            and len(rec.items()) == 4, out)
    # update after the mark check
    write_state(common.STATE / "calls.json", {"address": ADDR2})
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    S.check("a new address replaces ours after the mark check and updates the marks",
            code == 0 and out == [system.UPDATED.format(name="calls")]
            and W.root.path(BT_DEST).read_text() == ADDR2 + "\n"
            and f"bluez_card.{ADDR2.replace(':', '_')}" in W.root.path(RULE_DEST).read_text()
            and len(rec.items()) == 4
            and all(it["mark"] == __import__("hashlib").sha256(W.root.path(it["what"]).read_bytes()).hexdigest()
                    for it in rec.items()), out)
    # person's changed file is refused before any copy
    W.root.path(BT_DEST).write_bytes(b"changed by the person\n")
    write_state(common.STATE / "calls.json", {"address": ADDR})
    rule_before = W.root.path(RULE_DEST).read_bytes()
    out = []
    code = system.install("calls", root=W.root, rec=rec, out=out.append)
    S.check("a file changed by the person is refused and named, nothing copied",
            code == 1 and len(out) == 1 and BT_DEST in out[0] and "changed" in out[0]
            and W.root.path(RULE_DEST).read_bytes() == rule_before and len(rec.items()) == 4, out)
    # restore via a fresh install path for undo tests: put our file back by hand and run again
    W.root.path(BT_DEST).write_bytes((ADDR2 + "\n").encode())
    code = system.install("calls", root=W.root, rec=rec, out=lambda x: None)

# 9. calls --undo: address source, BlueZ unblock, records and files, changed file left, shared folders kept
fresh_box()
with R.world() as W:
    use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.root.path("/etc/systemd/system/person.service").write_text("[Unit]\n")
    W.root.path("/usr/local/lib/pocketside/person-other").write_text("mine\n")
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True,
                  "uuids": ["0000111f-0000-1000-8000-00805f9b34fb"], "alias": "Example-One"}])
    # neither phone-bt nor calls.json valid: refuse with files and records left
    W.root.path(BT_DEST).unlink()
    (common.STATE / "calls.json").write_text("{bad\n")
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    S.check("calls undo with no valid address refuses with the fixed sentence and leaves files and records",
            code == 1 and out == [system.NO_UNBLOCK]
            and all(W.root.path(d).exists() for d in FILES if d != BT_DEST)
            and len(rec.items()) == 4 and W.bluez()[0]["blocked"] is True, out)
    # calls.json valid is the fallback; phone-bt is read first when present. If BlueZ does not list the phone or
    # refuses the unblock, the files, records and blocked flag stay and the next run can try again.
    write_state(common.STATE / "calls.json", {"address": ADDR})
    device = W.bluez()[0]
    W.set_bluez([])
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    S.check("calls undo when BlueZ does not list the phone says so, exits 1 and keeps files and records",
            code == 1 and out == [system.UNBLOCK_FAILED]
            and all(W.root.path(d).exists() for d in FILES if d != BT_DEST) and len(rec.items()) == 4, out)
    W.set_bluez([device])
    os.environ["PK_BUSCTL_REFUSE"] = "1"
    try:
        out = []
        code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    finally:
        os.environ.pop("PK_BUSCTL_REFUSE", None)
    S.check("calls undo when BlueZ refuses set-property says so, exits 1 and keeps files, records and the unit",
            code == 1 and out == [system.UNBLOCK_FAILED]
            and all(W.root.path(d).exists() for d in FILES if d != BT_DEST)
            and len(rec.items()) == 4 and W.bluez()[0]["blocked"] is True
            and not any(c["argv"] == ["disable", system.UNIT] for c in W.calls("systemctl")), (out, W.calls("systemctl")[-3:]))
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    S.check("calls undo unblocks the paired address in BlueZ, disables the unit and removes exactly our files and records",
            code == 0 and W.bluez()[0]["blocked"] is False
            and not any(rec.items()) and not any(W.root.path(d).exists() for d in FILES)
            and W.root.path("/etc/systemd/system/person.service").exists()
            and W.root.path("/usr/local/lib/pocketside/person-other").exists()
            and W.root.path("/etc/pocketside").exists() is False
            and W.root.path("/etc/systemd/system").is_dir()
            and W.root.path("/etc/wireplumber/wireplumber.conf.d").is_dir(), out)
    calls = W.calls("systemctl")
    S.check("calls undo disables the boot unit and reloads systemd",
            any(c["argv"] == ["disable", "pocketside-boot-block.service"] for c in calls)
            and sum(1 for c in calls if c["argv"] == ["daemon-reload"]) >= 2, calls)

# 10. a changed root file is left and named by undo; a missing root file's record goes
fresh_box()
with R.world() as W:
    use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    rec = W.rec("placed.json")
    system.install("calls", root=W.root, rec=rec, out=lambda x: None)
    W.set_bluez([{"address": ADDR, "paired": True, "blocked": True}])
    W.root.path(BOOT_DEST).write_bytes(b"changed by the person\n")
    W.root.path(UNIT_DEST).unlink()
    out = []
    code = system.undo("calls", root=W.root, rec=rec, out=out.append)
    left = rec.items()
    S.check("calls undo leaves a changed root file and names it, exit 1",
            code == 1 and any(BOOT_DEST in x for x in out) and W.root.path(BOOT_DEST).read_text()
            == "changed by the person\n" and [it["what"] for it in left] == [BOOT_DEST], (out, left))
    S.check("a missing recorded root file comes off the list and is named in the outcome",
            all(it["what"] != UNIT_DEST for it in left) and not W.root.path(UNIT_DEST).exists())

# 11. place_root: record before copy on failure, take_root closed-list selection, changed file, unknown stays
fresh_box()
with R.world() as W:
    use_system(W)
    rec = W.rec("placed.json")
    data = b"example system file\n"
    mark = __import__("hashlib").sha256(data).hexdigest()
    orig_step = placed.STEP
    raised = []

    def fail(label):
        if label == "root-fsync":
            raise RuntimeError("stop before the copy")

    placed.STEP = fail
    try:
        rec.place_root("calls", BOOT_DEST, data, 0o755, root=W.root)
    except RuntimeError:
        raised.append(True)
    finally:
        placed.STEP = orig_step
    left = rec.items()
    S.check("failed copy leaves the root record with its mark and no file",
            raised and len(left) == 1 and left[0]["what"] == BOOT_DEST and left[0]["mark"] == mark
            and not W.root.path(BOOT_DEST).exists(), left)
    status = rec.place_root("calls", BOOT_DEST, data, 0o755, root=W.root)
    S.check("placing again after a failed copy writes it with no duplicate record",
            status == "placed" and len(rec.items()) == 1 and W.root.path(BOOT_DEST).read_bytes() == data)
    # an unknown root item (not in the closed list) stays listed and is not touched by take_root
    rec.add("root", "/usr/lib/pocketside/other", side="computer", mark=mark)
    (W.root.base / "usr/lib/pocketside").mkdir(parents=True, exist_ok=True)
    W.root.path("/usr/lib/pocketside/other").write_bytes(data)
    results = rec.take_root("calls", root=W.root)
    S.check("take_root removes only the closed-list item and reports it",
            [r["what"] for r in results] == [BOOT_DEST] and results[0]["status"] == "gone"
            and not W.root.path(BOOT_DEST).exists()
            and W.root.path("/usr/lib/pocketside/other").exists()
            and [it["what"] for it in rec.items()] == ["/usr/lib/pocketside/other"], results)
    # take_root leaves a changed file named and listed
    rec.place_root("calls", BOOT_DEST, data, 0o755, root=W.root)
    W.root.path(BOOT_DEST).write_bytes(b"person changed it\n")
    results = rec.take_root("calls", root=W.root)
    S.check("take_root leaves a changed root file, names it and keeps it listed",
            len(results) == 1 and results[0]["status"] == "left" and BOOT_DEST in results[0]["text"]
            and W.root.path(BOOT_DEST).exists()
            and any(it["what"] == BOOT_DEST for it in rec.items()), results)

# 12. internet: install.conf checks, tty, profiles, beacon shown once, update, changed file, undo with UFW
fresh_box()
with R.world() as W:
    fsys = use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    write_state(common.STATE / "internet.json", {"month": "2026-12", "bytes": 1234, "key": "ab" * 32,
                                                  "bt": OTHER_BT})
    conf = box.run / "pocketside" / "internet-install.conf"
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]}, 0o644)
    rec = W.rec("placed.json")
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    S.check("a 0644 internet-install.conf is refused with Run: pocketside setup internet and nothing copied",
            code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*")) and conf.exists(), out)
    os.chmod(conf, 0o600)
    link = box.run / "pocketside" / "link.conf"
    link.symlink_to(conf)
    shutil.move(str(conf), str(conf.with_name("real.conf")))
    os.symlink(conf.with_name("real.conf"), conf)
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    S.check("a symlinked internet-install.conf is refused and not followed or deleted",
            code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*"))
            and conf.is_symlink() and conf.with_name("real.conf").exists(), out)
    conf.unlink()
    conf.with_name("real.conf").unlink()
    link.unlink()
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]}, 0o600)
    # wrong owner: a person whose uid is not this file's owner
    person = {"home": str(box.home), "uid": os.getuid() + 1, "gid": os.getgid(),
              "config": str(box.home / ".config"), "data": str(box.home / ".local/share"),
              "state": str(box.home / ".local/state"), "cache": str(box.home / ".cache"), "run": str(box.run)}
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append, person=person)
    S.check("an internet-install.conf of another owner is refused",
            code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*")), out)
    # the real install
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    text = "\n".join(out)
    S.check("internet install succeeds, prints the beacon secret once and deletes the conf",
            code == 0 and "Beacon network: " in text and "Beacon password: " in text and not conf.exists(), text)
    beacon_ssid = next((x.split(": ", 1)[1] for x in out if x.startswith("Beacon network: ")), "")
    beacon_key = next((x.split(": ", 1)[1] for x in out if x.startswith("Beacon password: ")), "")
    S.check("the beacon network and password have usable lengths",
            0 < len(beacon_ssid.encode()) <= 32 and len(beacon_key) >= 8 and beacon_ssid != HOT[0], beacon_ssid)
    profiles = {d: W.root.path(d).read_bytes() for d in IFILES}
    icheck = {d: {"sha": __import__("hashlib").sha256(profiles[d]).hexdigest()} for d in IFILES}
    place_checks("internet", W, rec, IFILES, icheck)
    pan, hot, beacon = (profiles[d].decode() for d in (PAN_DEST, HOT_DEST, BEACON_DEST))
    S.check("the profiles are filled from calls.json and internet-install.conf, with no placeholders left",
            ADDR in pan and OTHER_BT not in pan and "id=pocketside-pan" in pan
            and "ssid=" + HOT[0] in hot and "psk=" + HOT[1] in hot and "id=pocketside-hotspot" in hot
            and "ssid=" + beacon_ssid in beacon and "psk=" + beacon_key in beacon
            and "mode=ap" in beacon and "method=shared" in beacon
            and all("@" not in x.split("\n", 1)[-1] or "spdx" in x.lower() for x in (pan, hot, beacon)),
            (pan, hot, beacon))
    S.check("the internet state keeps month, bytes and key and holds no hotspot or beacon secret",
            json.loads((common.STATE / "internet.json").read_text()) == {
                "month": "2026-12", "bytes": 1234, "key": "ab" * 32, "bt": OTHER_BT}
            and HOT[1] not in (common.STATE / "internet.json").read_text()
            and beacon_key not in (common.STATE / "internet.json").read_text())
    disp_text = W.root.path("/etc/NetworkManager/dispatcher.d/90-pocketside-internet").read_text()
    S.check("dispatcher and firewall helper are 0755 and the dispatcher names exactly the three fixed connections",
            mode(W.root.path("/etc/NetworkManager/dispatcher.d/90-pocketside-internet")) == 0o755
            and mode(W.root.path("/usr/local/lib/pocketside/internet-fw.sh")) == 0o755
            and "pocketside-pan|pocketside-hotspot|pocketside-beacon" in disp_text
            and "pocketside-*" not in disp_text)
    # second run: same files, no beacon secret printed again
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]}, 0o600)
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    text2 = "\n".join(out)
    S.check("a second internet run is idempotent and keeps the beacon secret unprinted",
            code == 0 and out == [system.ALREADY.format(name="internet")] and len(rec.items()) == 5
            and beacon_ssid not in text2 and beacon_key not in text2
            and all(W.root.path(d).read_bytes() == profiles[d] for d in IFILES), out)
    # update: new hotspot values change only the hotspot profile; the beacon secret stays
    write_state(conf, {"ssid": HOT2, "key": HOT[1]}, 0o600)
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    S.check("a new hotspot name updates the hotspot profile and keeps the beacon secret",
            code == 0 and out == [system.UPDATED.format(name="internet")]
            and W.root.path(BEACON_DEST).read_bytes() == profiles[BEACON_DEST]
            and W.root.path(HOT_DEST).read_text() == hot.replace(HOT[0], HOT2) and len(rec.items()) == 5, out)
    # person changed beacon profile: refuse before any copy, conf kept
    W.root.path(BEACON_DEST).write_bytes(b"person changed the beacon\n")
    write_state(conf, {"ssid": HOT2, "key": HOT[1]}, 0o600)
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    S.check("a person-changed beacon profile is refused and named, conf stays",
            code == 1 and len(out) == 1 and BEACON_DEST in out[0] and conf.exists()
            and W.root.path(BEACON_DEST).read_bytes() == b"person changed the beacon\n", out)
    # restore beacon profile to ours for undo
    W.root.path(BEACON_DEST).write_bytes(profiles[BEACON_DEST])
    # firewall rules before undo, including a person's rule and another comment's rule
    helper = str(fsys / "internet" / "internet-fw.sh")
    env = dict(os.environ)
    bad = subprocess.run(["/bin/sh", helper, "up", "wlan0", "pocketside-evil"], env=env,
                         capture_output=True, text=True)
    bad_ts = subprocess.run(["/bin/sh", helper, "up", "tailscale0", "pocketside-pan"], env=env,
                            capture_output=True, text=True)
    S.check("the firewall helper accepts only the three fixed connections and refuses tailscale interfaces",
            bad.returncode == 2 and bad_ts.returncode == 2, (bad.returncode, bad.stderr, bad_ts.returncode, bad_ts.stderr))
    subprocess.run(["/bin/sh", helper, "up", "wlan0", "pocketside-pan"], env=env, check=True,
                   capture_output=True, text=True)
    subprocess.run([str(W.bin / "ufw"), "allow", "22/tcp"], env=env, check=True, capture_output=True, text=True)
    subprocess.run([str(W.bin / "ufw"), "allow", "in", "on", "eth0", "comment", "other:keep"], env=env,
                   check=True, capture_output=True, text=True)
    # dispatcher: only pocketside- connections reach the helper
    disp = W.dir / "dispatcher"
    disp.write_text(W.root.path("/etc/NetworkManager/dispatcher.d/90-pocketside-internet").read_text().replace(
        "/usr/local/lib/pocketside/internet-fw.sh", helper))
    os.chmod(disp, 0o755)
    denv = dict(env, IFACE="wlan1", ACTION="up", CONNECTION_ID="pocketside-hotspot")
    subprocess.run(["/bin/sh", str(disp)], env=denv, check=True, capture_output=True, text=True)
    denv2 = dict(env, IFACE="wlan2", ACTION="up", CONNECTION_ID="person-network")
    subprocess.run(["/bin/sh", str(disp)], env=denv2, check=True, capture_output=True, text=True)
    subprocess.run(["/bin/sh", str(disp)], env=dict(env, IFACE="tailscale0", ACTION="up",
                                                   CONNECTION_ID="pocketside-evil"), check=True,
                   capture_output=True, text=True)
    subprocess.run(["/bin/sh", str(disp)], env=dict(env, IFACE="tailscale0", ACTION="up",
                                                   CONNECTION_ID="pocketside-pan"), check=True,
                   capture_output=True, text=True)
    # a foreign comment shape on Tailscale and another connection are not ours and must stay
    subprocess.run([str(W.bin / "ufw"), "allow", "in", "on", "tailscale0", "proto", "udp", "to", "any", "port",
                    "53", "comment", "pocketside:pocketside-evil"], env=env, check=True, capture_output=True, text=True)
    subprocess.run([str(W.bin / "ufw"), "allow", "in", "on", "tailscale0", "proto", "udp", "to", "any", "port",
                    "53", "comment", "pocketside:pocketside-pan"], env=env, check=True, capture_output=True, text=True)
    added = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                           check=True).stdout.splitlines()
    S.check("the helper and dispatcher add only per-interface DHCP/DNS rules, never ports 47561/other or global",
            any("in on wlan0" in x and "pocketside:pocketside-pan" in x for x in added)
            and any("in on wlan1" in x and "pocketside:pocketside-hotspot" in x for x in added)
            and not any("wlan2" in x for x in added)
            and not any("tailscale" in x and "pocketside-" not in x for x in added)
            and not any("47561" in x or "5533" in x for x in added)
            and sum(1 for x in added if "in on wlan0" in x and "pocketside:pocketside-pan" in x) == 4
            and sum(1 for x in added if "in on wlan1" in x and "pocketside:pocketside-hotspot" in x) == 4, added)
    # down removes exactly that connection's rules
    subprocess.run(["/bin/sh", helper, "down", "wlan1", "pocketside-hotspot"], env=env, check=True,
                   capture_output=True, text=True)
    added = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                           check=True).stdout
    S.check("down removes only the rules of that connection",
            "pocketside:pocketside-hotspot" not in added and "pocketside:pocketside-pan" in added
            and "other:keep" in added, added)
    out = []
    code = system.undo("internet", root=W.root, rec=rec, out=out.append)
    added = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                           check=True).stdout
    added_lines = added.splitlines()
    S.check("internet undo removes our rules on its interfaces and all our files and records, keeping the person's "
            "and foreign-id/tailscale rules",
            code == 0 and not any(("in on wlan0" in x or "in on wlan1" in x) and "pocketside:" in x
                                  for x in added_lines)
            and any("tailscale0" in x and "pocketside:pocketside-evil" in x for x in added_lines)
            and any("tailscale0" in x and "pocketside:pocketside-pan" in x for x in added_lines)
            and any("22/tcp" in x for x in added_lines) and any("other:keep" in x for x in added_lines)
            and not any(rec.items()) and not any(W.root.path(d).exists() for d in IFILES)
            and W.root.path("/etc/NetworkManager/system-connections").is_dir()
            and W.root.path("/etc/NetworkManager/dispatcher.d").is_dir()
            and not W.root.path("/usr/local/lib/pocketside").exists(), (out, added))

# 13. internet undo with UFW refusing leaves everything and says so
fresh_box()
with R.world() as W:
    use_system(W)
    write_state(common.STATE / "calls.json", {"address": ADDR})
    write_state(common.STATE / "internet.json", {"month": "2026-12", "bytes": 0, "key": None, "bt": ADDR})
    conf = box.run / "pocketside" / "internet-install.conf"
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]}, 0o600)
    rec = W.rec("placed.json")
    system.install("internet", root=W.root, rec=rec, out=lambda x: None)
    subprocess.run(["/bin/sh", str(W.system / "internet" / "internet-fw.sh"), "up", "wlan0", "pocketside-pan"],
                   check=True, capture_output=True, text=True)
    os.environ["PK_UFW_REFUSE"] = "1"
    try:
        out = []
        code = system.undo("internet", root=W.root, rec=rec, out=out.append)
    finally:
        os.environ.pop("PK_UFW_REFUSE", None)
    S.check("internet undo with ufw refusing says so and leaves files and records",
            code == 1 and out == [system.FIREWALL_FAILED] and len(rec.items()) == 5
            and all(W.root.path(d).exists() for d in IFILES), out)

# 14. the internet profile falls back to internet.json's bt when calls.json is absent
fresh_box()
with R.world() as W:
    use_system(W)
    write_state(common.STATE / "internet.json", {"month": "2026-12", "bytes": 0, "key": None, "bt": OTHER_BT})
    conf = box.run / "pocketside" / "internet-install.conf"
    write_state(conf, {"ssid": HOT[0], "key": HOT[1]}, 0o600)
    rec = W.rec("placed.json")
    out = []
    code = system.install("internet", root=W.root, rec=rec, out=out.append)
    S.check("without calls.json the pan profile uses internet.json's bt",
            code == 0 and OTHER_BT in W.root.path(PAN_DEST).read_text(), out)

# 15. Critical/High security: symlinked person state/record and symlinked top folders never chown or chmod targets
fresh_box()
saved_common = {n: getattr(common, n) for n in ("STATE", "PLACED")}
saved_euid, saved_chown, saved_fchown = os.geteuid, os.chown, os.fchown
try:
    # a: the state folder is a symlink to another directory
    home1 = box.root / "c1home1"
    state_base1 = home1 / ".local" / "state"
    state_dir1 = state_base1 / "pocketside"
    target_dir = box.root / "target-state"
    target_dir.mkdir(parents=True)
    os.chmod(target_dir, 0o755)
    target_file = target_dir / "placed.json"
    target_file.write_bytes(b"record\n")
    os.chmod(target_file, 0o644)
    state_base1.mkdir(parents=True)
    state_dir1.symlink_to(target_dir, target_is_directory=True)
    common.STATE, common.PLACED = state_dir1, state_dir1 / "placed.json"
    calls = []
    os.geteuid = lambda: 0
    os.chown = lambda p, uid, gid, **kw: calls.append(("chown", str(p), uid))
    os.fchown = lambda fd, uid, gid: calls.append(("fchown", os.readlink(f"/proc/self/fd/{fd}"), uid))
    person = {"home": str(home1), "uid": os.getuid() + 1, "gid": os.getgid(), "state": str(state_base1)}
    system._restore_owner(person)
    S.check("a symlinked state folder is skipped, never chowned through to its target",
            calls == [] and mode(target_dir) == 0o755 and os.stat(target_file).st_uid == os.getuid(),
            (calls, oct(mode(target_dir))))
    # b: state folder real, placed.json is a symlink to a target file
    home2 = box.root / "c1home2"
    state_base2 = home2 / ".local" / "state"
    state_dir2 = state_base2 / "pocketside"
    state_dir2.mkdir(parents=True)
    target_file2 = box.root / "target-sudoers"
    target_file2.write_bytes(b"root file\n")
    os.chmod(target_file2, 0o644)
    placed_link = state_dir2 / "placed.json"
    placed_link.symlink_to(target_file2)
    common.STATE, common.PLACED = state_dir2, placed_link
    calls = []
    person2 = {"home": str(home2), "uid": os.getuid() + 1, "gid": os.getgid(), "state": str(state_base2)}
    system._restore_owner(person2)
    S.check("a symlinked placed.json is skipped, target ownership is untouched, the real state folder is chowned",
            all(kind == "fchown" and path not in (str(placed_link), str(target_file2)) for kind, path, _ in calls)
            and any(kind == "fchown" and path == str(state_dir2) for kind, path, _ in calls)
            and os.stat(target_file2).st_uid == os.getuid() and placed_link.is_symlink(), calls)
    # c: _person_paths rejects symlinked XDG and pocketside final components instead of falling back
    import types
    saved_sudo, saved_pwd = system._sudo_user, system.pwd
    saved_env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                                                "XDG_CACHE_HOME", "XDG_RUNTIME_DIR")}
    try:
        fakehome = box.root / "fakehome"
        fakehome.mkdir()
        (fakehome / ".local" / "state").mkdir(parents=True)
        target2 = box.root / "other-target"
        target2.mkdir()
        (fakehome / ".local" / "state" / "pocketside").symlink_to(target2, target_is_directory=True)
        class Pw:
            pw_dir = str(fakehome)
            pw_uid = os.getuid()
            pw_gid = os.getgid()
        system.pwd = types.SimpleNamespace(getpwnam=lambda name: Pw())
        system._sudo_user = lambda: "exampleuser"
        for k in saved_env:
            os.environ.pop(k, None)
        S.check("a symlinked pocketside state folder is rejected by _person_paths",
                system._person_paths() is None)
        (fakehome / ".local" / "state" / "pocketside").unlink()
        (fakehome / ".local" / "state" / "pocketside").mkdir()
        (fakehome / "linkstate").symlink_to(target2, target_is_directory=True)
        os.environ["XDG_STATE_HOME"] = str(fakehome / "linkstate")
        S.check("a symlinked XDG_STATE_HOME is rejected by _person_paths instead of falling back",
                system._person_paths() is None)
        os.environ.pop("XDG_STATE_HOME", None)
        ok_person = system._person_paths()
        S.check("real folders give the person paths as before",
                ok_person is not None and ok_person["home"] == str(fakehome)
                and ok_person["state"] == str(fakehome / ".local" / "state"), ok_person)
    finally:
        system._sudo_user, system.pwd = saved_sudo, saved_pwd
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # root Record refuses a symlinked top folder and does not chmod its target or record it
    for n, v in saved_common.items():
        setattr(common, n, v)
    target3 = box.root / "etc-target"
    target3.mkdir()
    os.chmod(target3, 0o755)
    conf_base = box.home / ".config"
    conf_base.mkdir(parents=True, exist_ok=True)
    top = conf_base / "pocketside"
    if top.exists() or top.is_symlink():
        if top.is_symlink() or top.is_file():
            top.unlink()
        else:
            shutil.rmtree(top)
    top.symlink_to(target3, target_is_directory=True)
    calls = []
    os.geteuid = lambda: 0
    refused = ""
    try:
        placed.Record().items()
    except placed.Refused as e:
        refused = e.text
    S.check("root refuses a symlinked top folder, leaving its target mode and no record behind",
            "link" in refused and mode(target3) == 0o755 and not common.PLACED.exists(), refused)
    # root _private_roots does not chmod an existing real top folder either
    top.unlink()
    top.mkdir()
    os.chmod(top, 0o755)
    placed.Record()._private_roots({"modes": {}})
    S.check("root _private_roots does not chmod a top folder it did not create",
            mode(top) == 0o755)
    # root Record's own no-link walk refuses a symlinked parent even if the earlier top check is bypassed
    target4 = box.root / "target4"
    target4.mkdir()
    link_parent = box.root / "linkparent"
    link_parent.symlink_to(target4, target_is_directory=True)
    common.STATE, common.PLACED = link_parent / "pocketside", link_parent / "pocketside" / "placed.json"
    saved_linked = placed._linked_root
    placed._linked_root = lambda: None
    refused = ""
    try:
        try:
            placed.Record().items()
        except placed.Refused as e:
            refused = e.text
    finally:
        placed._linked_root = saved_linked
    S.check("root Record's no-link walk refuses a symlinked parent without writing its target",
            bool(refused) and not (target4 / "pocketside" / "placed.json").exists(), refused)
    try:
        fd = placed._open_dir_chain(str(target4))
        os.close(fd)
        chain_ok = True
    except OSError:
        chain_ok = False
    try:
        placed._open_dir_chain(str(link_parent))
        chain_refused = False
    except OSError:
        chain_refused = True
    S.check("the directory walk reaches a real folder and refuses a symlinked one",
            chain_ok and chain_refused)
finally:
    os.geteuid, os.chown, os.fchown = saved_euid, saved_chown, saved_fchown
    for n, v in saved_common.items():
        setattr(common, n, v)

restore_system()
S.finish()
