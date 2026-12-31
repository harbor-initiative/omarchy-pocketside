#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`pocketside system link`: the transport must be LAN and the port in settings valid, a terminal is required, the
UFW rule is interface- and port-scoped with comment pocketside:link, the marker is recorded root, a second run is
idempotent, undo removes only the exact link shape (leaving internet, person and wrong-shape rules), refusal keeps
files and records, and uninstall names the undo command."""
import contextlib
import io
import json
import os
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

LAN_IP = "192.168.50.2"
LINK_DEST = "/etc/pocketside/link-rule"


def fake_ip(W, line):
    path = W.bin / "ip"
    path.write_text("#!/bin/sh\nprintf '%s\\n' '" + line + "'\n")
    path.chmod(0o755)


def put_settings(**values):
    common.CONFIG.mkdir(parents=True, exist_ok=True)
    path = common.CONFIG / "settings.json"
    path.write_text(json.dumps({"v": 1, **values}) + "\n")
    os.chmod(path, 0o600)


def env(W):
    return dict(os.environ, PATH=str(W.bin) + ":" + os.environ.get("PATH", "/usr/bin:/bin"))


def ufw_added(W):
    return subprocess.run([str(W.bin / "ufw"), "show", "added"], env=env(W), capture_output=True, text=True,
                          check=True).stdout


def ufw_rule(W, *args):
    subprocess.run([str(W.bin / "ufw"), *args], env=env(W), check=True, capture_output=True, text=True)


box.reset()
with R.world() as W:
    fake_ip(W, f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0")
    rec = W.rec("placed.json")
    out = []
    code = system.install("link", root=W.root, rec=rec, out=out.append, tty=False)
    S.check("link without a terminal: exit 2, the terminal sentence, no copy or rule",
            code == 2 and out == [system.NEED_TTY_LINK] and not list(W.root.base.rglob("*"))
            and "ufw allow" not in ufw_added(W), (code, out))

    saved_tty = system._tty
    system._tty = lambda: False
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = system.run("link")
    finally:
        system._tty = saved_tty
    S.check("system link command without a terminal prints the link sentence and exits 2",
            code == 2 and buf.getvalue().strip() == system.NEED_TTY_LINK, buf.getvalue())

    put_settings(port=47561)
    out = []
    code = system.install("link", root=W.root, rec=rec, out=out.append)
    S.check("link not chosen: refused with its sentence and no rule",
            code == 1 and out == [system.NEED_LINK] and not list(W.root.base.rglob("*"))
            and "ufw allow" not in ufw_added(W), (code, out))

    put_settings(link="lan", port=47561)
    out = []
    code = system.install("link", root=W.root, rec=rec, out=out.append)
    rules = ufw_added(W)
    adds = [c["argv"] for c in W.calls("ufw") if c["argv"][:1] == ["allow"]]
    S.check("link install succeeds and says installed", code == 0 and out == [system.INSTALLED.format(name="link")],
            (code, out))
    S.check("the UFW rule is interface- and port-scoped with comment pocketside:link, never global or tailscale",
            len(adds) == 1 and adds[0] == ["allow", "in", "on", "wlan0", "proto", "tcp", "to", "any",
                                            "port", "47561", "comment", "pocketside:link"]
            and "ufw allow in on wlan0 proto tcp to any port 47561 comment 'pocketside:link'" in rules
            and "tailscale" not in rules.lower() and "47561/tcp" not in rules, (adds, rules))
    marker = W.root.path(LINK_DEST)
    S.check("the link marker is placed 0600 and recorded root",
            marker.is_file() and stat.S_IMODE(marker.stat().st_mode) == 0o600
            and any(it["kind"] == "root" and it["what"] == LINK_DEST for it in rec.items()),
            rec.items())
    count = len(W.calls("ufw"))
    allowed = len([c for c in W.calls("ufw") if c["argv"][:1] == ["allow"]])
    out = []
    code = system.install("link", root=W.root, rec=rec, out=out.append)
    S.check("a second link install is idempotent: already, same rule and record, no new add",
            code == 0 and out == [system.ALREADY.format(name="link")]
            and len([c for c in W.calls("ufw") if c["argv"][:1] == ["allow"]]) == allowed
            and ufw_added(W).count("pocketside:link") == 1 and len(rec.items()) == 1,
            (out, W.calls("ufw")[count:]))

    ufw_rule(W, "allow", "in", "on", "wlan0", "proto", "udp", "to", "any", "port", "53",
             "comment", "pocketside:link")
    ufw_rule(W, "allow", "in", "on", "tailscale0", "proto", "tcp", "to", "any", "port", "47561",
             "comment", "pocketside:link")
    ufw_rule(W, "allow", "in", "on", "wlan0", "proto", "udp", "to", "any", "port", "53",
             "comment", "pocketside:pocketside-pan")
    ufw_rule(W, "allow", "22/tcp")
    ufw_rule(W, "allow", "in", "on", "wlan0", "proto", "tcp", "to", "any", "port", "47561",
             "comment", "other:keep")
    out = []
    code = system.undo("link", root=W.root, rec=rec, out=out.append)
    rules = ufw_added(W)
    S.check("link undo removes only the exact link rule and its marker/record",
            code == 0 and out == [system.REMOVED.format(name="link")]
            and "in on wlan0 proto tcp to any port 47561 comment 'pocketside:link'" not in rules
            and not marker.exists() and not rec.items(), (out, rules))
    S.check("link undo leaves internet, person, wrong-shape and tailscale rules alone",
            "pocketside:pocketside-pan" in rules and "22/tcp" in rules and "other:keep" in rules
            and "proto udp to any port 53 comment 'pocketside:link'" in rules
            and "in on tailscale0 proto tcp to any port 47561 comment 'pocketside:link'" in rules, rules)

    out = []
    code = system.install("link", root=W.root, rec=rec, out=out.append)
    os.environ["PK_UFW_REFUSE"] = "1"
    try:
        out = []
        code = system.undo("link", root=W.root, rec=rec, out=out.append)
    finally:
        os.environ.pop("PK_UFW_REFUSE", None)
    S.check("undo with ufw refusing says so and keeps the marker and record",
            code == 1 and out == [system.FIREWALL_FAILED] and marker.exists() and len(rec.items()) == 1,
            (code, out))
    out = []
    code = system.undo("link", root=W.root, rec=rec, out=out.append)
    S.check("undo after the refusal goes on and removes it", code == 0 and not marker.exists() and not rec.items(),
            (code, out))

    S.check("virtual interface names are never usable for the link rule",
            all(not system._iface_ok(n) for n in ("lxdbr0", "lxcbr0", "incusbr0", "flannel.1", "cali1234",
                                                  "kube-ipvs0", "vmnet1", "tailscale0", "docker0", "br-1234"))
            and system._iface_ok("wlan0"), [n for n in ("lxdbr0", "wlan0") if system._iface_ok(n)])

    # The interface comes from the first shared LAN address (what the service listens on), not from the ip order.
    box.reset()
    with R.world() as W2:
        fake_ip(W2, f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0\n"
                    "4: eth0    inet 10.20.30.40/24 brd 10.20.30.255 scope global eth0")
        put_settings(link="lan", port=47561)
        saved_default = common.default_route_device
        common.default_route_device = lambda: None
        try:
            out = []
            rec2 = W2.rec("placed.json")
            code = system.install("link", root=W2.root, rec=rec2, out=out.append)
            adds2 = [c["argv"] for c in W2.calls("ufw") if c["argv"][:1] == ["allow"]]
            S.check("the firewall picks the interface of the shared first LAN address, not another candidate",
                    code == 0 and len(adds2) == 1 and adds2[0][3] == "eth0"
                    and common.lan_addresses()[0] == "10.20.30.40", (code, out, adds2, common.lan_addresses()))
            system.undo("link", root=W2.root, rec=rec2, out=lambda x: None)
        finally:
            common.default_route_device = saved_default

    # The root marker is recorded and written before the rule; a marker failure adds no rule.
    box.reset()
    with R.world() as W3:
        fake_ip(W3, f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0")
        put_settings(link="lan", port=47561)
        rec3 = W3.rec("placed.json")
        marker3 = W3.root.path(LINK_DEST)
        order = []
        orig_add = system._link_firewall_add

        def wrapped_add(iface, port):
            order.append((marker3.exists(),
                          any(it["kind"] == "root" and it["what"] == LINK_DEST for it in rec3.items())))
            return orig_add(iface, port)

        system._link_firewall_add = wrapped_add
        try:
            out = []
            code = system.install("link", root=W3.root, rec=rec3, out=out.append)
        finally:
            system._link_firewall_add = orig_add
        S.check("the link marker is placed and recorded before the UFW rule is added",
                code == 0 and order == [(True, True)], (code, out, order))
        system.undo("link", root=W3.root, rec=rec3, out=lambda x: None)

        orig_place = rec3.place_root

        def failing_place(*a, **k):
            raise placed.Refused(system.WROTE_FAILED.format(LINK_DEST))

        rec3.place_root = failing_place
        before_calls = len([c for c in W3.calls("ufw") if c["argv"][:1] == ["allow"]])
        try:
            out = []
            code = system.install("link", root=W3.root, rec=rec3, out=out.append)
        finally:
            rec3.place_root = orig_place
        after_calls = len([c for c in W3.calls("ufw") if c["argv"][:1] == ["allow"]])
        S.check("a root marker failure leaves no untracked UFW rule",
                code == 1 and after_calls == before_calls and not marker3.exists()
                and not rec3.items(), (code, out, before_calls, after_calls))

        os.environ["PK_UFW_REFUSE"] = "1"
        try:
            out = []
            code = system.install("link", root=W3.root, rec=rec3, out=out.append)
        finally:
            os.environ.pop("PK_UFW_REFUSE", None)
        S.check("a UFW add failure rolls back a newly placed marker and record",
                code == 1 and out == [system.FIREWALL_ADD_FAILED]
                and not marker3.exists() and not rec3.items(), (code, out))

    box.reset()
    with R.world() as W4:
        fake_ip(W4, f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0")
        desc = io.StringIO()
        with contextlib.redirect_stdout(desc):
            code = system.run()
    S.check("the dry run lists the link part and its marker and rule shape",
            code == 0 and "link:" in desc.getvalue() and LINK_DEST in desc.getvalue()
            and "comment pocketside:link" in desc.getvalue(), desc.getvalue()[-400:])

sys.path[0:0] = [str(SRC / "setup"), str(SRC / "service")]
import uninstall  # noqa: E402

text = uninstall.root_commands([LINK_DEST])
S.check("uninstall names system link --undo for the link marker, and no other part",
        "system link --undo" in text and "system calls --undo" not in text and "system internet --undo" not in text,
        text)

box.cleanup()
S.finish()
