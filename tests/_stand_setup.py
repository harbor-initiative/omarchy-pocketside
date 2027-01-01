#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stand-ins for the setup tests: the phone's pairing page, the app's receiver, the helper that starts on the phone,
Tailscale, systemd's user units and scrcpy. Started under the names it stands for, through symlinks that SetupBox
makes in the test's own folder. It adds to tests/_stand_adb.py and changes nothing in it; the phone's state lives in
the same phone.json, and the service's state is written where Pocketside reads it, in the test's runtime folder.
"""
import base64
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402
import _stand_adb as base  # noqa: E402

PKG = base.PKG
PHONE_NAMES = ("getprop", "pm", "cmd", "settings", "am", "dumpsys", "app_process", "ip")
COMPUTER_NAMES = ("tailscale", "systemctl", "scrcpy", "wl-copy")


def computer_state():
    path = base.STATE / "computer.json"
    if not path.exists():
        return {"tailscale": "Running", "ip": "100.64.0.7", "service": False, "scrcpy": "5.0.1"}
    return json.loads(path.read_text())


def save_computer(c):
    (base.STATE).mkdir(parents=True, exist_ok=True)
    (base.STATE / "computer.json").write_text(json.dumps(c))


def runtime_dir():
    return base.STATE.parent / "run" / "pocketside"


def helper_running(st):
    """The helper runs when the pid it wrote is a live process (the stand's own helper). A phone on another tailnet
    runs its helper, but the helper's link to this computer does not come up, so the state reports it as not linked."""
    if st.get("other_tailnet"):
        return False
    try:
        pid = int((base.STATE / "files" / "pid").read_text())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def publish(st):
    """Pocketside's state file, as the service would write it while it runs."""
    if not computer_state().get("service"):
        return
    folder = runtime_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    up = helper_running(st)
    phone = {"name": st.get("model"), "model": st.get("model"), "connected": up, "bridge": up,
             "app": bool(st.get("app_up")) and up, "battery": 80, "charging": False, "locked": st.get("locked")}
    body = {"v": 1, "time": int(time.time()), "version": "0.2.0", "proto": 1, "phone": phone,
            "screen": {"state": "closed", "error": None}, "needs": None, "ready": [], "broken": [], "on": {}}
    tmp = folder / "state.json.tmp"
    tmp.write_text(json.dumps(body))
    os.replace(tmp, folder / "state.json")


# ---------- the host: the pairing page, Tailscale, systemd, scrcpy

def connect_lines(st):
    """The connect announcements as avahi writes them: the name adb-<serial>-<suffix>, with ' (2)' behind it when
    another phone already has that name; the TXT serial is left out when the device says so."""
    lines = []
    for dev in st["announced"]:
        host, port = dev["address"].rsplit(":", 1)
        name_serial = dev.get("name_serial") or dev["serial"]
        if dev.get("escape_name"):
            name_serial = "".join(f"\\{ord(c):03d}" if c.isalpha() else c for c in name_serial)
        suffix = " (2)" if dev.get("name_taken") else ""
        txt = "" if dev.get("no_txt") or not dev.get("serial") else f'"serial={dev["serial"]}" '
        family = dev.get("family", "IPv4")
        lines.append(f'=;wlan0;{family};adb-{name_serial}-{dev.get("name_suffix", "abcdef")}{suffix};'
                     f'_adb-tls-connect._tcp;local;phone.local;{host};{port};{txt}"name={st["model"]}"')
    return lines


def pairing_lines(st):
    out = []
    for dev in st.get("pairing", []):
        host, port = dev["address"].rsplit(":", 1)
        out.append(f'=;wlan0;IPv4;adb-{st["serial"]}-abcd (AB);_adb-tls-pairing._tcp;local;phone.local;{host};{port};')
    return out


def tailscale(args):
    c = computer_state()
    if args[:2] == ["status", "--json"]:
        if c["tailscale"] != "Running":
            print(json.dumps({"BackendState": c["tailscale"], "Self": {"TailscaleIPs": []}}))
        else:
            print(json.dumps({"BackendState": "Running", "Self": {"TailscaleIPs": [c["ip"], "fd7a::1"]}}))
        return 0
    if args[:1] == ["up"]:
        c["tailscale"] = "Running"
        save_computer(c)
        return 0
    return 1


def systemctl(args):
    c = computer_state()
    if args[:1] == ["--user"]:
        args = args[1:]
    verb = args[0] if args else ""
    if verb in ("enable", "disable"):
        # enabling makes the link in the target's wants folder; disabling takes it away
        link = Path(os.environ["HOME"]) / ".config/systemd/user/graphical-session.target.wants/pocketside.service"
        link.unlink(missing_ok=True)
        if verb == "enable":
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(Path(os.environ["HOME"]) / ".config/systemd/user/pocketside.service")
        return 0
    if verb == "start":
        if c.get("systemctl_fails"):
            return 1
        c["service"] = True
        save_computer(c)
        publish(base.load())
        return 0
    if verb == "stop":
        c["service"] = False
        save_computer(c)
        (runtime_dir() / "state.json").unlink(missing_ok=True)
        return 0
    if verb == "is-active":
        return 0 if c.get("service") else 3
    return 0


def scrcpy(args):
    if args[:1] == ["--version"]:
        print(f"scrcpy {computer_state().get('scrcpy', '5.0.1')}")
        return 0
    return 1


# ---------- the phone: the app's receiver, the helper, the Tailscale address

def app_certificate():
    """The app's own certificate (base64 of its DER), made once by openssl and kept in the stand."""
    pem = base.STATE / "app-cert.pem"
    if not pem.exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-days", "2", "-subj", "/CN=pocketside app stand", "-keyout", str(base.STATE / "app-key.pem"),
                        "-out", str(pem)], check=True, capture_output=True, timeout=30)
    der = subprocess.run(["openssl", "x509", "-in", str(pem), "-outform", "DER"], capture_output=True, check=True,
                         timeout=30).stdout
    return base64.b64encode(der).decode()


def options(args):
    found, i = {}, 0
    while i < len(args):
        if args[i] in ("--es", "--ei", "--ez") and i + 2 < len(args):
            found[args[i + 1]] = args[i + 2]
            i += 3
        else:
            i += 1
    return found


def receive(st, args):
    """What the app's receiver answers (Setup.java): a bad argument, another computer's keys, its own key lost, or a
    failure, and otherwise its own certificate."""
    got = options(args)
    host, port, cert = got.get("host", ""), got.get("port", ""), got.get("cert", "")
    try:
        addr = ipaddress.IPv4Address(host)
        in_tailnet = any(addr in ipaddress.IPv4Network(net) for net in
                         ("100.64.0.0/10", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        base64.b64decode(cert, validate=True)
    except ValueError:
        in_tailnet, cert = False, ""
    if not in_tailnet or not port.isdigit() or not 1 <= int(port) <= 65535 or not cert:
        return 'data="bad_argument"'
    if st.get("app_fails"):
        return 'data="failed RuntimeException"'
    known = st.get("app_cert")
    if known and known != cert:
        if got.get("replace") != "true":
            return 'data="other_computer"'
        st["app_cert"], st["app_up"] = None, False
        known = None
    if known and st.get("app_key_lost"):
        return 'data="key_gone"'
    st["app_cert"], st["app_host"], st["app_port"] = cert, host, int(port)
    st["app_up"] = True
    return f'data="{app_certificate()}"'


def am(st, args):
    """`am broadcast`: Tailscale's switch-on, and the app's receiver. Other actions say the usual result."""
    if args[:1] != ["broadcast"]:
        return 0
    if "com.tailscale.ipn.CONNECT_VPN" in args:
        st["tailscale_on"] = not st.get("tailscale_refuses")
        base.save(st)
        print("Broadcast completed: result=0")
        return 0
    if "--es" in args and "cert" in args:
        answer = receive(st, args)
        base.save(st)
        print(f"Broadcast completed: result=0, {answer}")
        return 0
    if "END" in " ".join(args):
        st["app_up"] = False
        base.save(st)
        print('Broadcast completed: result=0, data="ended"')
        return 0
    print("Broadcast completed: result=0")
    return 0


def ip(st, args):
    if st.get("tailscale_on"):
        print("2: wlan0    inet 100.64.0.9/32 scope global wlan0")
    print("1: lo    inet 127.0.0.1/8 scope host lo")
    return 0


def app_process(st, args):
    if "Bridge" in args and "run" in args and st.get("helper_fails"):
        return 1
    if "Bridge" in args and "keys" in args and not (base.STATE / "bridge-cert.pem").exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-days", "2", "-subj", "/CN=pocketside bridge stand", "-keyout",
                        str(base.STATE / "bridge-key.pem"), "-out", str(base.STATE / "bridge-cert.pem")],
                       check=True, capture_output=True, timeout=30)
    return base.app_process(st, args)


APP_CODE_NOW = 200          # the version code of this copy's app: 0.2.0 as phone/build.sh counts it


def phone(name, args):
    st = base.load()
    if name == "pm" and args[:2] == ["path", "com.tailscale.ipn"]:
        if st.get("tailscale_app", True):
            print("package:/data/app/com.tailscale.ipn/base.apk")
        return 0
    if name == "dumpsys" and args[:1] == ["package"]:
        print(f"    versionCode={st.get('app_code', APP_CODE_NOW)} minSdk=34")
        return base.phone(name, args)
    if name == "am":
        return am(st, args)
    if name == "ip":
        return ip(st, args)
    if name == "app_process":
        return app_process(st, args)
    return base.phone(name, args)


# ---------- dispatch

def adb(argv, stdin_text):
    st = base.load()
    args = argv[1:]
    if args[:1] == ["connect"] and args[1:] and not paired(st) and not st.get("accepts_all"):
        print(f"failed to authenticate to {args[1]}")
        return 1
    code = base.host(argv, stdin_text)
    if "install" in args and code == 0:
        st = base.load()
        st["app_code"] = APP_CODE_NOW      # an installed app is this copy's app
        base.save(st)
    return code


def paired(st):
    return base.key_file() in [d["key"] for d in st["paired"]]


REPO = HERE.parent


MARK = ".pk-box"        # written by the test that makes a box; the product's own environment does not pass it on


def keep_state_apart():
    """The stand's state must sit in a test's box: a pk-* folder that carries MARK and holds bin/, and is never inside
    the repository. The product's child processes do not keep the test's environment, so the box is checked by its
    own files. Anything else stops here, with one sentence, and nothing is written."""
    state = base.STATE.resolve()
    box = state.parent
    if not (state.name == "stand" and box.name.startswith("pk-") and (box / MARK).is_file()
            and (box / "bin").is_dir() and not box.is_relative_to(REPO)):
        sys.stderr.write("the stand-in's state is not in its test's temporary folder: nothing was done\n")
        sys.exit(3)


def main():
    keep_state_apart()
    name = Path(sys.argv[0]).name
    if name in COMPUTER_NAMES:
        handlers = {"tailscale": tailscale, "systemctl": systemctl, "scrcpy": scrcpy,
                    "wl-copy": lambda args: 0}
        return handlers[name](sys.argv[1:])
    if name == "adb":
        takes_input = "shell" in sys.argv or "pair" in sys.argv
        stdin_text = sys.stdin.read() if takes_input and not sys.stdin.isatty() else None
        base.log_call(sys.argv, stdin_text)
        code = adb(sys.argv, stdin_text)
    elif name == "avahi-browse":
        st = base.load()
        if "_adb-tls-pairing._tcp" in sys.argv:
            # a page that appears only after `pairing_after` looks: the phone is slow to open it
            st["pair_looks"] = st.get("pair_looks", 0) + 1
            base.save(st)
            shown = pairing_lines(st) if st["pair_looks"] > st.get("pairing_after", 0) else []
            print("\n".join(shown))
        else:
            print("\n".join(connect_lines(st)))
        code = 0
    else:
        code = phone(name, sys.argv[1:])
    st = base.load()
    publish(st)
    return code


if __name__ == "__main__":
    sys.exit(main())
