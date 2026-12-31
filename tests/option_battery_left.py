#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""You left your phone: the home Wi-Fi is learned after 10 minutes with the phone on it, and 3 minutes after the
computer moves to another network whose scan does not show the phone's network, with the phone still on it, the
pop-up says "Your phone is still at NAME." once for each trip. It waits while the computer is locked or Do Not
Disturb is on, and is shown later only if still true; waking or unlocking starts the 3 minutes again; nothing is
said on a cable, without the phone's own answer, from a lost link, or without our own network in the scan; the name
appears only in the pop-up, cleaned and at most 64 characters, never in a log, memory, state or bridge request.
Uses stand-ins for nmcli (refusing other arguments) and for the bridge; the wait constants are shortened."""
import asyncio
import hashlib
import hmac
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="option-battery-left-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(work / sub)
    bin_dir = work / "bin"
    bin_dir.mkdir()
    state_file = work / "nmcli.json"
    call_log = work / "nmcli.calls"
    os.environ["PK_BATTERY_NMCLI_STATE"] = str(state_file)
    os.environ["PK_BATTERY_NMCLI_LOG"] = str(call_log)
    os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    nmcli = bin_dir / "nmcli"
    nmcli.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["PK_BATTERY_NMCLI_LOG"], "a") as f:
    f.write(json.dumps(args) + "\\n")
with open(os.environ["PK_BATTERY_NMCLI_STATE"]) as f:
    st = json.load(f)
if args == ["-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active"]:
    if st.get("fail_active"):
        sys.exit(1)
    sys.stdout.write("".join(x + "\\n" for x in st.get("active", [])))
    sys.exit(0)
if len(args) == 10 and args[0:7] == ["-t", "-f", "IN-USE,SSID", "dev", "wifi", "list", "ifname"]:
    if args[8] == "--rescan" and args[9] == "no":
        if st.get("fail_list"):
            sys.exit(1)
        sys.stdout.write("".join(x + "\\n" for x in st.get("inuse", [])))
        sys.exit(0)
if len(args) == 10 and args[0:7] == ["-t", "-f", "SSID", "dev", "wifi", "list", "ifname"]:
    if args[8:] == ["--rescan", "yes"]:
        if st.get("fail_scan"):
            sys.exit(1)
        sys.stdout.write("".join(x + "\\n" for x in st.get("scan", [])))
        sys.exit(0)
sys.stderr.write("nmcli stand-in refuses these arguments\\n")
sys.exit(2)
''')
    nmcli.chmod(0o755)
    sys.path.insert(0, str(L.SERVICE))
    spec = importlib.util.spec_from_file_location("option_battery_left_unit",
                                                  L.SRC / "options" / "battery" / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["option_battery_left_unit"] = mod
    spec.loader.exec_module(mod)
    import common  # noqa: E402

    L.check("the stand-in nmcli is the program the option found", mod.NMCLI == str(nmcli), mod.NMCLI)
    mod.JOINED, mod.AWAY, mod.HELD = 0.12, 0.22, 0.12

    def set_net(name, scan=None, active=None, inuse=None):
        rows = active if active is not None else [f"{name}:802-11-wireless:wlan0"]
        inuse_rows = inuse if inuse is not None else [f"*:{name}"]
        state = {"active": rows, "inuse": inuse_rows, "scan": list(scan if scan is not None else [name])}
        state_file.write_text(json.dumps(state))

    def calls():
        return [json.loads(x) for x in call_log.read_text().splitlines()] if call_log.exists() else []

    ALLOWED = [
        ["-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active"],
        ["-t", "-f", "IN-USE,SSID", "dev", "wifi", "list", "ifname", "wlan0", "--rescan", "no"],
        ["-t", "-f", "SSID", "dev", "wifi", "list", "ifname", "wlan0", "--rescan", "yes"],
    ]

    class Alerts:
        def __init__(self):
            self.cards = []

        def popup(self, key, body, buttons):
            self.cards.append({"key": key, "body": body, "buttons": buttons})

    class Alerting:
        def __init__(self, svc):
            self.svc = svc
            self.tell = True
            self.app = False

        def may_tell(self):
            return self.svc.lock is False and self.tell

        def connected(self):
            return self.app

    class Link:
        def __init__(self, svc):
            self.svc = svc
            self.up = True
            self.can = {"bridge": frozenset(["wifi-mark"]), "app": frozenset()}
            self.requests = []
            self.answer = True
            self.phone_ssid = "HomeNet"

        def connected(self):
            return self.up

        async def request(self, do, limit=None, utf8=False, **kw):
            self.requests.append((do, dict(kw)))
            if do != "wifi-mark":
                return {"ok": False, "error": "unknown_verb"}
            if not self.answer or not self.up:
                return None
            key = kw.get("key")
            if "wifi-mark" not in self.can["bridge"] or not isinstance(key, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", key):
                return {"ok": False, "error": "bad_argument"}
            if self.phone_ssid is None:
                return {"ok": True, "mark": None}
            mark = hmac.new(bytes.fromhex(key), self.phone_ssid.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
            return {"ok": True, "mark": mark}

    class Svc:
        def __init__(self):
            self.lock = False
            self.alerts = Alerts()
            self.link = Link(self)
            self.alerting = Alerting(self)
            self.tasks = set()
            self.published = 0

        def part(self, name):
            return {"alerts": self.alerts, "alerting": self.alerting}.get(name)

        def locked(self):
            return self.lock

        def spawn(self, coro):
            t = asyncio.get_running_loop().create_task(coro)
            self.tasks.add(t)
            t.add_done_callback(self.tasks.discard)
            return t

        def publish(self):
            self.published += 1

    async def settle(svc, limit=1.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            await asyncio.sleep(0.01)
            if not svc.tasks:
                return
        if svc.tasks:
            await asyncio.gather(*list(svc.tasks), return_exceptions=True)

    async def wait(pred, limit=2.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if pred():
                return True
            await asyncio.sleep(0.02)
        return bool(pred())

    def fresh():
        svc = Svc()
        return svc, mod.Option(svc)

    async def join_home(o, svc, name="HomeNet"):
        set_net(name)
        svc.link.phone_ssid = name
        o.start()
        await wait(lambda: o.home == name, 2.0)
        await settle(svc)

    async def move_to(o, svc, name, scan=None, phone_ssid="HomeNet"):
        set_net(name, scan=scan if scan is not None else [name, "Other"])
        svc.link.phone_ssid = phone_ssid
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == name, 2.0)
        await settle(svc)

    async def main():
        # 1. happy path, once for each trip, and the name only in the pop-up
        svc, o = fresh()
        await join_home(o, svc)
        L.check("10 minutes on the home Wi-Fi with the phone on it learns the home network",
                o.home == "HomeNet", o.home)
        L.check("the bridge is asked wifi-mark with a 64 hex key only",
                bool(svc.link.requests) and all(do == "wifi-mark" and set(kw) == {"key"}
                                                and re.fullmatch(r"[0-9a-f]{64}", kw["key"])
                                                for do, kw in svc.link.requests),
                svc.link.requests)
        L.check("each part makes a new key", o.mark_key != mod.Option(Svc()).mark_key)
        await move_to(o, svc, "Cafe")
        L.check("3 minutes on another Wi-Fi, phone still on the home one, not in the scan: one notice",
                bool(await wait(lambda: len(svc.alerts.cards) == 1, 2.0)) and
                svc.alerts.cards[0]["body"] == "Your phone is still at HomeNet." and
                svc.alerts.cards[0]["key"] == "battery:left", svc.alerts.cards)
        events = (common.STATE / "events.log").read_text() if (common.STATE / "events.log").exists() else ""
        L.check("the log has option battery: told left", "option battery: told left" in events, events[-300:])
        L.check("the network name and the key are in no log, memory, state or request",
                "Cafe" not in events and "HomeNet" not in events and o.mark_key not in events
                and not ((common.STATE / "battery.json").exists()
                         and any(x in (common.STATE / "battery.json").read_text() for x in ("Cafe", "HomeNet")))
                and all("Cafe" not in json.dumps(kw) and "HomeNet" not in json.dumps(kw)
                        for _, kw in svc.link.requests),
                events[-300:])
        L.check("every nmcli call uses only the fixed read arguments",
                all(c in ALLOWED for c in calls()) and not any("Cafe" in json.dumps(c) for c in calls()), calls())
        await o.check_left()
        o.network_changed()
        await settle(svc)
        await asyncio.sleep(0.05)
        L.check("told twice on one trip: a second check or network event says nothing more",
                len(svc.alerts.cards) == 1, svc.alerts.cards)
        set_net("HomeNet")
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == "HomeNet", 2.0)
        await settle(svc)
        L.check("back on the home network the trip is over", o.gone is False, (o.gone, o.wifi))
        await move_to(o, svc, "Cafe")
        L.check("another trip says it once again",
                bool(await wait(lambda: len(svc.alerts.cards) == 2, 2.0)), svc.alerts.cards)
        await o.stop()

        # 2. the name is cleaned and at most 64 characters
        svc, o = fresh()
        raw = "Example\u202eNet " + "x" * 70
        set_net(raw)
        svc.link.phone_ssid = raw
        o.start()
        L.check("the home network with unusual characters is learned", bool(await wait(lambda: o.home == raw, 2.0)),
                o.home)
        await move_to(o, svc, "Cafe", scan=["Cafe", "Other"], phone_ssid=raw)
        await wait(lambda: len(svc.alerts.cards) == 1, 2.0)
        cleaned = "".join(c for c in raw if c == " " or not mod._unseen(c))[:64]
        body = svc.alerts.cards[0]["body"] if svc.alerts.cards else None
        L.check("the name in the pop-up is cleaned of the direction mark and cut to 64 characters",
                body == f"Your phone is still at {cleaned[:64]}.",
                (body, f"Your phone is still at {cleaned[:64]}."))
        L.check("the raw name is in no log or pop-up", raw not in (common.STATE / "events.log").read_text()
                and raw not in (body or ""), body)
        await o.stop()

        # 3. locked: nothing is told; unlocking starts the 3 minutes again; a pending one waits and is rechecked
        svc, o = fresh()
        await join_home(o, svc)
        await move_to(o, svc, "Cafe")
        svc.lock = True
        o.locked_changed()
        await asyncio.sleep(0.35)
        await settle(svc)
        L.check("told while locked: no notice while the computer is locked", not svc.alerts.cards, svc.alerts.cards)
        await o.check_left()
        L.check("told while locked: a direct check while locked also says nothing", not svc.alerts.cards)
        svc.lock = False
        o.locked_changed()
        L.check("unlocking on another network starts the 3 minutes again and then tells",
                bool(await wait(lambda: len(svc.alerts.cards) == 1, 2.0)), svc.alerts.cards)
        # back home, then away with Do Not Disturb on: the notice waits and is shown when DND ends
        set_net("HomeNet")
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == "HomeNet", 2.0)
        await settle(svc)
        set_net("Cafe", scan=["Cafe", "Other"])
        svc.link.phone_ssid = "HomeNet"
        svc.alerting.tell = False
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == "Cafe", 2.0)
        await settle(svc)
        L.check("the notice waits while Do Not Disturb is on",
                bool(await wait(lambda: "left" in o.pending, 2.0)) and len(svc.alerts.cards) == 1,
                (svc.alerts.cards, o.pending))
        svc.alerting.tell = True
        o.dnd_changed(False)
        L.check("when Do Not Disturb ends while still true, the waiting notice is shown",
                bool(await wait(lambda: len(svc.alerts.cards) == 2, 2.0)), svc.alerts.cards)
        # a waiting notice whose condition is no longer true is not shown
        set_net("HomeNet")
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == "HomeNet", 2.0)
        await settle(svc)
        set_net("Cafe", scan=["Cafe", "Other"])
        svc.link.phone_ssid = "HomeNet"
        svc.alerting.tell = False
        o.network_changed()
        await wait(lambda: o.wifi is not None and o.wifi[0] == "Cafe", 2.0)
        await settle(svc)
        await wait(lambda: "left" in o.pending, 2.0)
        svc.link.phone_ssid = "Cafe"                    # the phone is now on the same network
        svc.alerting.tell = True
        o.dnd_changed(False)
        await settle(svc)
        await asyncio.sleep(0.05)
        L.check("a waiting notice whose condition stopped being true is not shown",
                len(svc.alerts.cards) == 2 and "left" not in o.pending, (svc.alerts.cards, o.pending))
        await o.stop()

        # 4. waking starts the 3 minutes again
        svc, o = fresh()
        mod.AWAY = 0.6
        await join_home(o, svc)
        await move_to(o, svc, "Cafe")
        await asyncio.sleep(0.35)
        o.woke()                                         # re-arms from now
        await asyncio.sleep(0.35)
        L.check("waking on another network starts the 3 minutes again: not yet told",
                not svc.alerts.cards, svc.alerts.cards)
        L.check("after the new 3 minutes it is told", bool(await wait(lambda: len(svc.alerts.cards) == 1, 2.0)),
                svc.alerts.cards)
        await o.stop()
        mod.AWAY = 0.22

        # 5. a lost link tells nothing, and the question is asked again when the phone is back
        svc, o = fresh()
        await join_home(o, svc)
        await move_to(o, svc, "Cafe")
        svc.link.up = False
        svc.link.can = {"bridge": frozenset(), "app": frozenset()}
        o.disconnected("bridge")
        L.check("the left question runs while the link is lost",
                bool(await wait(lambda: o.ask_left is True, 2.0)), o.ask_left)
        L.check("told from a lost link: no notice while the phone is away", not svc.alerts.cards,
                svc.alerts.cards)
        svc.link.up = True
        svc.link.can = {"bridge": frozenset(["wifi-mark"]), "app": frozenset()}
        o.connected("bridge")
        L.check("when the phone is back it is asked again and told", bool(await wait(lambda: len(svc.alerts.cards) == 1, 2.0)),
                svc.alerts.cards)
        await o.stop()

        # 6. nothing on a cable, on the phone's hotspot, without our network in the scan, or without an answer
        svc, o = fresh()
        set_net("cable", active=["cable:802-3-ethernet:eth0"], inuse=[])
        o.start()
        await asyncio.sleep(0.25)
        await settle(svc)
        L.check("on a cable: no notice and no timers", not svc.alerts.cards and o.wifi is None,
                (o.wifi, o.pending, svc.alerts.cards))
        await o.stop()

        svc, o = fresh()
        set_net("HomeNet")
        svc.link.phone_ssid = None                      # the phone's own hotspot or no Wi-Fi: no mark
        o.start()
        await wait(lambda: len(svc.link.requests) >= 1, 2.0)
        await settle(svc)
        L.check("the phone on its own hotspot gives no mark: no home network and no notice",
                o.home is None and not svc.alerts.cards, (o.home, svc.alerts.cards))
        await o.stop()

        for label, scan in (("a scan without our own network", ["Other"]),
                            ("a scan that still shows the home network", ["Cafe", "HomeNet"]),
                            ("a scan that failed", None)):
            svc, o = fresh()
            await join_home(o, svc)
            set_net("Cafe", scan=scan or [])
            if label == "a scan that failed":
                st = json.loads(state_file.read_text())
                st["fail_scan"] = True
                state_file.write_text(json.dumps(st))
            svc.link.phone_ssid = "HomeNet"
            scans = sum(1 for c in calls() if c == ALLOWED[2])
            o.network_changed()
            await wait(lambda: o.wifi is not None and o.wifi[0] == "Cafe", 2.0)
            await wait(lambda: sum(1 for c in calls() if c == ALLOWED[2]) > scans, 2.0)
            await settle(svc)
            L.check(f"{label}: nothing is said", not svc.alerts.cards, svc.alerts.cards)
            await o.stop()

        # no answer from the phone when it was to be asked: asked again when it is back
        svc, o = fresh()
        set_net("HomeNet")
        svc.link.phone_ssid = "HomeNet"
        svc.link.answer = False
        o.start()
        L.check("no answer when the home network was to be learned: nothing, and asked again later",
                bool(await wait(lambda: o.ask_home is True, 2.0)) and o.home is None and not svc.alerts.cards,
                (o.home, o.ask_home))
        svc.link.answer = True
        o.connected("bridge")
        L.check("when the phone answers, the home network is learned", bool(await wait(lambda: o.home == "HomeNet", 2.0)),
                o.home)
        await o.stop()

    asyncio.run(main())
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
