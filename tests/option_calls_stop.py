#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping calls: the service stopped while a call rings, while a call is active, and while locked with a lease; and
switching the option off while a call is active. Nothing is hung up, the phone is blocked in BlueZ, the guard socket
and bus connections go, no timer or state stays, and after switching off and restarting the option is not loaded."""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import option_calls_bus as FB  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
BLUEZ = "org.bluez"
DEVICE, ADAPTER = "org.bluez.Device1", "org.bluez.Adapter1"
PROPS, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
AG = "org.pipewire.Telephony.AudioGateway1"
TRANSPORT = "org.pipewire.Telephony.AudioGatewayTransport1"
CALL = "org.pipewire.Telephony.Call1"
TELEPHONY = "org.pipewire.Telephony"
ROOT = "/org/pipewire/Telephony"
DEV = "/org/bluez/hci0/dev_" + ADDR.replace(":", "_")
ADAPTER_PATH = "/org/bluez/hci0"
AG_PATH = "/org/pipewire/Telephony/ag/1"
CALL_PATH = AG_PATH + "/call/1"


class System:
    def __init__(self):
        self.dev = self.fresh()

    def fresh(self):
        self.dev = {"Address": FB.B.Variant("s", ADDR), "Paired": FB.B.Variant("b", True),
                    "Blocked": FB.B.Variant("b", False), "Connected": FB.B.Variant("b", False)}
        self.adapter = {"Powered": FB.B.Variant("b", True)}
        return self.dev

    def handler(self, server, path, iface, member, sig, args):
        if member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [
                {"/org/bluez": {}, ADAPTER_PATH: {ADAPTER: dict(self.adapter)}, DEV: {DEVICE: dict(self.dev)}}])
        if path == "/org/freedesktop/login1" and member == "Inhibit":
            return ("h", [1000000])
        if path == DEV and member == "GetAll":
            return ("a{sv}", [dict(self.dev)])
        if path == DEV and member == "Get":
            return ("v", [self.dev[args[1]]])
        if path == DEV and member == "Set":
            self.dev[args[1]] = FB.B.Variant("b", args[2])
            return ("", [])
        if path == ADAPTER_PATH and member == "Get":
            return ("v", [self.adapter[args[1]]])
        if path == DEV and member == "ConnectProfile":
            self.dev["Connected"] = FB.B.Variant("b", True)
            return ("", [])
        if path == DEV and member == "Disconnect":
            self.dev["Connected"] = FB.B.Variant("b", False)
            return ("", [])
        raise FB.B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


class Telephony:
    def __init__(self):
        self.hangups = []

    def fresh(self, state="incoming"):
        self.hangups = []
        self.objects = {
            AG_PATH: {AG: {"Address": FB.B.Variant("s", ADDR)},
                      TRANSPORT: {"State": FB.B.Variant("s", "idle"), "RejectSCO": FB.B.Variant("b", True)}},
            CALL_PATH: {CALL: {"State": FB.B.Variant("s", state), "Name": FB.B.Variant("s", "Example Caller"),
                               "LineIdentification": FB.B.Variant("s", "555-0101")}},
        }

    def handler(self, server, path, iface, member, sig, args):
        if member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [dict(self.objects)])
        if member == "Notify":
            return ("u", [1])
        if member == "CloseNotification":
            return ("", [])
        if path in self.objects and member == "Get":
            for ifaces in self.objects[path].values():
                if args[1] in ifaces:
                    return ("v", [ifaces[args[1]]])
            raise FB.B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", args[1])
        if path in self.objects and member == "GetAll":
            return ("a{sv}", [self.objects[path].get(args[0], {})])
        if member == "Set":
            if args[0] == TRANSPORT and args[1] == "RejectSCO":
                self.objects[AG_PATH][TRANSPORT][args[1]] = FB.B.Variant("b", args[2])
                return ("", [])
            raise FB.B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", args[1])
        if member == "Hangup":
            self.hangups.append(path)
            return ("", [])
        raise FB.B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


class Alerts:
    def popup(self, *a):
        pass

    def close(self, *a):
        pass

    def show_panel(self):
        return True


class Svc:
    def __init__(self):
        self.locked_value = False
        self.alerts = Alerts()
        self.tasks = set()

    def locked(self):
        return self.locked_value

    def publish(self):
        pass

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def tell(self, *a):
        pass

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t


# ---------- the option part on its own, for the three states
sys.path.insert(0, str(HERE.parent / "service"))
import bus as B  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="option-calls-stop-"))
root = FB.root_tree(work / "root", ADDR)
state_dir = work / "state"
run_dir = work / "run"
FB.write_calls_json(state_dir, ADDR)
common.STATE = state_dir
common.RUN = run_dir
common.EVENTS = work / "events.log"

folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_stop_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_stop_check"]
mod.ROOT = root
mod.guard_mod.shell_locked = lambda: asyncio.sleep(0, result=False)


async def wait(fn, limit=4.0):
    end = asyncio.get_running_loop().time() + limit
    while asyncio.get_running_loop().time() < end:
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.02)
    return fn()


async def part_stop(state, locked_with_lease=False):
    system = System()
    tele = Telephony()
    tele.fresh(state)
    ss = FB.FakeBus(system.handler, name="system")
    ts = FB.FakeBus(tele.handler, name="session")
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = ss.address
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = ts.address
    try:
        svc = Svc()
        opt = mod.Option(svc)
        opt.locked_changed()
        opt.start()
        await wait(lambda: (run_dir / "guard.sock").exists() and system.dev["Blocked"].value is False)
        if state == "incoming":
            tele.fresh("incoming")
            ts.signal(ROOT, OBJECTS, "InterfacesAdded", "oa{sa{sv}}", CALL_PATH,
                      {CALL: dict(tele.objects[CALL_PATH][CALL])})
            await wait(lambda: opt.calls.state() is not None and opt.calls.state()["state"] == "ringing")
        elif state == "active":
            await wait(lambda: opt.calls.state() is not None)
        lease_w = None
        if locked_with_lease:
            r, w = await asyncio.open_unix_connection(str(run_dir / "guard.sock"))
            w.write(b"lease\n")
            await w.drain()
            line = (await asyncio.wait_for(r.readline(), 2)).decode().strip()
            lease_w = w
            await wait(lambda: opt.calls.state() is not None)
            svc.locked_value = True
            opt.locked_changed()
            await asyncio.sleep(0.15)
            L.check("locked with a lease the phone stays open for the lease",
                    system.dev["Blocked"].value is False, system.dev)
        await opt.stop()
        await wait(lambda: system.dev["Blocked"].value is True)
        await asyncio.sleep(0.1)
        L.check(f"break: phone left unblocked / a hang-up sent on stop ({state}"
                + (" locked with lease" if locked_with_lease else "") + ")",
                system.dev["Blocked"].value is True and not tele.hangups,
                (system.dev, tele.hangups))
        if lease_w is not None:
            lease_w.close()
            await lease_w.wait_closed()
        L.check(f"break: a timer or child or state left after stop ({state}"
                + (" locked with lease" if locked_with_lease else "") + ")",
                not (run_dir / "guard.sock").exists() and opt.calls.bus is None and opt.guard.bus is None
                and opt.calls.timer is None and opt.state() == {"calls": None}
                and not [t for t in svc.tasks if not t.done()],
                ((run_dir / "guard.sock").exists(), opt.calls.bus, opt.guard.bus, opt.calls.timer, opt.state()))
    finally:
        ss.close()
        ts.close()


async def part_main():
    await part_stop("incoming")
    await part_stop("active")
    await part_stop("incoming", locked_with_lease=True)


asyncio.run(part_main())

# ---------- the real service: stop while ringing, and switch off while active then restart
session = Telephony()
system = System()
tele_server = FB.FakeBus(session.handler, name="session")
system_server = FB.FakeBus(system.handler, name="system")
box_work = Path(tempfile.mkdtemp(prefix="option-calls-stop-svc-"))
options_top = FB.options_with_root(box_work, root)
try:
    session.fresh("incoming")
    box = L.Box(settings={"on": {"calls": True}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                patch={"parts.OPTIONS_DIR": str(options_top)})
    box.env["DBUS_SESSION_BUS_ADDRESS"] = tele_server.address
    box.env["DBUS_SYSTEM_BUS_ADDRESS"] = system_server.address
    FB.write_calls_json(box.state_dir, ADDR)
    box.start()
    try:
        s = box.wait_state(lambda s: "calls" in (s.get("ready") or []), 10)
        L.check("the service starts with calls ready when its system files and buses are there", bool(s),
                box.state() and box.state().get("ready"))
        box.command(["locked", "no"])
        await_sync = L.until(5, lambda: system.dev["Blocked"].value is False)
        L.check("unlocking unblocks the phone in the service", bool(await_sync), system.dev)
        session.fresh("incoming")
        s = box.wait_state(lambda s: isinstance(s.get("calls"), dict) and s["calls"].get("state") == "ringing", 5)
        L.check("a ringing call stands in the service state", bool(s),
                box.state() and box.state().get("calls"))
        started = time.monotonic()
        box.stop()
        took = time.monotonic() - started
        L.check("break: the service stop while ringing ends within 5 s", took < 5.0, round(took, 2))
        L.check("break: phone left unblocked / a hang-up sent on service stop while ringing",
                system.dev["Blocked"].value is True and not session.hangups,
                (system.dev, session.hangups))
        L.check("the service stop leaves no guard socket and no state file",
                not (box.pocketside_run / "guard.sock").exists()
                and not (box.pocketside_run / "state.json").exists(), box.pocketside_run)
    finally:
        box.close()

    session.fresh("active")
    box = L.Box(settings={"on": {"calls": True}},
                stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                patch={"parts.OPTIONS_DIR": str(options_top)})
    box.env["DBUS_SESSION_BUS_ADDRESS"] = tele_server.address
    box.env["DBUS_SYSTEM_BUS_ADDRESS"] = system_server.address
    FB.write_calls_json(box.state_dir, ADDR)
    box.start()
    try:
        s = box.wait_state(lambda s: "calls" in (s.get("ready") or []), 10)
        box.command(["locked", "no"])
        L.until(5, lambda: system.dev["Blocked"].value is False)
        s = box.wait_state(lambda s: isinstance(s.get("calls"), dict) and s["calls"].get("state") == "active", 5)
        L.check("an active call stands in the service state before the switch", bool(s),
                box.state() and box.state().get("calls"))
        r = box.cli("option", "calls", "off")
        L.check("switching calls off while a call is active is accepted and says it restarts",
                r.returncode == 0 and "calls is off" in r.stdout and "restarting" in r.stdout,
                (r.returncode, r.stdout))
        L.check("the setting is written off",
                json.loads((box.config / "settings.json").read_text())["on"]["calls"] is False)
        L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
        box.stop()
        L.check("break: phone left unblocked / a hang-up sent when switching off while active",
                system.dev["Blocked"].value is True and not session.hangups,
                (system.dev, session.hangups))
        box.start()
        s = box.wait_state(lambda s: s.get("ready") is not None, 8)
        ok, mods = box.command(["modules"])
        L.check("after switching off and restarting calls is not loaded, not ready and has no state key",
                bool(s) and "option_calls" not in mods and "calls" not in s["ready"] and "calls" not in s,
                (s and s.get("ready"), mods))
    finally:
        box.close()
finally:
    tele_server.close()
    system_server.close()
L.finish()
