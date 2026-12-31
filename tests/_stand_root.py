#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stand-ins for `pocketside system`: the stand-in root tree (Root), a Recorder over placed.Record, and, when this
file is started through a symlink called `busctl` or `systemctl` in a world/bin folder, those two programs.

The state of the stand-ins lives in <world>/stand: bluez.json for BlueZ ({"devices": [...]}), systemctl.json for
enabled units and systemctl.log and busctl.log for every call. Every device and address is made up (documentation
addresses only). `world()` makes a temporary world with root/, stand/ and bin/ and can be used as a context
manager; it puts the stand-ins first on PATH while it is open."""
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORLD = Path(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0]))))
STATE = WORLD / "stand"


class Root:
    """A stand-in root tree: a temporary folder that stands for `/`. system.py maps each destination under it."""

    def __init__(self, base=None):
        self.base = Path(base) if base is not None else Path(tempfile.mkdtemp(prefix="pk-root-"))
        self.base.mkdir(parents=True, exist_ok=True)

    def path(self, dest):
        return self.base / str(dest).lstrip("/")

    def close(self):
        shutil.rmtree(self.base, ignore_errors=True)


def _recorder_class():
    for sub in ("setup", "service"):
        path = str(HERE.parent / sub)
        if path not in sys.path:
            sys.path.insert(0, path)
    import placed

    class Recorder(placed.Record):
        """The real record, used with a stand-in root tree so no real system file is touched."""

    return Recorder


def __getattr__(name):
    if name == "Recorder":
        cls = _recorder_class()
        globals()[name] = cls
        return cls
    raise AttributeError(name)


def recorder(path=None):
    return _recorder_class()(path)


class World:
    """A temporary root tree, stand-ins on PATH, and a record. Use `with world() as w:`."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="pk-system-"))
        self.root = Root(self.dir / "root")
        self.stand = self.dir / "stand"
        self.bin = self.dir / "bin"
        self.stand.mkdir(parents=True)
        self.bin.mkdir()
        os.symlink(HERE / "_stand_root.py", self.bin / "busctl")
        os.symlink(HERE / "_stand_root.py", self.bin / "systemctl")
        os.symlink(HERE / "_stand_ufw.py", self.bin / "ufw")
        self._old_path = None

    def __enter__(self):
        self._old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{self.bin}:{self._old_path}"
        return self

    def __exit__(self, *exc):
        if self._old_path is not None:
            os.environ["PATH"] = self._old_path
        self.close()

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def rec(self, name="placed.json"):
        return recorder(self.dir / name)

    def set_bluez(self, devices):
        (self.stand / "bluez.json").write_text(json.dumps({"devices": devices}))

    def bluez(self):
        try:
            return json.loads((self.stand / "bluez.json").read_text()).get("devices", [])
        except (OSError, ValueError, AttributeError):
            return []

    def calls(self, program="systemctl"):
        path = self.stand / f"{program}.log"
        if not path.exists():
            return []
        return [json.loads(x) for x in path.read_text().splitlines() if x]


def world():
    return World()


# ---------- the stand-in programs

def _log(program, argv, code):
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / f"{program}.log").open("a") as f:
        f.write(json.dumps({"argv": argv, "code": code}) + "\n")


def _bluez():
    try:
        data = json.loads((STATE / "bluez.json").read_text())
        devices = data.get("devices", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        devices = []
    return devices if isinstance(devices, list) else []


def _save_bluez(devices):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "bluez.json").write_text(json.dumps({"devices": devices}))


def _device_path(dev):
    if dev.get("path"):
        return dev["path"]
    address = str(dev.get("address", "")).upper().replace(":", "_")
    return "/org/bluez/hci0/dev_" + address


def _string(value):
    return json.dumps(value, ensure_ascii=False)


def busctl(argv):
    args = [x for x in argv if not x.startswith("--timeout=") and x not in ("--system", "--user")]
    if not args:
        print("Usage: busctl [OPTIONS...] COMMAND", file=sys.stderr)
        return 1
    verb = args[0]
    devices = _bluez()
    if verb in ("--list", "tree") and (verb == "--list" and args[1:3] == ["tree", "org.bluez"]
                                       or verb == "tree" and args[1:2] == ["org.bluez"]):
        print("/org/bluez")
        print("/org/bluez/hci0")
        for dev in devices:
            print(_device_path(dev))
        return 0
    if verb == "get-property" and len(args) == 5:
        service, path, iface, prop = args[1:]
        if service != "org.bluez":
            print("Unknown service", file=sys.stderr)
            return 1
        if iface == "org.bluez.Adapter1" and prop == "Powered":
            print("b true")
            return 0
        if iface != "org.bluez.Device1":
            print("Unknown interface", file=sys.stderr)
            return 1
        dev = next((d for d in devices if _device_path(d) == path), None)
        if dev is None:
            print(f"Unknown object '{path}'.", file=sys.stderr)
            return 1
        if prop == "Address":
            print("s " + _string(dev.get("address", "")))
        elif prop in ("Alias", "Name"):
            print("s " + _string(dev.get("alias" if prop == "Alias" else "name", "")))
        elif prop in ("Paired", "Blocked", "Connected"):
            key = prop.lower()
            print("b " + ("true" if bool(dev.get(key)) else "false"))
        elif prop == "UUIDs":
            uuids = list(dev.get("uuids", []))
            print(f"as {len(uuids)}" + "".join(" " + _string(u) for u in uuids))
        else:
            print("Failed to get property: Unknown property", file=sys.stderr)
            return 1
        return 0
    if verb == "set-property" and len(args) == 7:
        service, path, iface, prop, sig, value = args[1:]
        if os.environ.get("PK_BUSCTL_REFUSE"):
            print("Failed to set property: Access denied", file=sys.stderr)
            return 1
        if service != "org.bluez" or iface != "org.bluez.Device1" or prop != "Blocked" or sig != "b":
            print("Failed to set property: Unknown property", file=sys.stderr)
            return 1
        dev = next((d for d in devices if _device_path(d) == path), None)
        if dev is None:
            print(f"Unknown object '{path}'.", file=sys.stderr)
            return 1
        if value not in ("true", "false"):
            print("Failed to parse boolean value", file=sys.stderr)
            return 1
        dev["blocked"] = value == "true"
        _save_bluez(devices)
        return 0
    print(f"Unknown command verb {verb!r}.", file=sys.stderr)
    return 1


def _systemctl_state():
    path = STATE / "systemctl.json"
    try:
        data = json.loads(path.read_text())
        if isinstance(data, dict):
            return {"enabled": list(data.get("enabled", []))}
    except (OSError, ValueError):
        pass
    return {"enabled": []}


def _save_systemctl_state(data):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "systemctl.json").write_text(json.dumps(data))


def systemctl(argv):
    args = list(argv)
    while args and args[0].startswith("-"):
        args.pop(0)
    if not args:
        print("systemctl: missing operation", file=sys.stderr)
        return 1
    verb = args[0]
    rest = [x for x in args[1:] if not x.startswith("-")]
    state = _systemctl_state()
    if verb == "daemon-reload":
        return 0
    if verb == "enable":
        for unit in rest:
            if unit not in state["enabled"]:
                state["enabled"].append(unit)
        _save_systemctl_state(state)
        return 0
    if verb == "disable":
        state["enabled"] = [u for u in state["enabled"] if u not in rest]
        _save_systemctl_state(state)
        return 0
    if verb == "is-enabled":
        on = all(unit in state["enabled"] for unit in rest) if rest else False
        print("enabled" if on else "disabled")
        return 0 if on else 1
    if verb in ("start", "stop", "restart", "reload"):
        return 0
    print(f"Unknown operation {verb}.", file=sys.stderr)
    return 1


def main():
    name = Path(sys.argv[0]).name
    if name == "busctl":
        code = busctl(sys.argv[1:])
        _log("busctl", sys.argv[1:], code)
        return code
    if name == "systemctl":
        code = systemctl(sys.argv[1:])
        _log("systemctl", sys.argv[1:], code)
        return code
    print(f"{name}: not a stand-in here", file=sys.stderr)
    return 127


if __name__ == "__main__":
    sys.exit(main())
