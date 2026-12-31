#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: internet is not imported, not ready, has no state key, takes no command and makes no file.
A phone below API 34 marks internet impossible (even with phone false) and switching on says so. The option loads
without ping or avahi-browse on PATH (they are not its programs) and without its system files is not ready."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "internet", "title": "Phone internet",
    "says": "Uses your phone's hotspot on this computer when there is no network. It needs Tailscale and the system files this option asks for.",
    "phone": False, "app": False, "needs": [],
    "programs": ["nmcli", "bluetoothctl", "iw", "curl", "ip", "tailscale"],
    "packages": ["networkmanager", "bluez-utils", "iw", "curl", "iproute2", "tailscale"],
    "android": [34, 37], "root": True, "bar": ["Tile", "Card", "Glyph", "Row"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "internet" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: internet's package is not imported", not (ok and "option_internet" in mods), mods)
    L.check("off: not ready, no state key, the switch says off",
            bool(s) and "internet" not in s["ready"] and "internet" not in s
            and s["on"]["internet"] is False, s and (s.get("ready"), s.get("on"), sorted(s)))
    r = box.cli("internet", "phone")
    L.check("off: internet's command is not taken",
            r.returncode == 1 and r.stdout.strip() == "That command wasn't understood.",
            (r.returncode, r.stdout))
    L.check("off: no file or folder of its own is made",
            not (box.state_dir / "internet.json").exists()
            and not (box.pocketside_run / "internet").exists()
            and not (box.dir / "cache" / "pocketside" / "internet").exists(),
            sorted(p.name for p in box.state_dir.iterdir()) if box.state_dir.exists() else None)
    L.check("off: no option internet note or child is logged",
            "option internet:" not in box.log() and "internet-arm" not in box.log(), box.log()[-300:])
    L.check("off: no D-Bus notification is sent by it",
            not (box.fake_dir / "notify.log").exists(), box.fake_dir)
finally:
    box.close()


# A phone below API 34: impossible even though phone is false; switch on is refused with the option's sentence.
def greeting(box, level):
    p = L.Peer(box)
    answer = p.answer

    def said(m):
        r = answer(m)
        if r and m.get("do") == "hello":
            r["sdk"] = level
        return r
    p.answer = said
    return p.dial()


box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    box.cli("locked", "no")
    L.check("below-34: the service is up", bool(box.wait_state(lambda s: s.get("ready") is not None, 8)))
    peer = greeting(box, 33)
    try:
        s = box.wait_state(lambda s: "internet" in s.get("impossible", []), 8)
        L.check("break: a phone below API 34 marks internet impossible even with phone false",
                bool(s) and "internet" in s.get("impossible", []),
                (box.state() or {}).get("impossible"))
        r = box.cli("option", "internet", "on")
        L.check("break: switching internet on below 34 is refused with the option's sentence",
                r.returncode == 1 and r.stdout.strip() == "internet isn't possible on this phone.",
                (r.returncode, r.stdout))
        L.check("below-34: the switch stays off", not ((box.state() or {}).get("on") or {}).get("internet"))
    finally:
        peer.close()
finally:
    box.close()


# Loads with only its own programs on PATH (no ping, no avahi-browse): not broken; without system files not ready.
tmp = Path(tempfile.mkdtemp(prefix="option-internet-path-"))
try:
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    for name in ("nmcli", "bluetoothctl", "iw", "curl", "ip", "tailscale"):
        p = bin_dir / name
        if name == "tailscale":
            p.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"BackendState":"Running","Self":{"TailscaleIPs":["127.0.0.1"]}}\'\n')
        else:
            p.write_text("#!/bin/sh\nexit 0\n")
        p.chmod(0o755)
    box = L.Box(settings={"on": {"internet": True}}, env={"PATH": str(bin_dir)},
                stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
    try:
        box.cli("locked", "no")
        s = box.wait_state(lambda s: s.get("on", {}).get("internet") is True
                           and s.get("needs") is not None and "internet" not in s.get("ready", []), 8)
        L.check("break: with no ping or avahi-browse on PATH, internet is not broken",
                bool(s) and "internet" not in s.get("broken", []),
                s and (s.get("broken"), s.get("needs")))
        L.check("without its system files: not ready and needs internet_system_missing",
                bool(s) and "internet" not in s["ready"]
                and (s.get("needs") or {}).get("code") == "internet_system_missing"
                and (s.get("needs") or {}).get("text")
                == "Internet isn't set up on this computer: its network files are missing.",
                s and s.get("needs"))
        r = box.cli("option", "internet", "on")
        L.check("switching on without system files is refused by the title and sudo sentence",
                r.returncode == 1
                and r.stdout.strip() == "Phone internet needs its system files. Run: sudo pocketside system internet",
                (r.returncode, r.stdout))
    finally:
        box.close()
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

L.finish()
