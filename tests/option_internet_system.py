#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The internet system files through `pocketside system internet`: profiles only from the person's
config and the 600 internet-install.conf (deleted), beacon secret generated once and shown only on first install,
root 600/755 modes, checksum before copy, kind root recorded before placing, dispatcher and firewall only for
pocketside- connections and DHCP/DNS ports on that interface, down/undo removal with a person's rule kept,
idempotent second run keeping the beacon secret, malformed/missing config refused all, changed source refused,
UFW refusal naming it and leaving everything."""
import contextlib
import hashlib
import json
import os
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
SRC_SYSTEM = SRC / "system"
ADDR = "AA:BB:CC:DD:EE:01"
OTHER_BT = "AA:BB:CC:DD:EE:99"
HOT = ("ExampleHotspot", "example-password-1")
HOT2 = "ExampleHotspotTwo"
IFILES = ("/etc/NetworkManager/system-connections/pocketside-pan.nmconnection",
          "/etc/NetworkManager/system-connections/pocketside-hotspot.nmconnection",
          "/etc/NetworkManager/system-connections/pocketside-beacon.nmconnection",
          "/etc/NetworkManager/dispatcher.d/90-pocketside-internet",
          "/usr/local/lib/pocketside/internet-fw.sh")
PAN_DEST, HOT_DEST, BEACON_DEST = IFILES[:3]


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def write_state(path, data, m=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n")
    os.chmod(path, m)


def use_system(W):
    W.system = W.dir / "system"
    shutil.copytree(SRC_SYSTEM, W.system)
    system.SYSTEM = W.system
    system.SYSTEM_JSON = W.system / "internet" / "system.json"
    return W.system


def restore_system():
    system.SYSTEM, system.SYSTEM_JSON = ORIG_SYSTEM, ORIG_JSON


def internet_inputs(ssid=HOT[0], key=HOT[1], conf_mode=0o600, conf=True, calls=True, bt=None):
    write_state(common.STATE / "internet.json", {"month": "2026-12", "bytes": 1234, "key": "ab" * 32,
                                                 "bt": bt or OTHER_BT})
    if calls:
        write_state(common.STATE / "calls.json", {"address": ADDR})
    else:
        (common.STATE / "calls.json").unlink(missing_ok=True)
    path = common.RUN / "internet-install.conf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    if conf:
        write_state(path, {"ssid": ssid, "key": key}, conf_mode)
    return path


failed = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        failed.append(what)


try:
    # 1. missing/malformed config refuses all before any copy; non-tty refused
    box.reset()
    with R.world() as W:
        use_system(W)
        rec = W.rec("placed.json")
        out = []
        (common.STATE / "calls.json").unlink(missing_ok=True)
        (common.STATE / "internet.json").unlink(missing_ok=True)
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: missing config refuses all and copies nothing",
              code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*")), out)
        internet_inputs(conf=False)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: missing internet-install.conf refuses all", code == 1 and out == [system.NEED_SETUP]
              and not list(W.root.base.rglob("*")), out)
        conf = internet_inputs(conf_mode=0o644)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: a 0644 internet-install.conf is refused, nothing copied, conf stays",
              code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*")) and conf.exists(), out)
        os.chmod(conf, 0o600)
        real = conf.with_name("real.conf")
        shutil.move(str(conf), str(real))
        os.symlink(real, conf)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: a symlinked internet-install.conf is refused, not followed or deleted",
              code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*"))
              and conf.is_symlink() and real.exists(), out)
        conf.unlink()
        real.unlink()
        internet_inputs(conf_mode=0o600)
        person = {"home": str(box.home), "uid": os.getuid() + 1, "gid": os.getgid(),
                  "config": str(box.home / ".config"), "data": str(box.home / ".local/share"),
                  "state": str(box.home / ".local/state"), "cache": str(box.home / ".cache"), "run": str(box.run)}
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append, person=person)
        check("break: internet-install.conf of another owner is refused and not deleted",
              code == 1 and out == [system.NEED_SETUP] and not list(W.root.base.rglob("*"))
              and (common.RUN / "internet-install.conf").exists(), out)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append, tty=False)
        check("break: without a terminal system internet refuses before any copy",
              code == 2 and out == [system.NEED_TTY] and not list(W.root.base.rglob("*")), out)

        # 2. install: record before copy, modes, contents, beacon secret once, conf deleted
        events = []
        placed.STEP = lambda label: events.append(label)
        try:
            out = []
            code = system.install("internet", root=W.root, rec=rec, out=out.append)
        finally:
            placed.STEP = None
        text = "\n".join(out)
        beacon_ssid = next((x.split(": ", 1)[1] for x in out if x.startswith("Beacon network: ")), "")
        beacon_key = next((x.split(": ", 1)[1] for x in out if x.startswith("Beacon password: ")), "")
        check("install succeeds to a tty, prints the beacon secret once, and deletes the conf",
              code == 0 and "Beacon network: " in text and "Beacon password: " in text
              and not (common.RUN / "internet-install.conf").exists(), text)
        check("the beacon network and password have usable lengths and are not the hotspot",
              0 < len(beacon_ssid.encode()) <= 32 and len(beacon_key) >= 8 and beacon_ssid != HOT[0],
              (beacon_ssid, beacon_key))
        check("all five fixed files exist with the named modes (profiles 600, dispatcher and firewall 755)",
              all(W.root.path(d).exists() for d in IFILES)
              and all(mode(W.root.path(d)) == 0o600 for d in IFILES[:3])
              and mode(W.root.path(IFILES[3])) == 0o755 and mode(W.root.path(IFILES[4])) == 0o755,
              {d: oct(mode(W.root.path(d))) for d in IFILES})
        items = rec.items()
        check("all five are recorded as kind root, side computer, with the file's sha256 mark",
              len(items) == 5 and all(it["kind"] == "root" and it["side"] == "computer"
                                      and it["what"] in IFILES
                                      and it["mark"] == hashlib.sha256(W.root.path(it["what"]).read_bytes()).hexdigest()
                                      for it in items), items)
        first_replace = next((i for i, e in enumerate(events) if e == "root-replace"), None)
        check("break: every root record is written before its file is placed",
              first_replace is not None and "record" in events[:first_replace], events[:10])
        pan, hot, beacon = (W.root.path(d).read_text() for d in IFILES[:3])
        check("the profiles are filled only from calls.json and the conf, with no placeholders or device names",
              ADDR in pan and OTHER_BT not in pan and "id=pocketside-pan" in pan and "bdaddr=" + ADDR in pan
              and "ssid=" + HOT[0] in hot and "psk=" + HOT[1] in hot and "id=pocketside-hotspot" in hot
              and "ssid=" + beacon_ssid in beacon and "psk=" + beacon_key in beacon
              and "mode=ap" in beacon and "method=shared" in beacon
              and all("@" not in line for line in (pan + hot + beacon).splitlines() if not line.startswith("#")),
              (pan, hot, beacon))
        state_text = (common.STATE / "internet.json").read_text()
        check("the person's internet.json keeps month, bytes, key and bt and holds no hotspot or beacon secret",
              json.loads(state_text) == {"month": "2026-12", "bytes": 1234, "key": "ab" * 32, "bt": OTHER_BT}
              and HOT[1] not in state_text and beacon_key not in state_text, state_text)

        # 3. second run idempotent, keeps beacon secret unprinted, does not regenerate it
        conf = internet_inputs(conf_mode=0o600)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: a second install is idempotent, keeps the same beacon secret and does not print it",
              code == 0 and out == [system.ALREADY.format(name="internet")] and len(rec.items()) == 5
              and beacon_ssid not in "\n".join(out) and beacon_key not in "\n".join(out)
              and W.root.path(BEACON_DEST).read_text() == beacon, out)

        # 4. new hotspot details update only the hotspot profile; beacon stays
        conf = internet_inputs(ssid=HOT2, conf_mode=0o600)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("a new hotspot name updates the hotspot profile only and keeps the beacon secret",
              code == 0 and out == [system.UPDATED.format(name="internet")]
              and W.root.path(BEACON_DEST).read_text() == beacon
              and W.root.path(HOT_DEST).read_text() == hot.replace(HOT[0], HOT2)
              and len(rec.items()) == 5, out)

        # 5. a changed source file is refused before any copy (checksum)
        W.system.joinpath("internet", "internet-fw.sh").write_text("# changed\n")
        conf = internet_inputs(ssid=HOT2, conf_mode=0o600)
        out = []
        before = {d: W.root.path(d).read_bytes() for d in IFILES}
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: a changed source file is refused by the checksum before any copy and conf stays",
              code == 1 and out == [system.BAD_SOURCES] and conf.exists()
              and all(W.root.path(d).read_bytes() == before[d] for d in IFILES), out)
        shutil.copyfile(SRC_SYSTEM / "internet" / "internet-fw.sh", W.system / "internet" / "internet-fw.sh")
        conf.unlink(missing_ok=True)

        # 6. person-changed beacon profile is refused and named, conf kept
        W.root.path(BEACON_DEST).write_text("person changed the beacon\n")
        conf = internet_inputs(ssid=HOT2, conf_mode=0o600)
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("break: a person-changed beacon profile is refused and named, conf stays",
              code == 1 and len(out) == 1 and BEACON_DEST in out[0] and conf.exists()
              and W.root.path(BEACON_DEST).read_text() == "person changed the beacon\n", out)
        W.root.path(BEACON_DEST).write_text(beacon)
        conf.unlink(missing_ok=True)

        # 7. firewall: only pocketside- connections, only DHCP/DNS per interface, down removes that connection's
        helper = str(W.system / "internet" / "internet-fw.sh")
        env = dict(os.environ, PATH=str(W.bin) + ":" + os.environ.get("PATH", "/usr/bin:/bin"))
        subprocess.run(["/bin/sh", helper, "up", "wlan0", "pocketside-pan"], env=env, check=True,
                       capture_output=True, text=True)
        subprocess.run([str(W.bin / "ufw"), "allow", "22/tcp"], env=env, check=True, capture_output=True, text=True)
        subprocess.run([str(W.bin / "ufw"), "allow", "in", "on", "eth0", "comment", "other:keep"], env=env,
                       check=True, capture_output=True, text=True)
        dispatcher = W.root.path(IFILES[3]).read_text().replace("/usr/local/lib/pocketside/internet-fw.sh", helper)
        disp = W.dir / "dispatcher"
        disp.write_text(dispatcher)
        os.chmod(disp, 0o755)
        subprocess.run(["/bin/sh", str(disp)], env=dict(env, IFACE="wlan1", ACTION="up",
                                                       CONNECTION_ID="pocketside-hotspot"), check=True,
                       capture_output=True, text=True)
        subprocess.run(["/bin/sh", str(disp)], env=dict(env, IFACE="wlan2", ACTION="up",
                                                       CONNECTION_ID="ExampleNet"), check=True,
                       capture_output=True, text=True)
        added = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                               check=True).stdout.splitlines()
        rules = [x for x in added if "pocketside:" in x]
        check("break: the firewall opens only DHCP/DNS on the option's own interface, never a global rule or 47561",
              len(rules) == 8 and all("in on " in x for x in rules)
              and all("wlan0" in x and "pocketside:pocketside-pan" in x for x in rules if "pan" in x)
              and sum(1 for x in rules if "wlan1" in x and "pocketside-hotspot" in x) == 4
              and not any("wlan2" in x for x in added)
              and not any("47561" in x or "tailscale" in x.lower() or "5533" in x for x in added)
              and any("22/tcp" in x for x in added) and any("other:keep" in x for x in added), added)
        subprocess.run(["/bin/sh", helper, "down", "wlan1", "pocketside-hotspot"], env=env, check=True,
                       capture_output=True, text=True)
        after = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                               check=True).stdout
        check("down removes exactly that connection's rules and leaves the other connection and person rules",
              "pocketside:pocketside-hotspot" not in after and "pocketside:pocketside-pan" in after
              and "22/tcp" in after and "other:keep" in after, after)

        # 8. undo removes all our files, records and pocketside:* rules, keeps the person's
        out = []
        code = system.undo("internet", root=W.root, rec=rec, out=out.append)
        after = subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env, capture_output=True, text=True,
                               check=True).stdout
        check("break: undo removes every pocketside:* rule and all our files and records, keeping a person's rule",
              code == 0 and "pocketside:" not in after and "22/tcp" in after and "other:keep" in after
              and not rec.items() and not any(W.root.path(d).exists() for d in IFILES), (out, after))

    # 9. undo with UFW refusing leaves files and records and says so; calls.json absent falls back to internet.json bt
    box.reset()
    with R.world() as W:
        use_system(W)
        conf = internet_inputs(conf_mode=0o600, calls=False, bt=OTHER_BT)
        rec = W.rec("placed.json")
        out = []
        code = system.install("internet", root=W.root, rec=rec, out=out.append)
        check("without calls.json the pan profile uses internet.json's bt",
              code == 0 and OTHER_BT in W.root.path(PAN_DEST).read_text(), out)
        helper = str(W.system / "internet" / "internet-fw.sh")
        env = dict(os.environ, PATH=str(W.bin) + ":" + os.environ.get("PATH", "/usr/bin:/bin"))
        subprocess.run(["/bin/sh", helper, "up", "wlan0", "pocketside-pan"], env=env, check=True,
                       capture_output=True, text=True)
        os.environ["PK_UFW_REFUSE"] = "1"
        try:
            out = []
            code = system.undo("internet", root=W.root, rec=rec, out=out.append)
        finally:
            os.environ.pop("PK_UFW_REFUSE", None)
        check("break: undo with ufw refusing says so, leaves files and records",
              code == 1 and out == [system.FIREWALL_FAILED] and len(rec.items()) == 5
              and all(W.root.path(d).exists() for d in IFILES), out)
finally:
    restore_system()

for f in failed[:40]:
    print("  " + f)
print("all passed" if not failed else f"{len(failed)} FAILED", flush=True)
sys.exit(1 if failed else 0)
