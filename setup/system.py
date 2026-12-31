# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The administrator's installer: `pocketside system` shows the fixed system files and `pocketside system NAME`
puts them in place with root's password, and takes them back again with `--undo`.

The files and their destinations are a closed list (destinations), kept in setup/system.py and
system/internet/system.json. Every source file under system/NAME is checked against system/SHA256SUMS before
anything is written. Each file is recorded in the person's placed.json as kind root before it is copied. The
installer runs as root only through sudo by the person; tests pass a stand-in root tree and record instead.
"""
import contextlib
import hashlib
import ipaddress
import json
import os
import pwd
import re
import secrets
import shlex
import stat
import subprocess
import sys
from pathlib import Path

import common
import placed
import settings
from placed import Refused

SRC = Path(__file__).resolve().parent.parent
SYSTEM = SRC / "system"
SYSTEM_JSON = SYSTEM / "internet" / "system.json"
ADDRESS = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
HEX = re.compile(r"[0-9a-f]{64}")
PARTS = ("calls", "internet", "link")
OWNED_DIRS = ("/etc/pocketside", "/usr/local/lib/pocketside")
USE = "Use: pocketside system NAME [--undo], with NAME calls, internet or link."
NEED_SUDO = "Run it with sudo: sudo pocketside system {name}"
NEED_OWNER = "Run it as your own user: sudo pocketside system {name}"
NEED_TTY = "Run it in a terminal: sudo pocketside system internet"
NEED_TTY_LINK = "Run it in a terminal: sudo pocketside system link"
NEED_SETUP = "Run: pocketside setup internet"
NEED_LINK = "LAN is not chosen in the settings. Run: pocketside setup and choose the local network."
NO_LAN_ADDRESS = "No local network address was found on this computer, so no firewall rule was added."
NO_LAN_IFACE = "The local network address has no usable network interface, so no firewall rule was added."
BAD_PORT = "The port in the settings is not a valid port, so no firewall rule was added."
UFW_MISSING = "ufw was not found, so no firewall rule was added or removed."
FIREWALL_READ_FAILED = "The firewall rules could not be read, so nothing was changed."
FIREWALL_ADD_FAILED = "The firewall rule could not be added; nothing was changed."
NO_CALLS_ADDRESS = "The phone's Bluetooth address is missing or not one address. Run: pocketside setup calls"
NO_UNBLOCK = "No phone address to unblock; nothing removed."
UNBLOCK_FAILED = "Couldn't unblock the phone in Bluetooth, so nothing was removed. Run this again."
BAD_SOURCES = "The system files in this copy are damaged or incomplete, so nothing was changed."
WROTE_FAILED = "Couldn't write {}; its record stays, so run this again."
SYSTEMCTL_FAILED = "Could not ask systemd to {}; run this again."
NO_BEACON = "The beacon profile cannot be read, so it was left as it is."
INSTALLED = "Installed the system files for {name}."
UPDATED = "Updated the system files for {name}."
ALREADY = "The system files for {name} are already installed."
REMOVED = "Removed the system files for {name}."
FIREWALL_FAILED = "The firewall rules could not be removed, so nothing was removed."
LINK_COMMENT = "pocketside:link"
LINK_IFACE = re.compile(r"[A-Za-z0-9_.-]{1,15}")
LINK_VIRTUAL = ("tailscale", "docker", "veth", "br-", "virbr", "tun", "tap", "wg", "zt", "utun", "podman", "cni",
                "flannel", "lxd", "lxc", "incus", "cali", "kube", "vmnet", "vboxnet", "vnet", "weave", "cilium",
                "macvtap", "dummy")
LAN_NETS = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("172.16.0.0/12"),
            ipaddress.ip_network("192.168.0.0/16"), ipaddress.ip_network("169.254.0.0/16"))
# The link part: one generated marker file, so the rule it added is recorded and uninstall names its undo.
LINK_FILES = (
    {"dest": "/etc/pocketside/link-rule", "mode": 0o600, "source": None,
     "why": "records the firewall rule Pocketside added for its LAN link"},
)

# The calls part: the fixed files and the two generated ones.
CALLS_FILES = (
    {"dest": "/usr/local/lib/pocketside/boot-block.sh", "mode": 0o755, "source": "calls/boot-block.sh",
     "why": "blocks the paired phone in Bluetooth at boot until you log in"},
    {"dest": "/etc/pocketside/phone-bt", "mode": 0o600, "source": None,
     "why": "the paired phone's Bluetooth address, read by the boot block"},
    {"dest": "/etc/systemd/system/pocketside-boot-block.service", "mode": 0o644,
     "source": "calls/pocketside-boot-block.service", "why": "runs the boot block before the login screen"},
    {"dest": "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf", "mode": 0o644,
     "source": "calls/zz-pocketside-calls.conf",
     "why": "refuses call sound on this computer for this phone only"},
)
INTERNET_TEMPLATES = {"pocketside-pan.nmconnection", "pocketside-hotspot.nmconnection",
                      "pocketside-beacon.nmconnection"}
UNIT = "pocketside-boot-block.service"
INTERNET_CONNS = ("pocketside-pan", "pocketside-hotspot", "pocketside-beacon")


def _mode(text):
    if isinstance(text, int):
        mode = text
    elif isinstance(text, str) and re.fullmatch(r"0?[0-7]{3,4}", text):
        mode = int(text, 8)
    else:
        raise ValueError("a system file mode must be octal")
    if not 0 <= mode <= 0o777:
        raise ValueError("a system file mode must be octal")
    return mode


def _load_internet():
    """The internet part's fixed destinations, modes and sources from system/internet/system.json."""
    try:
        raw = json.loads(SYSTEM_JSON.read_text())
        files = raw["files"]
        if not isinstance(files, list):
            raise ValueError("files")
        out = []
        for entry in files:
            dest = entry["dest"]
            source = entry["source"]
            if (not isinstance(dest, str) or not dest.startswith("/") or ".." in dest.split("/")
                    or not isinstance(source, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", source)):
                raise ValueError("destination")
            out.append({"dest": dest, "mode": _mode(entry["mode"]), "source": "internet/" + source,
                        "source_name": source, "why": entry.get("why", ""),
                        "template": source in INTERNET_TEMPLATES})
        return tuple(out)
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused(BAD_SOURCES, "sources") from None


def destinations(owner):
    """The closed destination list for `owner` as {destination: {dest, mode, source, why, ...}}."""
    if owner == "calls":
        return {e["dest"]: dict(e) for e in CALLS_FILES}
    if owner == "internet":
        return {e["dest"]: dict(e) for e in _load_internet()}
    if owner == "link":
        return {e["dest"]: dict(e) for e in LINK_FILES}
    return {}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _root_dir(root):
    if root is None or root == "/" or root == "":
        return ""
    if hasattr(root, "base"):
        root = root.base
    return str(root).rstrip("/")


def _phys(dest, root="/"):
    base = _root_dir(root)
    return dest if not base else base + dest


def _parse_sums():
    """{relative path: (sha256, size)} from system/SHA256SUMS. A line is `<sha256>  <size>  <path>` (a plain
    `<sha256>  <path>` line is also read). Raises Refused when the list is missing or not plainly formed."""
    try:
        text = (SYSTEM / "SHA256SUMS").read_text()
    except OSError:
        raise Refused(BAD_SOURCES, "sources") from None
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 2:
            digest, size, rel = parts[0], None, parts[1]
        elif len(parts) == 3:
            digest, size, rel = parts
        else:
            raise Refused(BAD_SOURCES, "sources")
        if not HEX.fullmatch(digest) or (size is not None and not size.isdigit()) or not rel \
                or rel.startswith("/") or ".." in rel.split("/"):
            raise Refused(BAD_SOURCES, "sources")
        if rel in out:
            raise Refused(BAD_SOURCES, "sources")
        out[rel] = (digest, None if size is None else int(size))
    return out


def verify_sources(owner):
    """Refuse unless every file of system/NAME is in system/SHA256SUMS with its size and sha256, and matches."""
    if owner not in PARTS:
        raise Refused(BAD_SOURCES, "sources")
    if owner == "link":
        return _parse_sums()
    sums = _parse_sums()
    folder = SYSTEM / owner
    if not folder.is_dir():
        raise Refused(BAD_SOURCES, "sources")
    seen = set()
    for p in sorted(folder.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(SYSTEM).as_posix()
        seen.add(rel)
        if p.is_symlink() or not p.is_file() or rel not in sums:
            raise Refused(BAD_SOURCES, "sources")
        try:
            data = p.read_bytes()
        except OSError:
            raise Refused(BAD_SOURCES, "sources") from None
        digest, size = sums[rel]
        if _sha(data) != digest or (size is not None and size != len(data)):
            raise Refused(BAD_SOURCES, "sources")
    for rel, (digest, size) in sums.items():
        if rel.startswith(owner + "/") and rel not in seen:
            raise Refused(BAD_SOURCES, "sources")
    # Every source a destination names must be verified too.
    for spec in destinations(owner).values():
        if spec["source"] is not None:
            rel = spec["source"]
            if rel not in seen:
                raise Refused(BAD_SOURCES, "sources")
    return sums


def _read_regular(path, limit=65536):
    """The bytes of a regular file that is not a symlink, else None."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        f = os.fdopen(fd, "rb")
        fd = None
        with f:
            return f.read()
    finally:
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)


def _state_dir(person=None):
    if person is not None:
        return Path(person["state"]) / "pocketside"
    return Path(common.STATE)


def _run_dir(person=None):
    if person is not None:
        return Path(person["run"]) / "pocketside"
    return Path(common.RUN)


def _read_calls(person=None):
    """(address, reason) from STATE/calls.json: one valid Bluetooth address, or None."""
    raw = _read_regular(_state_dir(person) / "calls.json", 4096)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict) or set(data) != {"address"}:
        return None
    address = data.get("address")
    if not isinstance(address, str) or not ADDRESS.fullmatch(address.strip()):
        return None
    return address.strip().upper()


def _calls_address(person=None):
    address = _read_calls(person)
    if address is not None:
        return address
    raw = _read_regular(_state_dir(person) / "internet.json", 8192)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    bt = data.get("bt")
    if isinstance(bt, str) and ADDRESS.fullmatch(bt.strip()):
        return bt.strip().upper()
    return None


def _internet_config(person=None):
    """(address, ssid, key, conf_path) or Refused(NEED_SETUP)."""
    raw = _read_regular(_state_dir(person) / "internet.json", 8192)
    if raw is None:
        raise Refused(NEED_SETUP, "setup")
    try:
        internet = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refused(NEED_SETUP, "setup") from None
    if not isinstance(internet, dict):
        raise Refused(NEED_SETUP, "setup")
    address = _read_calls(person)
    if address is None:
        bt = internet.get("bt")
        if isinstance(bt, str) and ADDRESS.fullmatch(bt.strip()):
            address = bt.strip().upper()
    if address is None:
        raise Refused(NEED_SETUP, "setup")
    conf = _run_dir(person) / "internet-install.conf"
    uid = person["uid"] if person is not None else os.getuid()
    try:
        fd = os.open(conf, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise Refused(NEED_SETUP, "setup") from None
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != uid or stat.S_IMODE(st.st_mode) != 0o600
                or st.st_size > 8192):
            raise Refused(NEED_SETUP, "setup")
        data = os.read(fd, 8193)
    except OSError:
        raise Refused(NEED_SETUP, "setup") from None
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
    try:
        conf_data = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refused(NEED_SETUP, "setup") from None
    if not isinstance(conf_data, dict) or set(conf_data) != {"ssid", "key"}:
        raise Refused(NEED_SETUP, "setup")
    ssid, key = conf_data.get("ssid"), conf_data.get("key")
    if not (_profile_value_ok(ssid, 32) and _profile_value_ok(key, 200)):
        raise Refused(NEED_SETUP, "setup")
    return address, ssid, key, conf


def _profile_value_ok(value, limit):
    """A one-line profile value: not empty, no control characters, at most `limit` bytes."""
    return (isinstance(value, str) and 0 < len(value.encode("utf-8")) <= limit
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def _substitute(template, values):
    data = template
    for placeholder, value in values.items():
        data = data.replace(placeholder.encode(), value.encode())
    return data


def _render(owner, files):
    """Render each destination's bytes from its source template and the person's values."""
    out = {}
    for dest, spec in destinations(owner).items():
        if spec["source"] is None:
            continue
        data = (SYSTEM / spec["source"]).read_bytes()
        if spec.get("template"):
            data = _substitute(data, files.get(dest, {}))
        elif b"@DEVICE@" in data:
            data = _substitute(data, files.get(dest, {}))
        out[dest] = data
    return out


def _existing_value(text, key):
    for line in text.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def _link_payload(iface, port):
    return {"/etc/pocketside/link-rule": f"iface={iface}\nport={port}\ncomment={LINK_COMMENT}\n".encode()}


def _calls_payload(person=None):
    address = _read_calls(person)
    if address is None:
        raise Refused(NO_CALLS_ADDRESS, "calls_address")
    device = address.replace(":", "_")
    data = _render("calls", {})
    data["/etc/pocketside/phone-bt"] = (address + "\n").encode()
    rule_dest = "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf"
    data[rule_dest] = _substitute((SYSTEM / "calls" / "zz-pocketside-calls.conf").read_bytes(),
                                  {"@DEVICE@": device})
    return data


def _beacon_secrets(existing_text):
    ssid = _existing_value(existing_text, "ssid")
    key = _existing_value(existing_text, "psk")
    if _profile_value_ok(ssid, 32) and _profile_value_ok(key, 200):
        return ssid, key
    return None


def _internet_payload(person=None, rec=None, root="/"):
    address, ssid, key, conf = _internet_config(person)
    beacon_dest = "/etc/NetworkManager/system-connections/pocketside-beacon.nmconnection"
    existing = None
    generated = False
    p = _phys(beacon_dest, root)
    digest = placed._digest(p)
    if digest is None:
        beacon_ssid = "Pocketside-" + secrets.token_hex(3)
        beacon_key = secrets.token_hex(16)
        generated = True
    else:
        item = None
        if rec is not None:
            item = next((it for it in rec.items() if it["kind"] == "root" and it["what"] == beacon_dest), None)
        if item is None:
            raise Refused(placed.NOT_OURS.format(beacon_dest), "not_ours")
        if not placed._is_file(digest) or digest != item.get("mark"):
            raise Refused(placed.CHANGED.format(beacon_dest), "changed")
        raw = _read_regular(p, 8192)
        try:
            existing = raw.decode("utf-8") if raw is not None else None
        except UnicodeDecodeError:
            existing = None
        secrets_pair = _beacon_secrets(existing) if existing else None
        if secrets_pair is None:
            raise Refused(NO_BEACON, "changed")
        beacon_ssid, beacon_key = secrets_pair
    data = _render("internet", {
        "/etc/NetworkManager/system-connections/pocketside-pan.nmconnection": {"@BT_ADDRESS@": address},
        "/etc/NetworkManager/system-connections/pocketside-hotspot.nmconnection": {
            "@HOTSPOT_SSID@": ssid, "@HOTSPOT_KEY@": key},
        beacon_dest: {"@BEACON_SSID@": beacon_ssid, "@BEACON_KEY@": beacon_key},
    })
    # Every placeholder must have been a known one.
    for content in data.values():
        if re.search(rb"@[A-Z_]+@", content):
            raise Refused(BAD_SOURCES, "sources")
    return data, conf, (beacon_ssid, beacon_key) if generated else None


def _preflight(rec, owner, data, root):
    """Refuse before any copy when a destination exists without our record, or was changed by the person."""
    items = rec.items()
    for dest, content in data.items():
        cur = placed._digest(_phys(dest, root))
        item = next((it for it in items if it["kind"] == "root" and it["what"] == dest), None)
        if cur is None:
            continue
        if not placed._is_file(cur):
            raise Refused((placed.CHANGED if item is not None else placed.NOT_OURS).format(dest), "changed")
        if item is None:
            raise Refused(placed.NOT_OURS.format(dest), "not_ours")
        if cur not in (item.get("mark"), _sha(content)):
            raise Refused(placed.CHANGED.format(dest), "changed")


def _systemctl(*args):
    try:
        p = subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=15)
        return p.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _unblock(address):
    """Unblock the paired address in BlueZ. True only when the call succeeded; False when busctl is missing, the bus
    fails or the device is not listed."""
    device = "dev_" + address.upper().replace(":", "_")
    try:
        p = subprocess.run(["busctl", "--system", "--timeout=3", "--list", "tree", "org.bluez"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if p.returncode != 0:
        return False
    paths = [line.strip() for line in p.stdout.splitlines() if line.strip().endswith("/" + device)]
    done = False
    for path in paths:
        try:
            r = subprocess.run(["busctl", "--system", "--timeout=3", "set-property", "org.bluez", path,
                                "org.bluez.Device1", "Blocked", "b", "false"],
                               capture_output=True, text=True, timeout=10)
            done = done or r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            continue
    return done


def _lan_ipv4(text):
    """True for an RFC1918 or link-local IPv4 address, as the LAN adapter allows."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    return type(ip) is ipaddress.IPv4Address and any(ip in net for net in LAN_NETS)


def _iface_ok(name):
    """A plain interface name, never loopback, a virtual bridge or a Tailscale interface."""
    return (isinstance(name, str) and LINK_IFACE.fullmatch(name) is not None and name != "lo"
            and not name.lower().startswith(LINK_VIRTUAL))


def _lan_candidates(addresses):
    """[(iface, address)] from the kernel's ip view, keeping only addresses in `addresses` on a usable interface."""
    ok, text = common.out("ip", "-4", "-o", "addr", "show")
    if not ok:
        return []
    wanted = set(addresses)
    found = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0][-1:] != ":" or parts[2] != "inet":
            continue
        iface = parts[1].rstrip("\\")
        addr = parts[3].split("/", 1)[0]
        if addr in wanted and _lan_ipv4(addr) and _iface_ok(iface):
            found.append((iface, addr))
    return found


def _link_settings(person=None):
    """The link and port settings for this run; when a person is named, read their own settings file."""
    if person is None:
        data = settings.load()
        return data.get("link"), data.get("port")
    path = Path(person["config"]) / "pocketside" / "settings.json"
    raw = _read_regular(path, 65536)
    try:
        data = json.loads(raw.decode("utf-8")) if raw is not None else {}
    except (UnicodeDecodeError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    link = data.get("link") if data.get("link") in ("lan", "tailscale") else "tailscale"
    port = data.get("port")
    return link, port if type(port) is int and 1024 <= port <= 65535 else 47561


def _lan_target(person=None):
    """(iface, port, address) for the chosen LAN transport, refused with one sentence when it is not usable."""
    link, port = _link_settings(person)
    if link != "lan":
        raise Refused(NEED_LINK, "lan_not_chosen")
    if type(port) is not int or not 1024 <= port <= 65535:
        raise Refused(BAD_PORT, "port")
    addresses = common.lan_addresses() or []
    addresses = [a for a in addresses if isinstance(a, str) and _lan_ipv4(a)]
    if not addresses:
        raise Refused(NO_LAN_ADDRESS, "lan_address")
    address = addresses[0]                  # the first address the service listens on, not a separately sorted list
    candidates = _lan_candidates([address])
    if not candidates:
        raise Refused(NO_LAN_IFACE, "lan_iface")
    default = None
    with contextlib.suppress(Exception):
        default = common.default_route_device()
    chosen = next((c for c in candidates if c[0] == default), candidates[0])
    return chosen[0], port, chosen[1]


def _link_spec(iface, port):
    """The one interface- and port-scoped UFW rule for Pocketside's LAN link."""
    return ["allow", "in", "on", iface, "proto", "tcp", "to", "any", "port", str(port), "comment", LINK_COMMENT]


def _link_rules(text):
    """[(iface, port)] for added rules whose exact shape and comment are Pocketside's link rule."""
    found = set()
    for line in text.splitlines():
        try:
            tokens = shlex.split(line)
        except ValueError:
            continue
        if len(tokens) < 10 or tokens[:4] != ["ufw", "allow", "in", "on"]:
            continue
        iface = tokens[4]
        if not _iface_ok(iface):
            continue
        rest = tokens[5:]
        values = {}
        for i, token in enumerate(rest[:-1]):
            if token == "comment":
                values["comment"] = rest[i + 1]
            elif token == "proto":
                values["proto"] = rest[i + 1]
            elif token == "to":
                values["to"] = rest[i + 1]
            elif token == "port":
                values["port"] = rest[i + 1]
        if (values.get("comment") == LINK_COMMENT and values.get("proto") == "tcp"
                and values.get("to") == "any" and values.get("port", "").isdigit()
                and 1 <= int(values["port"]) <= 65535):
            found.add((iface, int(values["port"])))
    return sorted(found)


def _link_firewall_add(iface, port):
    """Add the link rule when absent; True when it was added, False when it was already there. Refused otherwise."""
    p = _ufw(["show", "added"])
    if p is None:
        raise Refused(UFW_MISSING, "ufw")
    if p.returncode != 0:
        raise Refused(FIREWALL_READ_FAILED, "firewall")
    if (iface, port) in _link_rules(p.stdout):
        return False
    r = _ufw(_link_spec(iface, port))
    if r is None:
        raise Refused(UFW_MISSING, "ufw")
    if r.returncode != 0:
        raise Refused(FIREWALL_ADD_FAILED, "firewall")
    return True


def _link_firewall_undo():
    """Remove only rules of the exact pocketside:link shape, leaving every internet and other rule."""
    p = _ufw(["show", "added"])
    if p is None or p.returncode != 0:
        return False
    for iface, port in _link_rules(p.stdout):
        r = _ufw(["--force", "delete", *_link_spec(iface, port)])
        if r is None or r.returncode != 0:
            return False
    return True


def _rule_specs(iface, conn):
    """The four per-interface firewall rules as ufw arguments (allow ...)."""
    comment = "pocketside:" + conn
    return (
        ["allow", "in", "on", iface, "proto", "udp", "from", "any", "port", "68", "to", "any", "port", "67",
         "comment", comment],
        ["allow", "in", "on", iface, "proto", "udp", "from", "any", "port", "67", "to", "any", "port", "68",
         "comment", comment],
        ["allow", "in", "on", iface, "proto", "udp", "to", "any", "port", "53", "comment", comment],
        ["allow", "in", "on", iface, "proto", "tcp", "to", "any", "port", "53", "comment", comment],
    )


def _ufw(args):
    try:
        return subprocess.run(["ufw", *args], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _firewall_undo():
    """Remove every UFW rule whose comment starts pocketside:. Read the added rules, keep only our fixed shape,
    and delete our four rules for each own interface and connection."""
    p = _ufw(["show", "added"])
    if p is None or p.returncode != 0:
        return False
    pairs = set()
    for line in p.stdout.splitlines():
        tokens = line.split()
        if len(tokens) < 6 or tokens[:4] != ["ufw", "allow", "in", "on"]:
            continue
        iface = tokens[4]
        conn = ""
        for i, token in enumerate(tokens[:-1]):
            if token == "comment":
                conn = tokens[i + 1]
        conn = re.sub(r"[^A-Za-z0-9._:-]", "", conn)
        m = re.fullmatch(r"pocketside:([A-Za-z0-9._-]+)", conn)
        if (m and m.group(1) in INTERNET_CONNS and re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", iface)
                and not iface.startswith("tailscale")):
            pairs.add((iface, m.group(1)))
    for iface, conn in sorted(pairs):
        for spec in _rule_specs(iface, conn):
            r = _ufw(["--force", "delete", *spec])
            if r is None or r.returncode != 0:
                return False
    return True


def _restore_owner(person):
    """When this runs as root, keep the person's real record folder and its files theirs, not root's. Links are
    never followed and no file outside the verified state folder is touched."""
    if os.geteuid() != 0:
        return
    home_real = os.path.realpath(person["home"])
    state_base = os.path.abspath(person["state"])
    state = os.path.join(state_base, "pocketside")
    if os.path.islink(state_base) or os.path.islink(state):
        return
    state_base_real = os.path.realpath(state_base)
    state_real = os.path.realpath(state)
    if not (state_base_real == home_real or state_base_real.startswith(home_real.rstrip("/") + "/")):
        return
    if state_real != os.path.join(state_base_real, "pocketside"):
        return
    try:
        sfd = placed._open_dir_chain(state_real)
    except OSError:
        return
    try:
        if not stat.S_ISDIR(os.fstat(sfd).st_mode):
            return
        with contextlib.suppress(OSError):
            os.fchown(sfd, person["uid"], person["gid"])
        for name in ("placed.json", "placed.json.lock", ".placed.json.tmp"):
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=sfd)
            except OSError:
                continue
            try:
                if stat.S_ISREG(os.fstat(fd).st_mode):
                    with contextlib.suppress(OSError):
                        os.fchown(fd, person["uid"], person["gid"])
            finally:
                os.close(fd)
    finally:
        os.close(sfd)


def _report_left(out, results):
    failed = False
    for r in results:
        if r["status"] in ("left", "failed"):
            failed = True
            if r.get("text"):
                out(r["text"])
    return failed


def install(name, root="/", rec=None, out=print, tty=True, person=None):
    """Place `name`'s system files under `root` (a stand-in tree in tests, "/" in use) and record each as kind
    `root`. Returns 0, 1 with one sentence, or 2 when internet or link is asked for without a terminal."""
    if name not in PARTS:
        out(USE)
        return 2
    if name == "internet" and not tty:
        out(NEED_TTY)
        return 2
    if name == "link" and not tty:
        out(NEED_TTY_LINK)
        return 2
    link_target = None
    try:
        verify_sources(name)
        if rec is None:
            rec = placed.Record()
        if name == "calls":
            data = _calls_payload(person)
            conf = None
            beacon = None
        elif name == "link":
            link_target = _lan_target(person)
            data = _link_payload(link_target[0], link_target[1])
            conf = None
            beacon = None
        else:
            data, conf, beacon = _internet_payload(person, rec, root)
        _preflight(rec, name, data, root)
    except Refused as e:
        out(e.text)
        return 1
    if conf is not None:
        with contextlib.suppress(OSError):
            os.unlink(conf)
    specs = destinations(name)
    before = any(it["kind"] == "root" and it["what"] in specs for it in rec.items())
    placed_any = False
    marker_new = False
    dest = "a system file"
    try:
        for dest, content in data.items():
            status = rec.place_root(name, dest, content, specs[dest]["mode"], root=root)
            placed_any = placed_any or status == "placed"
            if name == "link" and status == "placed":
                marker_new = True
    except (Refused, OSError) as e:
        if isinstance(e, Refused):
            out(e.text)
        else:
            out(placed._os_text(e, WROTE_FAILED.format(dest)))
        return 1
    if name == "link":
        try:
            _link_firewall_add(link_target[0], link_target[1])
        except Refused as e:
            if marker_new:
                rec.take_root("link", root=root)
            out(e.text)
            return 1
    if name == "calls":
        if not _systemctl("daemon-reload"):
            out(SYSTEMCTL_FAILED.format("reload its units"))
            return 1
        if not _systemctl("enable", UNIT):
            out(SYSTEMCTL_FAILED.format("enable the boot block"))
            return 1
    if placed_any:
        out((UPDATED if before else INSTALLED).format(name=name))
    else:
        out(ALREADY.format(name=name))
    if beacon is not None:
        out("Beacon network: " + beacon[0])
        out("Beacon password: " + beacon[1])
        out("Join it on your phone by hand.")
    return 0


def undo(name, root="/", rec=None, out=print, person=None):
    """Take back exactly the recorded system files of `name` and their records. Returns 0 or 1."""
    if name not in PARTS:
        out(USE)
        return 2
    if rec is None:
        rec = placed.Record()
    if name == "calls":
        phone_bt = _read_regular(_phys("/etc/pocketside/phone-bt", root), 4096)
        address = None
        if phone_bt is not None:
            try:
                first = phone_bt.decode("utf-8").splitlines()[0].strip() if phone_bt else ""
            except (UnicodeDecodeError, IndexError):
                first = ""
            if ADDRESS.fullmatch(first):
                address = first.upper()
        if address is None:
            address = _read_calls(person)
        if address is None:
            out(NO_UNBLOCK)
            return 1
        if not _unblock(address):
            out(UNBLOCK_FAILED)
            return 1
        _systemctl("disable", UNIT)
    elif name == "internet":
        if not _firewall_undo():
            out(FIREWALL_FAILED)
            return 1
    elif name == "link":
        if not _link_firewall_undo():
            out(FIREWALL_FAILED)
            return 1
    results = rec.take_root(name, root=root)
    if name == "calls":
        _systemctl("daemon-reload")
    if _report_left(out, results):
        return 1
    out(REMOVED.format(name=name))
    return 0


# ---------- the command line: checks, the person's folders, the dry run

def _euid():
    return os.geteuid()


def _sudo_user():
    return os.environ.get("SUDO_USER")


def _tty():
    return sys.stdout.isatty()


def _person_paths():
    """The invoking user's home and XDG folders, from SUDO_USER and never from root's environment. A symlinked XDG
    folder or Pocketside folder is rejected rather than followed."""
    user = _sudo_user()
    if not user or user == "root":
        return None
    try:
        pw = pwd.getpwnam(user)
    except KeyError:
        return None
    if pw.pw_uid == 0:
        return None
    home = pw.pw_dir
    uid = pw.pw_uid
    home_real = os.path.realpath(home)

    def under_home(path):
        real = os.path.realpath(path)
        return real == home_real or real.startswith(home_real.rstrip("/") + "/")

    def xdg(env, default, runtime=False):
        value = os.environ.get(env, "")
        if os.path.isabs(value):
            if runtime:
                if value == f"/run/user/{uid}" or (os.path.exists(value) and os.stat(value).st_uid == uid):
                    if os.path.islink(value):
                        return None
                    return value
            elif value == home or value.startswith(home.rstrip("/") + "/"):
                if os.path.islink(value):
                    return None
                if not os.path.exists(value) or os.stat(value).st_uid == uid:
                    if not under_home(value):
                        return None
                    return value
        base = f"/run/user/{uid}" if runtime else os.path.join(home, default)
        if os.path.islink(base):
            return None
        if not runtime and not under_home(base):
            return None
        return base

    paths = {"config": xdg("XDG_CONFIG_HOME", ".config"),
             "data": xdg("XDG_DATA_HOME", ".local/share"),
             "state": xdg("XDG_STATE_HOME", ".local/state"),
             "cache": xdg("XDG_CACHE_HOME", ".cache"),
             "run": xdg("XDG_RUNTIME_DIR", "", runtime=True)}
    if any(v is None for v in paths.values()):
        return None
    for key, base in paths.items():
        top = os.path.join(base, "pocketside")
        if os.path.islink(top):
            return None
        if key != "run" and not under_home(top):
            return None
    return {"home": home, "uid": uid, "gid": pw.pw_gid, **paths}


def _apply_person(person):
    """Point this process and the already imported core modules at the invoking user's folders."""
    os.environ.update(HOME=person["home"], XDG_CONFIG_HOME=person["config"], XDG_DATA_HOME=person["data"],
                      XDG_STATE_HOME=person["state"], XDG_CACHE_HOME=person["cache"],
                      XDG_RUNTIME_DIR=person["run"])
    common.HOME = Path(person["home"])
    common.CONFIG = Path(person["config"]) / "pocketside"
    common.DATA = Path(person["data"]) / "pocketside"
    common.STATE = Path(person["state"]) / "pocketside"
    common.CACHE = Path(person["cache"]) / "pocketside"
    common.RUN = Path(person["run"]) / "pocketside"
    common.LINK = common.CONFIG / "link"
    common.PLACED = common.STATE / "placed.json"
    common.EVENTS = common.STATE / "events.log"
    common.CTL = common.RUN / "ctl.sock"
    common.STATE_FILE = common.RUN / "state.json"
    settings = sys.modules.get("settings")
    if settings is not None:
        settings.FILE = common.CONFIG / "settings.json"
        settings.LOCK = common.CONFIG / "settings.lock"


def describe(out=print):
    """Print the exact files, modes, owners and why of each part of this copy. Changes nothing."""
    try:
        tables = {owner: destinations(owner) for owner in PARTS}
    except Refused as e:
        out(e.text)
        return 1
    for owner in PARTS:
        out(f"{owner}:")
        for dest, spec in tables[owner].items():
            source = ("generated at install" if spec["source"] is None
                      else "system/" + spec["source"] + (" (filled at install)" if spec.get("template") else ""))
            out(f"  {dest}  {spec['mode']:04o}  root:root  {spec['why']}  [{source}]")
        if owner == "link":
            out("  firewall: ufw allow in on LAN-INTERFACE proto tcp to any port PORT comment pocketside:link")
    out("Install one part with: sudo pocketside system NAME")
    out("Take it back with: sudo pocketside system NAME --undo")
    return 0


def run(name=None, undo=False):
    """`pocketside system [NAME] [--undo]`. Returns 0 done, 1 failed with one sentence, 2 wrong use."""
    if name is None:
        if undo:
            print(USE)
            return 2
        return describe()
    if name not in PARTS:
        print(USE)
        return 2
    cmd = name + (" --undo" if undo else "")
    if name == "internet" and not undo and not _tty():
        print(NEED_TTY)
        return 2
    if name == "link" and not undo and not _tty():
        print(NEED_TTY_LINK)
        return 2
    if _euid() != 0:
        print(NEED_SUDO.format(name=cmd))
        return 2
    person = _person_paths()
    if person is None:
        print(NEED_OWNER.format(name=cmd))
        return 2
    _apply_person(person)
    try:
        if undo:
            return undo(name, root="/", rec=None, out=print, person=person)
        return install(name, root="/", rec=None, out=print, tty=True, person=person)
    finally:
        _restore_owner(person)
