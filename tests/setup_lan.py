#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""LAN transport setup: the interactive transport question chooses LAN and skips Tailscale, a missing LAN address
fails in one sentence, the helper's config gets the first LAN address, and the stored setting works without asking."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

LAN_IP = "192.168.50.2"
SETTINGS = ".config/pocketside/settings.json"

box = B.SetupBox()
src = box.src


def fake_ip(text):
    path = box.bin / "ip"
    path.write_text("#!/bin/sh\nprintf '%s\\n' " + "'" + text + "'" + "\n")
    path.chmod(0o755)


LAN_LINE = f"3: wlan0    inet {LAN_IP}/24 brd 192.168.50.255 scope global wlan0"
LO_LINE = "1: lo    inet 127.0.0.1/8 scope host lo"

# 1. interactive question: typing lan chooses LAN, stores it, and computer needs no Tailscale
box.fresh()
fake_ip(LAN_LINE)
box.computer(tailscale="Stopped")
code, text = B.child(src, "computer", 0, stdin="\nlan\n", tty=True)
data = json.loads((box.home / SETTINGS).read_text()) if (box.home / SETTINGS).exists() else {}
S.check("transport question: asked in a terminal, before the Tailscale check", code == 0
        and "reach this computer? Enter for Tailscale" in text and "Using this local network" in text,
        text.strip()[-400:])
S.check("LAN chosen: stored in settings as link=lan", data.get("link") == "lan", data)
S.check("LAN chosen: Tailscale off on this computer is not an error", "Tailscale is off on this computer" not in text)

# 2. LAN with no usable address: safe sentence, no script or unit changed
box.fresh()
fake_ip(LO_LINE)
(box.home / ".config" / "pocketside").mkdir(parents=True)
(box.home / SETTINGS).write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
box.computer(tailscale="Stopped")
code, text = B.child(src, "computer", 0, stdin="")
S.check("LAN with no address: refused with the safe sentence",
        code != 0 and "no local network address" in text, text.strip()[-300:])

# 3. full LAN run: Tailscale is skipped, phone Tailscale is not checked, helper gets the LAN host
box.fresh()
fake_ip(LAN_LINE)
box.phone_set(pairing=[{"address": "192.0.2.10:37003"}], tailscale_on=False, tailscale_app=False)
box.computer(tailscale="Stopped")
(box.home / ".config" / "pocketside").mkdir(parents=True)
(box.home / SETTINGS).write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
code, text = B.child(src, "", 0, stdin="123456\n\nn\n")
S.check("full LAN run finishes without Tailscale on either side", code == 0 and "Pocketside is ready" in text
        and "Tailscale is off on your phone" not in text and "Tailscale is off on this computer" not in text,
        text.strip()[-500:])
config = box.stand / "files" / "config"
S.check("bridge config host is the first LAN address, port kept", config.is_file()
        and f"host={LAN_IP}\n" in config.read_text() and "port=47561\n" in config.read_text(),
        config.read_text() if config.exists() else "(missing)")

# 4. --auto and non-terminal use the stored setting; default without a key is Tailscale
sys.path[0:0] = [str(src / "setup"), str(src / "service")]
import common  # noqa: E402
import settings  # noqa: E402
import setup as SU  # noqa: E402

settings.FILE = box.home / ".config" / "pocketside" / "settings.json"
settings.FILE.write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
S.check("stored link=lan is read by link_mode", SU.link_mode() == "lan")
settings.FILE.write_text(json.dumps({"v": 1}) + "\n")
S.check("missing link key defaults to Tailscale", SU.link_mode() == "tailscale")
S.check("--auto chooses the stored default without asking", SU.choose_link(SU.Ctx(True, lambda x: None, False))
        == "tailscale")


class FakeRecord:
    def __init__(self):
        self._items = []

    def items(self):
        return list(self._items)

    def add(self, *a, **k):
        self._items.append(a)


class FakePhone:
    def __init__(self):
        self.given = {"listener", "battery", "notifications"}

    def has(self, right):
        return right in self.given

    def give(self, right):
        if right == "local_network":
            return False
        self.given.add(right)
        return True


settings.FILE.write_text(json.dumps({"v": 1, "link": "lan"}) + "\n")
said = []
c = SU.Ctx(False, said.append, False)
c.rec = FakeRecord()
SU.app_rights(c, FakePhone())
S.check("LAN app rights ask for local_network and print the exact taps when refused",
        c.refused_rights == ["local_network"]
        and any(SU.phone.TAPS["local_network"] in x for x in said), (c.refused_rights, said))

box.cleanup()
S.finish()
