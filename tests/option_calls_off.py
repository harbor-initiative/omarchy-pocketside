#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Calls switched off costs nothing: no package imported, no ready name, no state key, no guard socket, no memory file,
no log note; switching on without its system files is refused with the title sentence. Stopping the option (switching
it off or a service stop) blocks the phone in BlueZ and leaves it blocked until the option runs again or `system calls
--undo` unblocks it; no socket or bus connection is left."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402


# 1. off in the real service: no import, no ready name, no state key, no file, no log, switch on refused
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no calls option package is imported", ok and "option_calls" not in mods, mods)
    L.check("off: calls is not ready, has no state key, and the setting says off",
            bool(s) and "calls" not in s["ready"] and "calls" not in s
            and s["on"]["calls"] is False, s and (s.get("ready"), sorted(s), s.get("on")))
    L.check("off: no guard socket and no calls memory file are made",
            not (box.pocketside_run / "guard.sock").exists()
            and not (box.state_dir / "calls.json").exists()
            and not list(box.state_dir.glob(".calls.json.*")) if box.state_dir.exists() else True,
            (box.pocketside_run, box.state_dir if box.state_dir.exists() else None))
    L.check("off: no option calls note is logged", "option calls:" not in box.log(), box.log()[-300:])
    ok, text = box.command(["call", "0123abcd", "show"])
    L.check("off: a call command is refused as unknown", not ok and text == "That command wasn't understood.", text)
    before = (box.config / "settings.json").read_text()
    r = box.cli("option", "calls", "on")
    L.check("switching calls on without its system files is refused with its title and command",
            r.returncode == 1
            and r.stdout.strip() == "Calls on the phone needs its system files. Run: sudo pocketside system calls",
            (r.returncode, r.stdout))
    L.check("the refused switch writes nothing and asks no restart",
            (box.config / "settings.json").read_text() == before
            and not any("restart" in str(c) for c in box.calls("systemctl")), box.calls("systemctl"))
finally:
    box.close()

# 2. the option running and stopping: the phone is blocked on stop and left blocked until it runs again
sys.path.insert(0, str(HERE.parent / "service"))
import option_calls_bus as FB  # noqa: E402
import bus as B  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
BLUEZ = "org.bluez"
DEVICE, ADAPTER = "org.bluez.Device1", "org.bluez.Adapter1"
PROPS, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
DEV = "/org/bluez/hci0/dev_" + ADDR.replace(":", "_")
ADAPTER_PATH = "/org/bluez/hci0"


class System:
    def __init__(self):
        self.dev = {"Address": B.Variant("s", ADDR), "Paired": B.Variant("b", True),
                    "Blocked": B.Variant("b", False), "Connected": B.Variant("b", False)}
        self.adapter = {"Powered": B.Variant("b", True)}
        self.blocked_calls = []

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
            prop, value = args[1], args[2]
            self.dev[prop] = B.Variant("b", value)
            if prop == "Blocked":
                self.blocked_calls.append(value)
            return ("", [])
        if path == ADAPTER_PATH and member == "Get":
            return ("v", [self.adapter[args[1]]])
        if path == DEV and member in ("ConnectProfile", "Disconnect"):
            if member == "Disconnect":
                self.dev["Connected"] = B.Variant("b", False)
            return ("", [])
        raise B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


def empty_session(server, path, iface, member, sig, args):
    if member == "GetManagedObjects":
        return ("a{oa{sa{sv}}}", [{}])
    raise B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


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
        self.published = 0

    def locked(self):
        return self.locked_value

    def publish(self):
        self.published += 1

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def tell(self, *a):
        pass

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t


work = Path(tempfile.mkdtemp(prefix="option-calls-off-"))
root = FB.root_tree(work / "root", ADDR)
state_dir = work / "state"
run_dir = work / "run"
FB.write_calls_json(state_dir, ADDR)
common.STATE = state_dir
common.RUN = run_dir
common.EVENTS = work / "events.log"

folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_off_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_off_check"]
mod.ROOT = root

system = System()
system_server = FB.FakeBus(system.handler, name="system")
session_server = FB.FakeBus(empty_session, name="session")
os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = system_server.address
os.environ["DBUS_SESSION_BUS_ADDRESS"] = session_server.address
mod.guard_mod.shell_locked = lambda: asyncio.sleep(0, result=False)


async def wait(fn, limit=4.0):
    end = asyncio.get_running_loop().time() + limit
    while asyncio.get_running_loop().time() < end:
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.02)
    return fn()


async def main():
    svc = Svc()
    opt = mod.Option(svc)
    opt.locked_changed()
    opt.start()
    await wait(lambda: (run_dir / "guard.sock").exists() and system.dev["Blocked"].value is True)
    await wait(lambda: system.dev["Blocked"].value is False)
    L.check("the option starts, unlocks the phone's Bluetooth and has its guard socket",
            system.dev["Blocked"].value is False and (run_dir / "guard.sock").exists(),
            (system.dev["Blocked"], (run_dir / "guard.sock").exists()))
    await opt.stop()
    await wait(lambda: system.dev["Blocked"].value is True)
    await asyncio.sleep(0.1)
    L.check("break: phone left unblocked: stopping the option blocks the phone in BlueZ",
            system.dev["Blocked"].value is True, system.dev)
    L.check("stopping leaves no guard socket, no bus connection and no calls state",
            not (run_dir / "guard.sock").exists() and opt.calls.bus is None and opt.guard.bus is None
            and opt.state() == {"calls": None}, ((run_dir / "guard.sock").exists(), opt.state()))
    L.check("stopping sends no Hangup", "Hangup" not in str(system.blocked_calls))

    # it stays blocked while nothing runs
    await asyncio.sleep(0.2)
    L.check("the phone stays blocked until the option runs again", system.dev["Blocked"].value is True)

    # switched on again: unlocked again
    svc2 = Svc()
    opt2 = mod.Option(svc2)
    opt2.locked_changed()
    opt2.start()
    await wait(lambda: system.dev["Blocked"].value is False)
    L.check("switching the option on again unblocks the phone",
            system.dev["Blocked"].value is False, system.dev)
    await opt2.stop()
    await wait(lambda: system.dev["Blocked"].value is True)
    L.check("a second stop blocks it again", system.dev["Blocked"].value is True)


try:
    asyncio.run(main())
finally:
    system_server.close()
    session_server.close()
L.finish()
