#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The Bluetooth guard over a stand-in system D-Bus (BlueZ and logind): the address comes from STATE/calls.json only,
start blocks the phone first, unknown and locked and asleep block, unlock unblocks and connects the HFP profile,
another device's path is never touched, the lease socket is 600 and lasts 90 s then cools 60 s, closing the lease
connection gives it back, sleep blocks and lets the sleep inhibitor go, a refused lock-screen answer keeps it blocked,
the connect waits, set_blocked/read_device, and no address in any output or note."""
import asyncio
import os
import stat
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import option_calls_bus as FB  # noqa: E402
import bus as B  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
OTHER = "AA:BB:CC:DD:EE:02"
BLUEZ = "org.bluez"
DEVICE, ADAPTER = "org.bluez.Device1", "org.bluez.Adapter1"
PROPS, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
LOGIN, MANAGER = "org.freedesktop.login1", "org.freedesktop.login1.Manager"
HFP_AG = "0000111f-0000-1000-8000-00805f9b34fb"
DEV_OUR = "/org/bluez/hci0/dev_" + ADDR.replace(":", "_")
DEV_OTHER = "/org/bluez/hci0/dev_" + OTHER.replace(":", "_")
ADAPTER_PATH = "/org/bluez/hci0"


class BlueZ:
    def __init__(self):
        self.devices = {
            DEV_OUR: {"Address": B.Variant("s", ADDR), "Paired": B.Variant("b", True),
                      "Blocked": B.Variant("b", False), "Connected": B.Variant("b", False)},
            DEV_OTHER: {"Address": B.Variant("s", OTHER), "Paired": B.Variant("b", True),
                        "Blocked": B.Variant("b", False), "Connected": B.Variant("b", False)},
        }
        self.adapter = {"Powered": B.Variant("b", True)}
        self.methods = []        # (path, member, args)
        self.inhibit = []
        self.connect_refuse = False
        self.connects = 0

    def objects(self):
        return {
            "/org/bluez": {},
            ADAPTER_PATH: {ADAPTER: dict(self.adapter)},
            DEV_OUR: {DEVICE: dict(self.devices[DEV_OUR])},
            DEV_OTHER: {DEVICE: dict(self.devices[DEV_OTHER])},
        }

    def device(self, path):
        return self.devices[path]

    def handler(self, server, path, iface, member, sig, args):
        self.methods.append((path, member, args))
        if member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [self.objects()])
        if path == "/org/freedesktop/login1" and member == "Inhibit":
            self.inhibit.append((sig, list(args)))
            return ("h", [1000000])
        if path in self.devices and member == "GetAll":
            return ("a{sv}", [dict(self.devices[path])])
        if path in self.devices and member == "Get":
            iface, prop = args
            if prop in self.devices[path]:
                return ("v", [self.devices[path][prop]])
            raise B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", prop)
        if path in self.devices and member == "Set":
            iface, prop, value = args
            if prop not in ("Blocked",):
                raise B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", prop)
            self.devices[path][prop] = B.Variant("b", value)
            server.signal(path, PROPS, "PropertiesChanged", "sa{sv}", DEVICE, {prop: B.Variant("b", value)})
            return ("", [])
        if path == ADAPTER_PATH and member == "Get":
            prop = args[1]
            if prop in self.adapter:
                return ("v", [self.adapter[prop]])
            raise B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", prop)
        if path in self.devices and member == "ConnectProfile":
            if args[0] != HFP_AG:
                raise B.DBusError("org.bluez.Error.InvalidArguments", "profile")
            self.connects += 1
            if self.connect_refuse:
                raise B.DBusError("org.bluez.Error.Failed", "out of range")
            self.devices[path]["Connected"] = B.Variant("b", True)
            server.signal(path, PROPS, "PropertiesChanged", "sa{sv}", DEVICE,
                          {"Connected": B.Variant("b", True)})
            return ("", [])
        if path in self.devices and member == "Disconnect":
            self.devices[path]["Connected"] = B.Variant("b", False)
            server.signal(path, PROPS, "PropertiesChanged", "sa{sv}", DEVICE,
                          {"Connected": B.Variant("b", False)})
            return ("", [])
        raise B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


work = Path(tempfile.mkdtemp(prefix="option-calls-guard-"))
state_dir = work / "state"
root = FB.root_tree(work / "root", ADDR)
FB.write_calls_json(state_dir, ADDR)
common.STATE = state_dir
common.RUN = work / "run"
common.EVENTS = work / "events.log"

folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_guard_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_guard_check"]
guard_mod = mod.guard_mod
notes = []
blue = BlueZ()
server = FB.FakeBus(blue.handler, name="system")


def make_guard(probe=None, times=None, root_dir=None, address=ADDR):
    return guard_mod.Guard(address=address, run_dir=work / ("run-%s" % len(notes)) if False else work / "run",
                           system=server.address, probe=probe, note=notes.append, times=times,
                           root=root_dir if root_dir is not None else root)


async def wait(fn, limit=4.0):
    end = asyncio.get_running_loop().time() + limit
    while asyncio.get_running_loop().time() < end:
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.02)
    return fn()


async def main():
    # 1. no calls.json: no address, no bus connection, no socket, no fallback
    saved = state_dir / "calls.json"
    saved.unlink()
    g = make_guard(probe=lambda: asyncio.sleep(0, result=False), address=None)
    started = await g.start()
    L.check("without calls.json the guard does not start, opens no socket and runs no fallback",
            started is False and not (work / "run" / "guard.sock").exists() and g.problem == "no_phone"
            and g.rule_missing is True, (started, g.problem, g.rule_missing))
    FB.write_calls_json(state_dir, ADDR)

    # 2. the timer values and the connect waits
    L.check("the guard's times are as documented: waits 1,10,30,60,120,300,600; gap 5; stable 60; lease 90; cool 60; probes 1,3,10",
            guard_mod.TIMES["retry"] == (1, 10, 30, 60, 120, 300, 600) and guard_mod.TIMES["gap"] == 5
            and guard_mod.TIMES["stable"] == 60 and guard_mod.TIMES["lease"] == 90 and guard_mod.TIMES["cool"] == 60
            and guard_mod.TIMES["probe"] == (1, 3, 10), guard_mod.TIMES)
    g0 = make_guard()
    waits = []
    for n in range(9):
        g0.attempt = n
        waits.append(g0._wait())
    L.check("the connect waits repeat the last one", waits == [1, 10, 30, 60, 120, 300, 600, 600, 600], waits)

    # 3. start blocks this phone before unlock, touches no other device, holds the sleep inhibitor, socket 600
    probes = {"answer": True}
    g = make_guard(probe=lambda: asyncio.sleep(0, result=probes["answer"]), times={"probe": (0.01, 0.02, 0.03),
                                                                                   "wake": 0.01})
    L.check("starting the guard succeeds from calls.json", await g.start() is True)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is True)
    L.check("start blocks the phone before any unlock and disconnects it",
            blue.device(DEV_OUR)["Blocked"].value is True and blue.device(DEV_OUR)["Connected"].value is False,
            blue.device(DEV_OUR))
    L.check("break: block two devices: another Bluetooth device's path is never touched",
            blue.device(DEV_OTHER)["Blocked"].value is False
            and not any(path == DEV_OTHER for path, _, _ in blue.methods),
            [m for m in blue.methods if m[0] == DEV_OTHER])
    L.check("starting takes the logind delay sleep inhibitor",
            blue.inhibit and blue.inhibit[0][1][:3] == ["sleep", "Pocketside", "Letting go of the phone before sleep"]
            and blue.inhibit[0][1][3] == "delay", blue.inhibit)
    sock = work / "run" / "guard.sock"
    L.check("the guard socket is user-only 600", sock.exists() and stat.S_IMODE(os.stat(sock).st_mode) == 0o600,
            sock.exists() and oct(stat.S_IMODE(os.stat(sock).st_mode)) if sock.exists() else "missing")

    # socket words while locked
    async def ask(word, hold=False):
        r, w = await asyncio.open_unix_connection(str(sock))
        w.write((word + "\n").encode())
        await w.drain()
        line = await asyncio.wait_for(r.readline(), 3)
        if hold:
            return r, w, line.decode().strip()
        w.close()
        await w.wait_closed()
        return line.decode().strip()

    L.check("while locked status says free", await ask("status") == "free", "status")

    # 4. unlock: the lock screen says unlocked; unblock, connect the HFP profile, status held
    probes["answer"] = False
    g.set_locked(False)
    await wait(lambda: g.unlocked() is True)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is False)
    await wait(lambda: blue.connects >= 1)
    L.check("unlock unblocks the phone and connects its hands-free profile",
            blue.device(DEV_OUR)["Blocked"].value is False
            and any(path == DEV_OUR and m == "ConnectProfile" and args == [HFP_AG]
                    for path, m, args in blue.methods),
            blue.methods)
    L.check("break: block two devices: the other device is still untouched",
            blue.device(DEV_OTHER)["Blocked"].value is False
            and not any(path == DEV_OTHER for path, _, _ in blue.methods))
    L.check("while unlocked status says held", await ask("status") == "held")

    # 5. lock again: block and disconnect; unknown counts locked; unblock never while locked
    g.set_locked(True)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is True)
    L.check("break: unblock while locked: lock blocks the phone and disconnects it",
            blue.device(DEV_OUR)["Blocked"].value is True and blue.device(DEV_OUR)["Connected"].value is False)
    g.set_locked(None)
    await asyncio.sleep(0.1)
    L.check("unknown lock counts as locked: the phone stays blocked", blue.device(DEV_OUR)["Blocked"].value is True)

    # retry waits with short times: a refused ConnectProfile is tried again after the wait
    await g.stop()
    blue.methods.clear()
    blue.connect_refuse = True
    before_connects = blue.connects
    g2 = make_guard(probe=lambda: asyncio.sleep(0, result=False),
                    times={"retry": (0.08, 0.5), "gap": 0.01, "lease": 0.25, "cool": 0.25, "probe": (0.01,),
                           "wake": 0.01, "stable": 0.05, "fail": 0.05, "look": 0.2})
    await g2.start()
    g2.set_locked(False)
    await wait(lambda: g2.unlocked() is True)
    await wait(lambda: blue.connects - before_connects >= 2, 3.0)
    L.check("a refused ConnectProfile is tried again after the wait (retry waits kept)",
            blue.connects - before_connects >= 2, blue.connects - before_connects)
    blue.connect_refuse = False

    # 6. lease while locked: lasts the lease time, then re-blocks; a new lease during the cool is refused;
    #    closing the connection gives it back early
    g2.set_locked(True)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is True)
    r, w, line = await ask("lease", hold=True)
    L.check("while locked a lease is answered ok free", line == "ok free", line)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is False)
    L.check("a lease while locked lets the phone be unblocked for a while",
            blue.device(DEV_OUR)["Blocked"].value is False)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is True, 3.0)
    L.check("break: lease longer than 90 s while locked: after the lease time the phone is blocked again",
            blue.device(DEV_OUR)["Blocked"].value is True)
    # during the cool a lease is refused
    r2, w2 = await asyncio.open_unix_connection(str(sock))
    w2.write(b"lease\n")
    await w2.drain()
    line2 = (await asyncio.wait_for(r2.readline(), 2)).decode().strip()
    L.check("after a lease ran out the next lease while locked is refused during the cool",
            line2 == "no", line2)
    w2.close()
    await w2.wait_closed()
    w.close()
    await w.wait_closed()
    await asyncio.sleep(0.3)
    # after the cool a new lease is taken and closing its connection gives it back at once
    r3, w3, line3 = await ask("lease", hold=True)
    L.check("after the cool a new lease is accepted", line3 == "ok free", line3)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is False)
    w3.close()
    await w3.wait_closed()
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is True, 2.0)
    L.check("break: a killed lease connection gives it back: closing it blocks the phone again before the lease ends",
            blue.device(DEV_OUR)["Blocked"].value is True and not g2.leases)

    # 7. sleep and resume; the inhibitor is released before sleep; a refused lock-screen answer keeps it blocked
    g2.set_locked(False)
    await wait(lambda: blue.device(DEV_OUR)["Blocked"].value is False)
    old_inhibitor = g2.inhibitor
    server.signal("/org/freedesktop/login1", MANAGER, "PrepareForSleep", "b", True)
    await wait(lambda: g2.asleep is True and blue.device(DEV_OUR)["Blocked"].value is True)
    L.check("break: sleep not letting go: sleep blocks the phone and releases the sleep inhibitor",
            g2.asleep and blue.device(DEV_OUR)["Blocked"].value is True and g2.inhibitor is None,
            (g2.asleep, blue.device(DEV_OUR), g2.inhibitor, old_inhibitor))
    g2.probe = lambda: asyncio.sleep(0, result=True)       # the lock screen says locked after the wake
    server.signal("/org/freedesktop/login1", MANAGER, "PrepareForSleep", "b", False)
    await wait(lambda: g2.asleep is False, 2.0)
    await asyncio.sleep(0.2)
    L.check("break: a refused lock-screen answer keeps blocked after sleep",
            g2.asleep is False and blue.device(DEV_OUR)["Blocked"].value is True, blue.device(DEV_OUR))

    # unlock refused by the lock screen (told): probes do not confirm; stays blocked
    g3 = make_guard(probe=lambda: asyncio.sleep(0, result=True),
                    times={"probe": (0.01, 0.02, 0.03), "wake": 0.01})
    await g3.start()
    g3.set_locked(False)
    await asyncio.sleep(0.25)
    L.check("break: unlock while the lock screen says locked stays blocked",
            g3.unlocked() is False and blue.device(DEV_OUR)["Blocked"].value is True, (g3.unlocked(), g3.confirmed))
    await g3.stop()

    # 8. set_blocked and read_device
    ok = await guard_mod.set_blocked(ADDR, True, system=server.address)
    dev = await guard_mod.read_device(ADDR, system=server.address)
    L.check("set_blocked blocks only this address and read_device reads it",
            ok is True and dev and dev.get("Blocked") is True and blue.device(DEV_OTHER)["Blocked"].value is False,
            (ok, dev))
    await guard_mod.set_blocked(ADDR, False, system=server.address)
    L.check("set_blocked false unblocks it", blue.device(DEV_OUR)["Blocked"].value is False)

    # 9. guard notes are only the closed guard words and carry no address
    allowed = {"block", "unblock", "lease", "sleep", "ok", "failed"}
    L.check("break: address printed or logged: guard notes use only the closed words and no address",
            all(n in allowed for n in notes) and ADDR not in "".join(notes), notes)

    # rule_missing from the stand-in rule file
    empty = work / "root-norule"
    FB.root_tree(empty, ADDR)
    (empty / "etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf").unlink()
    g4 = make_guard(root_dir=empty)
    L.check("rule_missing is true without the device-scoped WirePlumber rule", g4.rule_missing is True)
    L.check("rule_missing is false with the rule for this phone", g.rule_missing is False, g.rule_missing)

    await g2.stop()


try:
    asyncio.run(main())
finally:
    server.close()
L.finish()
