# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Who may hold the Bluetooth connection to the phone, and when.

The rule: unlocked means unblocked and connected. Locked, asleep, stopping or unknown means disconnected
and blocked in BlueZ. A block is stored by BlueZ, so it outlives this program and the computer.

No address or device name is printed or logged.
"""
import asyncio
import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path

import common
from bus import Bus, DBusError, Variant, session_address, system_address

BLUEZ = "org.bluez"
DEVICE, ADAPTER = "org.bluez.Device1", "org.bluez.Adapter1"
PROPS, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
LOGIN, MANAGER = "org.freedesktop.login1", "org.freedesktop.login1.Manager"
HFP_AG = "0000111f-0000-1000-8000-00805f9b34fb"      # the phone's side of hands-free: calls, no music

ADDRESS = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
ROOT = Path("/")
RULE_PATH = "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf"


# ------------------------------------------------------------------------------------- which device is ours

def read_address(state_dir=None):
    """The phone's one Bluetooth address from STATE/calls.json, or None."""
    path = (Path(state_dir) if state_dir else common.STATE) / "calls.json"
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or set(data) != {"address"}:
        return None
    address = data.get("address")
    if not isinstance(address, str) or not ADDRESS.fullmatch(address.strip()):
        return None
    return address.strip().upper()


def find_address(save=True):
    """The phone's Bluetooth address, from the setup step's memory; never from a profile name."""
    return read_address()


def rule_ok(address, root=None):
    """The device-scoped WirePlumber rule for this phone's card is present and holds the rejection."""
    if not address:
        return False
    path = Path(root if root is not None else ROOT) / RULE_PATH.lstrip("/")
    try:
        if path.is_symlink() or not path.is_file():
            return False
        text = path.read_text(errors="replace")
    except OSError:
        return False
    device = address.upper().replace(":", "_")
    return (f"bluez_card.{device}" in text
            and re.search(r"bluez5\.telephony\.default-reject-sco\s*=\s*true", text) is not None
            and "monitor.bluez.properties" not in text
            and "target.object" not in text
            and "phonelink.ec" not in text)


async def shell_locked():
    """True, False, or None: what the lock screen itself says."""
    env = dict(os.environ, OMARCHY_PATH=os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy")
    try:
        p = await asyncio.create_subprocess_exec("omarchy-shell", "lock", "isLocked", env=env,
                                                 stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
    except OSError:
        return None
    try:
        out, _ = await asyncio.wait_for(p.communicate(), 4)
    except asyncio.TimeoutError:
        p.kill()
        await p.wait()
        return None
    return {b"true": True, b"false": False}.get(out.strip()) if p.returncode == 0 else None


# ------------------------------------------------------------------------------------------------ the guard

TIMES = {"retry": (1, 10, 30, 60, 120, 300, 600),   # waits between tries to connect; the last one repeats
         "gap": 5,            # never two tries closer than this
         "stable": 60,        # a link that held this long starts the waits from the beginning
         "lease": 90,         # how long phone-internet may hold Bluetooth while the computer is locked
         "cool": 60,          # after a lease ran out, the next one while locked must wait this long
         "probe": (1, 3, 10), # asking the lock screen again when it does not yet agree
         "wake": 2,           # after sleep, before asking the lock screen
         "fail": 2,           # after BlueZ refused something
         "look": 1.5}         # how long an answer may take when it is asked right now


class Lease:
    def __init__(self):
        self.until = None          # None while unlocked; a time once the computer is locked


class Guard:
    """The option calls start(), set_locked() and stop(). Everything else happens by itself.

    address  the phone, "AA:BB:..", or None to look it up
    probe    async () -> True / False / None; "unlocked" counts only when it says False
    changed  fn(unlocked: bool), at every change of the guard's own mind
    """

    def __init__(self, address=None, run_dir=None, system=None, probe=None, changed=None,
                 log=None, times=None, root=None, note=None):
        self.address = address.upper() if address else None
        self.run_dir = Path(run_dir) if run_dir else common.RUN
        self.system = system or system_address()
        self.root = Path(root) if root is not None else ROOT
        self.probe = probe or shell_locked
        self.changed = changed
        self.note = note or (lambda code: common.log("option_note", "calls", "guard", code))
        self.t = {**TIMES, **(times or {})}
        self.rule_missing = not bool(self.address) or not rule_ok(self.address, self.root)
        self.said = None                # what the bar said last: locked? None: nothing yet
        self.confirmed = False          # the lock screen agrees that it is unlocked
        self.asleep = self.stopping = False
        self.generation = 0             # a later word about the lock makes an earlier question stale
        self.leases = set()
        self.cooling = 0.0
        self.bus = self.inhibitor = self.server = None
        self.paths = []                 # the phone's object, one per adapter
        self.connected = self.blocked = False
        self.sure = False               # `connected` is what Bluetooth itself said last, and it is still there to ask
        self.powered = True
        self.hfp = False                # calls.py says the hands-free link is up
        self.tried_hfp = False          # since it connected
        self.connected_at = 0.0
        self.attempt = 0
        self.last_try, self.next_try = -1e9, 0.0
        self.connecting = None
        self.problem = None
        self.kick = asyncio.Event()
        self.mutex = asyncio.Lock()
        self.tasks = set()
        self.was_open = False
        self.failed = False
        self.stale = True               # look the phone up again

    # ---------- what the option says

    def unlocked(self):
        return self.said is False and self.confirmed and not self.asleep and not self.stopping

    def close(self):
        """Is the phone close by? Only when that is known: the PIN card's "open by itself" hangs on it."""
        return self.connected and self.sure and self.unlocked()

    async def look(self):
        """Asks Bluetooth now: before something is done that hangs on `close`."""
        try:
            await asyncio.wait_for(self.apply(), self.t["look"])
        except (DBusError, OSError, asyncio.TimeoutError):
            self.sure, self.failed = False, True
        self.kick.set()                      # what was found out may call for a connect or another try
        return self.close()

    def set_locked(self, locked):
        """True, False, or None (unknown, which counts as locked)."""
        if locked is False and self.unlocked():
            return                       # said again: nothing to do, and nothing to cut
        self.generation += 1
        self.said = locked if locked in (True, False) else None
        self.confirmed = False
        if self.said is False and not self.asleep:
            if self.probe is None:
                self.confirmed = True
            else:
                self._spawn(self._confirm(self.generation, told=True))
        self._moved()

    def link(self, up):
        """calls.py: the hands-free link to the phone is up or gone."""
        self.hfp = bool(up)
        self.kick.set()

    def status(self):
        return {"unlocked": self.unlocked(), "connected": self.connected, "blocked": self.blocked,
                "problem": self.problem}

    def _moved(self):
        now = self.unlocked()
        if now and not self.was_open:
            self.attempt, self.next_try, self.tried_hfp = 0, 0.0, False
        if now != self.was_open:
            self.was_open = now
            if self.changed:
                try:
                    self.changed(now)
                except Exception:
                    self.note("failed")
        self.kick.set()

    def _spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    async def _confirm(self, generation, told):
        """Ask the lock screen. told: the bar said "unlocked". Otherwise this is the start, or a wake."""
        for wait in (0, *self.t["probe"]):
            await asyncio.sleep(wait)
            answer = await self.probe()
            if generation != self.generation:
                return
            if answer is False:
                self.said, self.confirmed = False, True
                self._moved()
                return
            if answer is True and not told:
                return                       # really locked: the bar will say when that ends
        self.note("failed")

    # ---------- start and stop

    async def start(self):
        """Blocks the phone before anything else: nothing left open by a crash stays open."""
        if not self.address:
            self.address = find_address()
        if not self.address:
            self.problem = "no_phone"
            return False
        self.rule_missing = not rule_ok(self.address, self.root)
        try:
            await self._open_bus()
            await self.apply()
            self.note("ok")
        except (OSError, DBusError, asyncio.TimeoutError):
            self.note("failed")
            if not (self.bus and self.bus.sock):
                self._spawn(self._reopen())
        self.run_dir.mkdir(parents=True, exist_ok=True)
        path = self.run_dir / "guard.sock"
        path.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._lease, path=str(path), limit=256)
        os.chmod(path, 0o600)
        self._spawn(self._run())
        if self.probe is not None and self.said is None:
            self._spawn(self._confirm(self.generation, told=False))
        return True

    async def stop(self):
        self.stopping = True
        self.generation += 1
        self._moved()
        if self.server:
            self.server.close()
            (self.run_dir / "guard.sock").unlink(missing_ok=True)
        if self.bus:
            with contextlib.suppress(DBusError, OSError):
                await self.apply()
        for t in list(self.tasks):
            t.cancel()
        self._release_sleep()
        if self.bus:
            self.bus.on_lost = None
            self.bus.close()
            self.bus = None

    def woke(self):
        """After sleep: let go again and ask the lock screen."""
        self._spawn(self._sleep(False))

    async def _open_bus(self):
        self.bus = await Bus(self.system).connect()
        self.bus.handlers.append(self._signal)
        self.bus.on_lost = self._lost
        prefix = "/org/bluez"
        for rule in (f"type='signal',sender='{BLUEZ}',interface='{PROPS}',path_namespace='{prefix}',arg0='{DEVICE}'",
                     f"type='signal',sender='{BLUEZ}',interface='{PROPS}',path_namespace='{prefix}',arg0='{ADAPTER}'",
                     f"type='signal',sender='{BLUEZ}',interface='{OBJECTS}'",
                     f"type='signal',sender='org.freedesktop.DBus',member='NameOwnerChanged',arg0='{BLUEZ}'",
                     f"type='signal',sender='{LOGIN}',interface='{MANAGER}',member='PrepareForSleep'"):
            await self.bus.add_match(rule)
        self.stale = True
        await self._hold_sleep()

    def _lost(self):
        self.sure = False
        self._spawn(self._reopen())

    async def _reopen(self):
        self._release_sleep()
        while not self.stopping:
            await asyncio.sleep(self.t["fail"])
            try:
                await self._open_bus()
                self.kick.set()
                return
            except (OSError, DBusError, asyncio.TimeoutError):
                pass

    async def _hold_sleep(self):
        """A delay lock: sleep waits until the phone is let go."""
        self._release_sleep()
        try:
            got = await self.bus.call(LOGIN, "/org/freedesktop/login1", MANAGER, "Inhibit", "ssss", "sleep",
                                      "Pocketside", "Letting go of the phone before sleep", "delay")
            self.inhibitor = got[0]
        except (DBusError, IndexError):
            self.note("failed")

    def _release_sleep(self):
        if self.inhibitor is not None:
            with contextlib.suppress(OSError):
                os.close(self.inhibitor)
            self.inhibitor = None

    # ---------- signals

    def _signal(self, path, interface, member, args):
        if interface == MANAGER and member == "PrepareForSleep":
            self._spawn(self._sleep(bool(args[0])))
        elif member == "NameOwnerChanged":
            self.sure, self.stale = False, True
            self.kick.set()
        elif interface == OBJECTS:
            if self.address.replace(":", "_") in (args[0] if args else ""):
                self.stale = True
                self.kick.set()
        elif interface == PROPS and member == "PropertiesChanged":
            name, changed = args[0], args[1]
            if name == DEVICE and path in self.paths and {"Connected", "Blocked", "Paired"} & set(changed):
                self.kick.set()
            elif name == ADAPTER and "Powered" in changed:
                if changed["Powered"]:
                    self.attempt, self.next_try = 0, 0.0
                self.kick.set()

    async def _sleep(self, going):
        self.generation += 1
        if going:
            self.asleep, self.said, self.confirmed = True, None, False
            self.note("sleep")
            self._moved()
            try:
                await asyncio.wait_for(self.apply(), 8)
            except (DBusError, OSError, asyncio.TimeoutError):
                self.note("failed")
            self._release_sleep()
        else:
            self.asleep, self.said, self.confirmed = False, None, False
            self._moved()
            await self._hold_sleep()
            generation = self.generation
            await asyncio.sleep(self.t["wake"])
            if generation == self.generation and self.probe is not None:
                await self._confirm(generation, told=False)

    # ---------- the one place that changes BlueZ

    async def _find(self):
        objects = (await self.bus.call(BLUEZ, "/", OBJECTS, "GetManagedObjects"))[0]
        self.paths = [p for p, i in objects.items() if str(i.get(DEVICE, {}).get("Address", "")).upper() == self.address]
        self.stale = False

    def _allowed_by_lease(self, now):
        open_ = self.unlocked()
        allowed = False
        for lease in self.leases:
            if open_:
                lease.until = None
            elif lease.until is None:
                lease.until = now + self.t["lease"]
            if not self.asleep and not self.stopping and (lease.until is None or now < lease.until):
                allowed = True
            elif lease.until is not None and now >= lease.until:
                self.cooling = max(self.cooling, lease.until + self.t["cool"])
        return allowed

    async def apply(self):
        async with self.mutex:
            sure = False
            try:
                await self._apply()
                self.failed, sure = False, True
            except DBusError as e:
                if e.name.endswith(("ServiceUnknown", "NameHasNoOwner")):
                    self.problem = "no_bluetooth"
                    self.stale = True
                    return
                self.failed, self.stale = True, True
                self.note("failed")
                raise
            finally:
                self.sure = sure

    async def _set(self, path, name, value):
        await self.bus.call(BLUEZ, path, PROPS, "Set", "ssv", DEVICE, name, Variant("b", value))

    async def _apply(self):
        if self.stale:
            await self._find()
        if not self.paths:
            self.problem, self.connected = "not_paired", False
            return
        now = time.monotonic()
        leased = self._allowed_by_lease(now)
        unlocked = self.unlocked()
        was = self.connected
        connected = blocked = False
        powered = True
        for path in self.paths:
            props = (await self.bus.call(BLUEZ, path, PROPS, "GetAll", "s", DEVICE))[0]
            adapter = path.rsplit("/", 1)[0]
            with contextlib.suppress(DBusError):
                powered = (await self.bus.call(BLUEZ, adapter, PROPS, "Get", "ss", ADAPTER, "Powered"))[0]
            if not (unlocked or leased):
                if self.connecting:
                    self.connecting.cancel()
                    self.connecting = None
                # block first: a blocked device cannot come back between the two steps
                if not props.get("Blocked"):
                    await self._set(path, "Blocked", True)
                    self.note("block")
                if props.get("Connected"):
                    with contextlib.suppress(DBusError):
                        await self.bus.call(BLUEZ, path, DEVICE, "Disconnect", timeout=8)
                blocked = True
            else:
                if props.get("Blocked"):
                    await self._set(path, "Blocked", False)
                    self.note("unblock")
                connected |= bool(props.get("Connected"))
        self.connected, self.blocked, self.powered = connected, blocked, bool(powered)
        self.problem = None if powered else "bluetooth_off"
        if connected and not was:
            self.connected_at, self.tried_hfp = now, False
        elif was and not connected:
            if now - self.connected_at >= self.t["stable"]:
                self.attempt = 0
            self.next_try = max(self.next_try, now + self._wait())
            self.tried_hfp = False
        if (unlocked and not self.leases and powered and not self.connecting
                and now >= max(self.next_try, self.last_try + self.t["gap"])
                and (not connected or (not self.hfp and not self.tried_hfp))):
            self.connecting = self._spawn(self._connect(self.paths[0]))

    def _wait(self):
        return self.t["retry"][min(self.attempt, len(self.t["retry"]) - 1)]

    async def _connect(self, path):
        now = time.monotonic()
        self.last_try, self.tried_hfp = now, True
        self.attempt += 1
        self.next_try = now + max(self.t["gap"], self._wait())
        try:
            await self.bus.call(BLUEZ, path, DEVICE, "ConnectProfile", "s", HFP_AG, timeout=30)
        except DBusError:
            pass                  # out of range, off, or already there: the waits handle it
        finally:
            if self.connecting is asyncio.current_task():
                self.connecting = None
                self.kick.set()

    def _deadline(self):
        now, times = time.monotonic(), []
        if self.failed:
            times.append(now + self.t["fail"])
        if (self.unlocked() and not self.connected and self.paths and self.powered and not self.connecting
                and not self.leases):
            times.append(max(self.next_try, self.last_try + self.t["gap"]))
        times += [lease.until for lease in self.leases if lease.until is not None and lease.until > now]
        return max(0.01, min(times) - now) if times else None

    async def _run(self):
        while True:
            try:
                await asyncio.wait_for(self.kick.wait(), self._deadline())
            except asyncio.TimeoutError:
                pass
            self.kick.clear()
            try:
                await self.apply()
            except (DBusError, OSError):
                pass
            except Exception:
                self.failed = True
                self.note("failed")

    # ---------- phone-internet asks for Bluetooth

    async def _lease(self, reader, writer):
        """`status` -> held/free. `lease` -> ok held/ok free, or no; the lease lasts as long as the connection,
        so a program that dies gives it back."""
        lease = None
        try:
            word = (await asyncio.wait_for(reader.readline(), 2)).strip()
            if word == b"status":
                writer.write(b"held\n" if self.unlocked() else b"free\n")
            elif word == b"lease":
                if self.asleep or self.stopping or (not self.unlocked() and time.monotonic() < self.cooling):
                    writer.write(b"no\n")
                else:
                    lease = Lease()
                    self.leases.add(lease)
                    self.note("lease")
                    await self.apply()
                    writer.write(b"ok held\n" if self.unlocked() else b"ok free\n")
                    await writer.drain()
                    while await reader.read(64):
                        pass
            await writer.drain()
        except (OSError, ValueError, DBusError, asyncio.TimeoutError):
            pass
        finally:
            if lease:
                self.leases.discard(lease)
                self.kick.set()
            writer.close()


# ----------------------------------------------------------------------------------------------- by hand

async def set_blocked(address, value, system=None):
    """For ExecStopPost and undo: no guard object, no other state."""
    bus = await Bus(system or system_address()).connect()
    try:
        objects = (await bus.call(BLUEZ, "/", OBJECTS, "GetManagedObjects"))[0]
        found = [p for p, i in objects.items() if str(i.get(DEVICE, {}).get("Address", "")).upper() == address]
        for path in found:
            await bus.call(BLUEZ, path, PROPS, "Set", "ssv", DEVICE, "Blocked", Variant("b", value))
            if value:
                with contextlib.suppress(DBusError):
                    await bus.call(BLUEZ, path, DEVICE, "Disconnect", timeout=8)
        return bool(found)
    finally:
        bus.close()


async def read_device(address, system=None):
    bus = await Bus(system or system_address()).connect()
    try:
        objects = (await bus.call(BLUEZ, "/", OBJECTS, "GetManagedObjects"))[0]
        for i in objects.values():
            d = i.get(DEVICE, {})
            if str(d.get("Address", "")).upper() == address:
                return d
        return None
    finally:
        bus.close()
