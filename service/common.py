# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Folders, private files, the log, pop-ups and small helpers shared by the command, the service and setup.
Folders come only from the XDG variables, with their usual defaults."""
import asyncio
import contextlib
import ctypes
import ipaddress
import json
import os
import re
import signal
import string
import struct
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()


def _xdg(name, default):
    """A folder from its XDG variable when that holds an absolute path, else the usual default under home."""
    value = os.environ.get(name, "")
    return Path(value) if os.path.isabs(value) else HOME / default


CONFIG = _xdg("XDG_CONFIG_HOME", ".config") / "pocketside"    # settings.json, phone.json, link/, sign/, adb/
DATA = _xdg("XDG_DATA_HOME", ".local/share") / "pocketside"   # versions/, current, phone/
STATE = _xdg("XDG_STATE_HOME", ".local/state") / "pocketside"  # events.log, placed.json, parts' memories
CACHE = _xdg("XDG_CACHE_HOME", ".cache") / "pocketside"        # work of a running job, held/
_runtime = os.environ.get("XDG_RUNTIME_DIR", "")
RUN = (Path(_runtime) if os.path.isabs(_runtime) else Path(f"/run/user/{os.getuid()}")) / "pocketside"

LINK = CONFIG / "link"                  # computer.key, computer.crt, bridge.crt, app.crt
APP = Path(__file__).resolve().parent   # the service folder of this copy
EVENTS = STATE / "events.log"
CTL = RUN / "ctl.sock"
STATE_FILE = RUN / "state.json"
PLACED = STATE / "placed.json"           # what setup placed; its `plugin` key names the plugin folder
SETUP_AUTO_LIMIT = 120                  # s a setup that the service starts itself may run before it is ended
TOOLS = (("tailscale", "tailscale"), ("adb", "android-tools"), ("scrcpy", "scrcpy"), ("openssl", "openssl"),
         ("avahi-browse", "avahi"), ("wl-copy", "wl-clipboard"))     # (program, Omarchy package it comes in)


def install_line(missing):
    """The one command that installs the missing programs, given as (program, package) pairs. It is shown, never run."""
    return "omarchy pkg add " + " ".join(sorted({pkg for _, pkg in missing}))
# the phone's name from its greeting, once it has said it; pop-ups carry it
PHONE = {"name": "Pocketside"}
# The shell draws a pop-up's title and body as markup with links, and picks option-like or code-word text for itself.
# The same escaping as alerts.py: markup and links can form, a leading dash is not an option, and each shell code word
# gets a joiner after its first letter so the shell's own Copy button is not offered on top of ours.
SEPARATOR = r"[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff-]"
SHELL_WORDS = re.compile(r"\b(code|otp|one" + SEPARATOR + r"?time|verification|verify|passcode|pin|2fa|two"
                         + SEPARATOR + r"factor|security key|confirm(?:ation)?)\b", re.IGNORECASE | re.ASCII)


def escape_markup(text):
    """A field for a pop-up: no markup or link can form, and a leading dash is not an option."""
    text = text.replace("<", "\u2039").replace(">", "\u203a").replace("&", "\uff06").replace("://", ":\u200b//")
    return "\u2010" + text[1:] if text.startswith("-") else text


def no_shell_code(text):
    """The shell's own code words, each with a joiner after its first letter: the card reads the same."""
    return SHELL_WORDS.sub(lambda m: m[0][0] + "\u2060" + m[0][1:], text)


def escape_popup(text):
    """Plain text for a pop-up title or body: markup and shell code words cannot act, as alerts.py does it. Idempotent."""
    if not isinstance(text, str):
        return ""
    return no_shell_code(escape_markup(text))


TAILNET = ipaddress.ip_network("100.64.0.0/10")
ALLOWED_NETS = [TAILNET]           # Tailscale's listener binds only to a tailnet address in one of these
# LAN binds only explicit local addresses: RFC1918 and link-local. Never loopback, CGNAT/tailnet or public.
LAN_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")]
_VIRTUAL_IFACE = ("lo", "tailscale", "wg", "docker", "br-", "virbr", "veth", "tun", "tap", "podman", "cni", "zt",
                  "utun", "flannel", "lxd", "lxc", "incus", "cali", "kube", "vmnet", "vboxnet", "vnet", "weave",
                  "cilium", "macvtap", "dummy")
ROUTES = Path("/proc/net/route")   # the kernel's routing table, and the network devices, for network_kind
SYS_NET = Path("/sys/class/net")
# the sentences the link gives the user, by code
LINK_TEXT = {
    "no_route": "Can't reach your phone. Check that it's on and nearby.",
    "bridge_down": "Your phone's screen needs a restart of Pocketside. Join your home Wi-Fi or choose Reconnect.",
    "wireless_debugging": "Turn on Wireless debugging on your phone, on the same Wi-Fi.",
    "tailscale_off_here": "Tailscale is off on this computer.",
    "lan_off_here": "This computer has no local network address. Connect it to Wi-Fi or a cable.",
    "wrong_cert": "A device that isn't your phone tried to connect. Nothing was shared.",
    "setup": "Set up Pocketside.",
    "phone_old": "Your phone's copy of Pocketside needs an update. Run pocketside update.",
    "service_old_proto": "This computer's copy of Pocketside is older than your phone's. Finish the update.",
}

# Every line of the log is one of these sentences, with counts, times or plain words filled in. report.py
# carries the same list, written out as patterns; a test keeps the two equal.
FORMS = {
    "started": "service started",
    "stopped": "service stopped",
    "stopped_working": "{} stopped working ({}), leaving to be started again",
    "internal": "internal error {} at line {}",
    "state_unwritten": "cannot write the state file ({})",
    "woke": "woke from sleep",
    "dropping": "dropping the link: {}",
    "option": "option {} is {}",
    "restarting": "restarting itself after a change of {}",
    "option_note": "option {}: {} {}",
    "part_off": "{} is off: {}",
    "option_broken": "option {} is broken: {}",
    "impossible": "option {} is not possible on this phone",
    "state_over": "state over its size, {} keys left out",
    "part_fault": "{} failed in {} ({})",
    "name_taken": "two parts take {}, {} keeps it",
    "listening": "listening on the Tailscale address",
    "not_listening": "Tailscale is off here, waiting",
    "not_tailnet": "not listening: the address is not on the tailnet",
    "listening_lan": "listening on the local network address",
    "not_listening_lan": "no local network address, waiting",
    "listen_failed": "cannot listen yet ({}), will retry",
    "connected": "phone connected",
    "pairing_issued": "pairing token issued",
    "pairing_expired": "pairing token expired",
    "pairing_used": "pairing token used, phone paired",
    "pairing_replaced": "pairing token used, phone replaced",
    "pairing_refused": "pairing refused: {}",
    "disconnected": "phone disconnected: {}",
    "missed": "phone missed {} pings, dropping the link",
    "refused": "refused a connection: {}",
    "refused_more": "refused a connection: {} ({} more since the last such line)",
    "no_answer": "no answer to {} within {} s",
    "proto_other": "the phone speaks protocol {}, this copy speaks {}",
    "recover": "trying to start the phone's helper ({})",
    "recover_skipped": "not trying to start the helper now: {}",
    "settings_unreadable": "settings.json cannot be read, the defaults are used",
    "popup_off": "pop-ups are off: {}",
    "window_open": "window open in {} s",
    "window_ended": "window ended ({})",
    "window_refused": "Hyprland refused the window's {}",
    "scrcpy_other": "scrcpy is not the tested version (5.0.1), the window may not work",
    "phone_refused": "phone refused {}: {}",
    "touch_raw": "touch gestures are off in this window, input passes unchanged",
    "touch_fault": "touch gestures failed ({}), input passes unchanged",
    "sound_ended": "sound ended ({})",
    "state_bad": "state could not be written ({})",
    "plugin_check": "plugin check failed ({})",
    "plugin_gone": "the plugin folder is gone, the link is cut; nothing is deleted",
    "restart_failed": "restart failed",
    "run_gone": "{} is gone, leaving to be started again",
    "settings_held": "a setting could not be saved; it holds until Pocketside restarts",
    "sent": "a file went to the phone: {} bytes in {} ms",
    "got": "a file came from the phone: {} bytes in {} ms",
    "transfer_failed": "a transfer {} failed: {}",
    "share_done": "share: {} of {} {} item(s) in {} ms",
    "share_refused": "share: refused, {}",
    "share_item": "share: an item was not taken: {}",
    "share_gone": "share: the app went in the middle",
    "share_missed": "share: the phone did not send",
    "launch_failed": "a program did not start: {}",
    "page_failed": "page failed: {}",
    "photos_failed": "listing photos failed: {}",
    "clip_failed": "the clipboard failed ({}, {})",
    "clip_refused": "the phone did not take the clipboard: {}",
    "clip_stopped": "watching the clipboard stopped",
    "clip_copy_failed": "could not put it on the clipboard",
    "held_unwritten": "held files could not be listed: {}",
    "app_connected": "the alerts app connected",
    "app_gone": "the alerts app is gone: {}",
    "app_second": "a second alerts app connected, the first is closed",
    "app_pings": "the alerts app missed {} pings, dropping it",
    "app_asked": "no answer from the alerts app to {} within {} s",
    "popup_failed": "a pop-up could not be shown",
    "told_unwritten": "what was shown could not be noted for a restart",
    "alerts_unsaved": "the alerts' settings could not be saved",
    "code_failed": "a login code could not be copied",
    "alerts_counts": "alerts in {} s: {} received, {} pop-ups, {} closed, {} gone, {} replies, {} failed",
    "alerts_why": "pop-ups for: {} new, {} back, {} changed, {} other",
    "dbus_unread": "a D-Bus message could not be read",
    "dbus_handler": "a D-Bus handler failed ({})",
    "dbus_call": "a D-Bus call could not be answered ({})",
}
# What a line says when its form is not there, or its values do not fit it: no value is written with it.
UNKNOWN_FORM = "a line of the log had no form that fits its values"
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,39}")


def word(v):
    """A value for the log: a count, a time, or a short plain word. Anything else becomes "?"."""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return str(v)
    return v if isinstance(v, str) and _WORD.fullmatch(v) else "?"


def places(text):
    """How many values a form takes."""
    return sum(1 for _, field, _, _ in string.Formatter().parse(text) if field is not None)


def log(form, *values):
    """One line of the events log, written from FORMS. Never text, names, addresses or keys from the phone. A form that
    is not there, or values that do not fit it, writes UNKNOWN_FORM instead: nothing is raised, no value is written."""
    try:
        text = FORMS.get(form) if isinstance(form, str) else None
        line = text.format(*map(word, values)) if text and places(text) == len(values) else UNKNOWN_FORM
    except (KeyError, IndexError, ValueError, TypeError):
        line = UNKNOWN_FORM
    try:
        private_dir(STATE)
        if EVENTS.exists() and EVENTS.stat().st_size > 300_000:
            keep = week(EVENTS.read_text(errors="replace").splitlines())
            write_file(EVENTS, "\n".join(keep[-1500:]) + "\n")
        # setup also writes here, from a terminal whose umask would let others read
        fd = os.open(EVENTS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as f:
            os.fchmod(fd, 0o600)
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
    except OSError:                  # a full disk must not stop what is being logged
        pass


def week(lines):
    """The lines of the last seven days. A line that does not start with a time is kept with its last one."""
    cut = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 7 * 86400))
    return [x for x in lines if x[:19] >= cut]


def write_file(path, text):
    """Whole file or nothing, readable by this user only."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def read_state(stale=90):
    """The state file, or None when the service is not running."""
    try:
        d = json.loads(STATE_FILE.read_text())
        return d if time.time() - d["time"] <= stale else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def out(*cmd, t=8, env=None):
    """Run a short command: (ok, its output)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=t, errors="replace", env=env)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def own_address(text):
    """This computer's tailnet address from `tailscale status --json`, or "" when Tailscale is off or the address
    is not in 100.64.0.0/10."""
    try:
        d = json.loads(text)
        if d["BackendState"] == "Running":
            for a in d["Self"]["TailscaleIPs"]:
                if ipaddress.ip_address(a) in TAILNET:
                    return a
    except (ValueError, KeyError, TypeError):
        pass
    return ""


def tailscale_ip():
    return own_address(out("tailscale", "status", "--json", "--peers=false")[1])


def lan_addresses():
    """This computer's usable IPv4 LAN addresses from the kernel's view: RFC1918/link-local only, no loopback,
    Tailscale/CGNAT or public address, no virtual interface, deduplicated and in a stable order (the default-route
    interface first, then by interface and address). Empty when there is none."""
    ok, text = out("ip", "-4", "-o", "addr", "show", "scope", "global")
    if not ok:
        return []
    default = default_route_device()
    found = {}
    for line in text.splitlines():
        cols = line.split()
        if "inet" not in cols:
            continue
        at = cols.index("inet")
        if at + 1 >= len(cols) or not cols or not cols[0].endswith(":"):
            continue
        iface = cols[1].split("@")[0] if len(cols) > 1 else ""
        if not iface or iface.startswith(_VIRTUAL_IFACE):
            continue
        try:
            ip = ipaddress.ip_interface(cols[at + 1]).ip
        except ValueError:
            continue
        if ip.version != 4 or ip.is_loopback or ip.is_unspecified or ip in TAILNET:
            continue
        if not any(ip in net for net in LAN_NETS):
            continue
        found.setdefault(str(ip), (iface, ip))
    ordered = sorted(found.values(), key=lambda x: (x[0] != default, x[0], int(x[1])))
    seen = set()
    result = []
    for _, ip in ordered:
        if str(ip) not in seen:
            seen.add(str(ip))
            result.append(str(ip))
    return result


def link_addresses(transport):
    """The addresses the chosen transport listens on: the tailnet address, or the LAN addresses; empty if unavailable."""
    if transport == "lan":
        return lan_addresses()
    if transport == "tailscale":
        ip = tailscale_ip()
        return [ip] if ip else []
    return []


HOST_ID = re.compile(r"[0-9a-f]{16}")


def host_id(folder=None):
    """This computer's opaque 16-hex installation id, or "" when the file is missing or malformed."""
    path = (Path(folder) if folder is not None else LINK) / "host.id"
    try:
        text = path.read_text().strip()
    except OSError:
        return ""
    return text if HOST_ID.fullmatch(text) else ""


def set_up():
    """Whether setup has made the certificates the link needs."""
    return all((LINK / n).exists() for n in ("computer.key", "computer.crt", "bridge.crt"))


NOTIFY_LIMIT = 5                            # s a pop-up may take to reach the bus


_OFF_SAID = set()                           # the reasons the log has had: each one line, once


def _popup_off(reason):
    if reason not in _OFF_SAID:
        _OFF_SAID.add(reason)
        log("popup_off", reason)


async def notify(summary, body="", *, escaped=False, **more):
    """One pop-up over the session bus (service/bus.py: session_address() and notify(address, summary, body,
    **more), which gives the id or None). Never through a program: every account on the computer can read a
    program's arguments. Without a bus the pop-up is skipped and the log says so once.
    Phone-controlled text is escaped here unless the caller already escaped it (`escaped=True`)."""
    if not escaped:
        summary, body = escape_popup(summary), escape_popup(body)
        if "app" in more:
            more["app"] = escape_popup(more["app"])
    try:
        import bus
    except ImportError:
        _popup_off("no_bus_module")
        return None
    address = bus.session_address()
    if not address:
        _popup_off("no_session_bus")
        return None
    try:                                        # a bus that does not answer does not hold the service's tasks
        return await asyncio.wait_for(bus.notify(address, summary, body, **more), NOTIFY_LIMIT)
    except asyncio.TimeoutError:
        _popup_off("bus_slow")
        return None


async def popup(text, replace=0, app=None):
    """A pop-up with the phone's name as its title, sent under that name or under `app`. `replace` takes an earlier
    one's id, to take its place. Its text is escaped by notify."""
    name = PHONE["name"]
    return await notify(name, text, app=app or name, replaces=replace)


def end_group(p):
    """End a child that runs in a session of its own, with everything it started."""
    with contextlib.suppress(OSError):
        os.killpg(p.pid, signal.SIGKILL)


async def run_ok(*cmd, t=8):
    """True when a short command exits 0 within `t` s; False when it fails, cannot start, or runs past `t`."""
    p = None
    try:
        p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.DEVNULL,
                                                 stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        return await asyncio.wait_for(p.wait(), t) == 0
    except (OSError, asyncio.TimeoutError):
        return False
    finally:
        if p is not None and p.returncode is None:
            end_group(p)


async def capture(*cmd, t=8):
    """The output of a short command, without holding up the loop; "" when it fails. A command that runs past `t` s,
    or whose caller is cancelled, is ended with everything it started."""
    p = None
    try:
        p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        text, _ = await asyncio.wait_for(p.communicate(), t)
        return text.decode(errors="replace")
    except (OSError, asyncio.TimeoutError):
        return ""
    finally:
        if p is not None and p.returncode is None:
            end_group(p)
            await p.wait()


def tailnet_status(text):
    """(Tailscale is running here, the addresses it gives this computer that lie in ALLOWED_NETS)."""
    try:
        d = json.loads(text)
        if d["BackendState"] != "Running":
            return False, []
        own = d["Self"]["TailscaleIPs"]
    except (ValueError, KeyError, TypeError):
        return False, []
    return True, [a for a in own if _in_nets(a)]


def _in_nets(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in net for net in ALLOWED_NETS)


def default_route_device():
    """The interface of the default route, from the kernel's table, or None."""
    try:
        with ROUTES.open() as f:
            for line in f.read().splitlines()[1:]:
                cols = line.split()
                if len(cols) > 1 and cols[1] == "00000000":
                    return cols[0]
    except OSError:
        pass
    return None


def network_kind():
    """"wifi" or "cable" when this computer's default route goes over Wi-Fi or a cable; "other"; or None when
    there is no default route at all."""
    dev = default_route_device()
    if not dev:
        return None
    try:
        if (SYS_NET / dev / "wireless").exists():
            return "wifi"
        return "cable" if (SYS_NET / dev / "type").read_text().strip() == "1" else "other"
    except OSError:
        return "other"


async def setup_child(step, flag, limit=None):
    """Run `pocketside setup STEP FLAG` as a child in a session of its own: (code, the sentence of its last line).
    The code is "" when it went well, and "failed" when it printed none, could not start, or ran past `limit` s. Past
    `limit`, the child's group gets SIGTERM so setup can close its own adb server; one still alive after 5 s is
    SIGKILLed and Pocketside's own adb server is ended from here."""
    cmd = [sys.executable, "-I", str(APP / "pocketside"), "setup", *([step] if step else []), flag]
    p = None
    ended = False
    try:
        p = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        text, _ = await asyncio.wait_for(p.communicate(), limit)
    except asyncio.TimeoutError:
        if p is not None and p.returncode is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGTERM)       # let setup run its own cleanup (its adb server) first
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(p.wait(), 5)
        return "failed", ""
    except OSError:
        return "failed", ""
    finally:
        if p is not None and p.returncode is None:
            ended = True
            end_group(p)
            await p.wait()
        if ended:
            await end_own_adb()
    m = re.search(rb"code=([a-z_]*)\s*$", text)
    lines = text[:m.start() if m else len(text)].decode(errors="replace").strip().splitlines()
    sentence = lines[-1].partition(": ")[2] if lines else ""      # setup prints "step: sentence" last
    return (m.group(1).decode() if m else "failed"), sentence


async def end_own_adb():
    """End Pocketside's own adb server, the one setup starts (port 5041, HOME=<config>/adb, no mDNS), after a setup
    child was killed so it could not close the server itself. Never touches the person's own adb server."""
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(CONFIG / "adb"), "LANG": "C.UTF-8",
           "ANDROID_ADB_SERVER_PORT": "5041", "ADB_MDNS_AUTO_CONNECT": "0"}
    p = None
    try:
        p = await asyncio.create_subprocess_exec("adb", "kill-server", env=env, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                                                 start_new_session=True)
        await asyncio.wait_for(p.wait(), 6)
    except (OSError, asyncio.TimeoutError):
        pass
    finally:
        if p is not None and p.returncode is None:
            end_group(p)
            await p.wait()


IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x8, 0x40, 0x80, 0x100, 0x200


def version_tuple(text):
    """(major, minor, patch) of "1.2.3", or None when the text is not three numbers."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", text):
        return None
    return tuple(int(x) for x in text.split("."))


def phone_json():
    """Setup's phone.json as a dict, or None when it is missing or broken."""
    try:
        d = json.loads((CONFIG / "phone.json").read_text())
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def plugin_place():
    """The plugin's folder: the top-level key `plugin` of placed.json, where setup writes it. None while placed.json is
    missing or broken, or has no such key."""
    try:
        what = json.loads(PLACED.read_text()).get("plugin")
    except (OSError, ValueError, AttributeError):
        return None
    return Path(what).expanduser() if isinstance(what, str) and what else None


def plugin_version(folder):
    """The version in the plugin's manifest.json, as a tuple; None when the folder or the file is missing or broken."""
    if folder is None:
        return None
    try:
        d = json.loads((folder / "manifest.json").read_text())
    except (OSError, ValueError):
        return None
    return version_tuple(d.get("version")) if isinstance(d, dict) else None


class Watch:
    """Calls `kick` when a file named in `names`, in one of the watched folders, is written, made, moved or removed
    (inotify, through the C library). Without inotify nothing is watched, and callers still look now and then."""

    def __init__(self, names, kick):
        self.names, self.kick, self.lib, self.folders, self.fd = set(names), kick, None, set(), -1
        try:
            self.lib = ctypes.CDLL(None, use_errno=True)
            self.fd = self.lib.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        except (OSError, AttributeError):
            pass
        if self.fd >= 0:
            asyncio.get_running_loop().add_reader(self.fd, self._read)

    def watch(self, folder):
        """Watch a folder; one that is not there yet is tried again at the next call."""
        if self.fd < 0 or folder is None or str(folder) in self.folders:
            return
        mask = IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE
        if self.lib.inotify_add_watch(self.fd, os.fsencode(folder), mask) >= 0:
            self.folders.add(str(folder))

    def _read(self):
        try:
            data = os.read(self.fd, 65536)
        except OSError:
            return
        hit, at = False, 0
        while at + 16 <= len(data):                       # wd, mask, cookie, length, then the name
            _, _, _, size = struct.unpack_from("iIII", data, at)
            name = data[at + 16:at + 16 + size].rstrip(b"\0").decode(errors="replace")
            hit = hit or name in self.names
            at += 16 + size
        if hit:
            self.kick()
