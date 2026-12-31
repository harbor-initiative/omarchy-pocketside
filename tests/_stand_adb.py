#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stand-in for adb and avahi-browse, and for the few phone programs a script on the phone calls (getprop, pm,
cmd, settings, am, dumpsys, app_process). It is chosen by the name it is started under, through symlinks made by
tests/_stand.py. A fake phone is kept in PK_STAND_STATE/phone.json; every adb call is written to calls.log there.

The stand-in copies the odd behaviour of the real tools that the product must survive: an error in the text with
exit 0, a device that is offline or unauthorized, a hang, a very long answer, CRLF, control characters. Its
"mode" in phone.json picks one of them. It refuses to run for another server port than 5041.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

# the fake phone lives beside the bin folder that holds the symlinks this file is started through
STATE = Path(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))) / "stand"
PHONE = STATE / "phone.json"
PHONE_DIR = "/data/local/tmp/pocketside"
PKG = "io.github.harbor_initiative.pocketside"


def load():
    return json.loads(PHONE.read_text())


def save(st):
    PHONE.write_text(json.dumps(st))


def log_call(argv, stdin_text):
    rec = {"argv": argv[1:], "port": os.environ.get("ANDROID_ADB_SERVER_PORT"), "home": os.environ.get("HOME"),
           "mdns": os.environ.get("ADB_MDNS_AUTO_CONNECT"), "stdin_len": len(stdin_text or ""),
           "stdin": stdin_text if argv[1:2] == ["-s"] and "shell" in argv else None}
    with open(STATE / "calls.log", "a") as f:
        f.write(json.dumps(rec) + "\n")


def key_file():
    """adb makes its own key in $HOME/.android the first time it is used; the stand does the same."""
    folder = Path(os.environ["HOME"]) / ".android"
    pub = folder / "adbkey.pub"
    if not pub.exists():
        folder.mkdir(parents=True, exist_ok=True)
        pub.write_text(base64.b64encode(hashlib.sha512(os.urandom(32)).digest() * 17).decode() + " pocketside@stand\n")
    return pub.read_text().strip()


def md5_form(key_line):
    digest = hashlib.md5(base64.b64decode(key_line.split()[0])).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, 32, 2))


def odd(text, mode):
    """What the mode does to an answer that came back."""
    if mode == "crlf":
        return text.replace("\n", "\r\n")
    if mode == "ctrl":
        return text + "\x1b[31mred\x07 \x00\n"
    return text


# ---------- the host side: adb and avahi-browse

def avahi(st):
    out = []
    for dev in st["announced"]:
        host, port = dev["address"].rsplit(":", 1)
        # a record may leave out its TXT serial; the service name then carries the serial alone, as Android 14 to 16
        # announce it. avahi escapes the letters of a name as backslash and three decimal digits when asked to.
        name_serial = dev.get("name_serial") or dev["serial"]
        if dev.get("escape_name"):
            name_serial = "".join(f"\\{ord(c):03d}" if c.isalpha() else c for c in name_serial)
        txt = f'"serial={dev["serial"]}" ' if dev.get("serial") else ""
        family = dev.get("family", "IPv4")
        out.append(f'=;wlan0;{family};adb-{name_serial}-abcdef;_adb-tls-connect._tcp;local;phone.local;{host};{port};'
                   f'{txt}"name={st["model"]}"')
    print("\n".join(out))
    return 0


def host(argv, stdin_text):
    st = load()
    args = argv[1:]
    if os.environ.get("ANDROID_ADB_SERVER_PORT") != "5041":
        print("stand: this stand-in only answers the own server port 5041", file=sys.stderr)
        return 9
    key_file()                      # as adb does: its key is made at its first use
    serial = None
    if args[:1] == ["-s"]:
        serial, args = args[1], args[2:]
    cmd = args[0] if args else ""
    mode = st.get("mode", "")
    if mode == "hang":
        time.sleep(600)
    if cmd == "shell" and st.get("slow_shell"):
        time.sleep(float(st["slow_shell"]))
    if mode == "exit0err":
        print("adb: error: failed to check server version: closed")
        return 0
    if cmd == "devices":
        print("List of devices attached")
        for addr in st["connected"]:
            state = "offline" if mode == "offline" else "device"
            print(f"{addr}\t{state}")
        return 0
    if cmd == "connect":
        addr = args[1]
        if addr in st["reachable"]:
            if addr not in st["connected"]:
                st["connected"].append(addr)
                save(st)
            print(f"connected to {addr}")
            return 0
        print(f"failed to connect to '{addr}': Connection refused")
        return 1
    if cmd == "disconnect":
        st["connected"] = [a for a in st["connected"] if a != args[1]]
        save(st)
        print(f"disconnected {args[1]}")
        return 0
    if cmd == "pair":
        code = (stdin_text or "").strip()
        hosts = {a.rsplit(":", 1)[0] for a in st["reachable"]}      # pairing uses its own port on the phone
        if code == st["pair_code"] and args[1].rsplit(":", 1)[0] in hosts:
            key = key_file()
            if key not in [d["key"] for d in st["paired"]]:
                st["paired"].append({"key": key, "md5": md5_form(key)})
                save(st)
            remember_host(st, args[1].rsplit(":", 1)[0])
            print(f"Successfully paired to {args[1]} [guid=adb-{st['serial']}-abcd]")
            return 0
        if st.get("page_moves"):
            # the phone closes its pairing page after a wrong code and opens another one on a new port
            for dev in st.get("pairing", []):
                host_part, port_part = dev["address"].rsplit(":", 1)
                dev["address"] = f"{host_part}:{int(port_part) + 1}"
            save(st)
        print("error: protocol fault (couldn't read status message): Success")
        return 0 if mode == "pair_exit0" else 1
    if cmd == "kill-server":
        return 0
    if cmd == "start-server":
        print("* daemon started successfully")
        return 0
    if cmd == "get-serialno" and serial:
        print(st["serial"])
        return 0
    if serial is None or serial not in st["connected"]:
        print(f"error: device '{serial}' not found" if serial else "error: no devices/emulators found")
        return 1
    if mode == "offline":
        print("error: device offline")
        return 1
    if mode == "unauthorized":
        print("error: device unauthorized. This adb server's $ADB_VENDOR_KEYS is not set")
        return 1
    if cmd == "get-state":
        print("device")
        return 0
    if cmd == "reverse":                       # the forwards of the phone, kept in its state
        rules = st.setdefault("reverse", {})
        if args[1:2] == ["--list"]:
            for port, target in sorted(rules.items(), key=lambda kv: int(kv[0])):
                print(f"(reverse) tcp:{port} {target}")
            return 0
        if args[1:2] == ["--remove"]:
            rules.pop(args[2].split(":", 1)[1], None)
        else:
            rules[args[1].split(":", 1)[1]] = args[2]
        save(st)
        return 0
    if cmd == "shell":
        script = stdin_text if args[1:] == ["sh"] else " ".join(args[1:]) + "\n"
        if mode == "long":
            sys.stdout.write("x" * 5_000_000)
            return 0
        return run_phone_shell(script, st, mode)
    if cmd == "push":
        local, remote = args[1], args[2]
        if not remote.startswith(PHONE_DIR + "/"):
            print(f"adb: error: failed to copy '{local}' to '{remote}': No such file or directory")
            return 1
        size = os.path.getsize(local)
        if st["free_bytes"] < size:
            print(f"adb: error: failed to copy '{local}' to '{remote}': No space left on device")
            return 1
        dest = STATE / "files" / remote[len(PHONE_DIR) + 1:]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, dest)
        if mode == "corrupt":
            dest.write_bytes(b"x" + dest.read_bytes())
        print(f"{local}: 1 file pushed, 0 skipped. 1.0 MB/s")
        return 0
    if cmd == "install":
        apk = args[-1]
        if st["install_result"] != "Success":
            text = st["install_result"]
            print(f"Performing Streamed Install\nFailure [{text}]")
            return 1
        dest = STATE / "apps" / PKG / "base.apk"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(apk, dest)
        st["installed"] = PKG
        save(st)
        print("Performing Streamed Install\nSuccess")
        return 0
    if cmd == "uninstall":
        if st["installed"] != args[1]:
            print("Failure [DELETE_FAILED_INTERNAL_ERROR]")
            return 1
        shutil.rmtree(STATE / "apps" / args[1], ignore_errors=True)
        st["installed"] = None
        save(st)
        print("Success")
        return 0
    if cmd == "pull":
        remote, local = Path(args[1]), Path(args[2])
        if not remote.is_file():
            print(f"adb: error: remote object '{remote}' does not exist")
            return 1
        shutil.copyfile(remote, local)
        print(f"{remote}: 1 file pulled, 0 skipped. 1.0 MB/s")
        return 0
    print(f"adb: unknown command {cmd!r}")
    return 1


def run_phone_shell(script, st, mode):
    """The script runs on this computer with the phone's commands on the PATH, and the phone folder moved into the
    stand's own folder."""
    (STATE / "files").mkdir(exist_ok=True)
    text = script.replace(PHONE_DIR, str(STATE / "files"))
    env = {"PATH": f"{STATE.parent / 'phonebin'}:/usr/bin:/bin", "HOME": "/nonexistent"}
    p = subprocess.run(["sh"], input=text, capture_output=True, text=True, timeout=30, env=env)
    out = odd(p.stdout + p.stderr, mode)
    sys.stdout.write(out)
    return 0


# ---------- the phone side: what its commands answer

def phone(name, args):
    st = load()
    if name == "settings" and "device_name" in args:          # Settings.Global.DEVICE_NAME, nothing else here
        if args[0] == "get":
            print(st.get("device_name") or "null")
        elif args[0] == "put" and refused(st, "device_name"):
            return 1
        elif args[0] == "put":
            st["device_name"] = args[-1]
            save(st)
        elif args[0] == "delete":
            st.pop("device_name", None)
            save(st)
        return 0
    if name == "dumpsys" and args[:1] == ["battery"]:
        print(f"  temperature: {st.get('temperature', 300)}")          # tenths of a degree, as dumpsys prints it
        return 0
    if name == "dumpsys" and args[:2] == ["window", "policy"]:
        print(f"    mSecure={'true' if st.get('secure') else 'false'}")
        return 0
    if name == "getprop":
        values = {"ro.serialno": st["serial"], "ro.product.model": st["model"],
                  "ro.build.version.release": st["android"], "ro.build.version.sdk": str(st["sdk"]),
                  "ro.product.manufacturer": st["maker"], "ro.build.version.security_patch": st["patch"]}
        print(values.get(args[0], ""))
        return 0
    if name == "pm":
        return pm(st, args)
    if name == "cmd":
        return cmd(st, args)
    if name == "settings":
        print("null" if not st["listeners"] else ":".join(st["listeners"]))
        return 0
    if name == "am":
        print("Broadcast completed: result=0")
        return 0
    if name == "dumpsys":
        if args[:1] == ["wifi"]:
            if st.get("wifi_dumpsys") is not None:
                print(st["wifi_dumpsys"])
            else:
                text = _hotspot_text(st)
                if text:
                    print("SoftApConfiguration " + text)
            return 0
        if args[:1] == ["window"]:
            if st.get("lock_unknown"):
                return 0
            print(f"mShowingLockscreen={'true' if st['locked'] else 'false'}")
        elif args[:1] == ["package"]:
            code = version_code(STATE / "apps" / PKG / "base.apk") if st["installed"] else None
            if code is not None:
                print(f"    versionCode={code} minSdk=26 targetSdk=35")
            for perm in ("android.permission.POST_NOTIFICATIONS",
                         "android.permission.ACCESS_LOCAL_NETWORK"):
                print(f"    {perm}: granted={'true' if perm in st['granted'] else 'false'}")
        return 0
    if name == "app_process":
        return app_process(st, args)
    print(f"{name}: not part of the stand-in", file=sys.stderr)
    return 127


def version_code(apk):
    """The version code of an app of the stand-in: the member named w8/version-code-N in its apk, or None."""
    try:
        with zipfile.ZipFile(apk) as z:
            for name in z.namelist():
                m = re.fullmatch(r"w8/version-code-(\d+)", name)
                if m:
                    return int(m.group(1))
    except (OSError, zipfile.BadZipFile):
        return None
    return None


def remember_host(st, host):
    """What adb keeps of a phone it paired with: the phone's announced name, as a length byte and the name's bytes,
    in the known-hosts file of the adb folder (HOME)."""
    dev = next((d for d in st["announced"] if d["address"].rsplit(":", 1)[0] == host), None)
    if dev is None:
        return
    name = f"adb-{dev.get('name_serial') or dev['serial']}-{dev.get('name_suffix', 'abcdef')}"
    if dev.get("name_taken"):
        name += " (2)"
    data = name.encode()
    path = Path(os.environ["HOME"]) / ".android" / "adb_known_hosts.pb"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as f:
        f.write(bytes([len(data)]) + data)


def pm(st, args):
    if args[:1] == ["path"]:
        if st["installed"] == args[1]:
            print(f"package:{STATE / 'apps' / args[1] / 'base.apk'}")
        return 0
    if args[:1] == ["grant"] and st["installed"] and not refused(st, "notifications"):
        if args[2] == "android.permission.ACCESS_LOCAL_NETWORK" and refused(st, "local_network"):
            return 1
        if args[2] not in st["granted"]:
            st["granted"].append(args[2])
        save(st)
        return 0
    if args[:1] == ["revoke"]:
        st["granted"] = [p for p in st["granted"] if p != args[2]]
        save(st)
        return 0
    if args[:1] == ["clear"]:
        st["granted"], st["listeners"], st["whitelist"], st["appops"] = [], [], [], {}
        save(st)
        print("Success")
        return 0
    return 1


def refused(st, right):
    return right in st.get("refuse", [])


def _hotspot_text(st):
    """The hotspot SSID and passphrase a stand-in phone prints, or "" when it exposes neither."""
    if st.get("softap_config") is not None:
        return str(st["softap_config"])
    hot = st.get("hotspot") if isinstance(st.get("hotspot"), dict) else {}
    ssid = st.get("hotspot_ssid", hot.get("ssid"))
    key = st.get("hotspot_key", hot.get("key"))
    if isinstance(ssid, str) and ssid and isinstance(key, str) and key:
        return f"ssid={ssid} passphrase={key}\n"
    return ""


def cmd(st, args):
    if args[:2] == ["wifi", "get-softap-configuration"]:
        print(_hotspot_text(st), end="")
        return 0
    if args[:2] in (["notification", "allow_listener"], ["notification", "disallow_listener"]) \
            and refused(st, "listener"):
        return 0
    if args[:2] == ["notification", "allow_listener"] and refused(st, "listener_back"):
        return 0
    if args[:1] == ["deviceidle"] and len(args) > 2 and refused(st, "battery"):
        return 0
    if args[:1] == ["appops"] and args[1] == "set" and refused(st, "overlay" if args[3] == "SYSTEM_ALERT_WINDOW"
                                                                 else "sensitive"):
        return 0
    if args[:2] == ["notification", "allow_listener"]:
        st["listeners"] = sorted(set(st["listeners"]) | {args[2]})
    elif args[:2] == ["notification", "disallow_listener"]:
        st["listeners"] = [x for x in st["listeners"] if x != args[2]]
    elif args[:1] == ["deviceidle"]:
        if len(args) == 1 or args[1] == "whitelist" and len(args) == 2:
            print("\n".join(f"Whitelist (user 0) : {p}" for p in st["whitelist"]))
            return 0
        flag = args[2]
        pkg = flag[1:]
        if flag.startswith("+"):
            st["whitelist"] = sorted(set(st["whitelist"]) | {pkg})
        else:
            st["whitelist"] = [p for p in st["whitelist"] if p != pkg]
    elif args[:2] == ["clipboard", "set-primary-clip"]:
        st["clip"] = args[2]
    elif args[:1] == ["appops"] and args[1] == "get":
        if not st.get("appops_get_blank"):
            print(f"{args[3]}: {st['appops'].get(args[3], 'default')}")
    elif args[:1] == ["appops"] and args[1] == "set":
        st["appops"][args[3]] = args[4]
    else:
        return 1
    save(st)
    return 0


def process_start(pid):
    """The start time of a process as /proc gives it: the same for as long as that process lives, so it tells a
    process from another one that later has the same pid."""
    with open(f"/proc/{pid}/stat", "rb") as f:
        return f.read().rsplit(b")", 1)[1].split()[19].decode()


def app_process(st, args):
    if "Bridge" in args and "keys" in args:
        if not os.environ.get("POCKETSIDE_DIR"):
            print("POCKETSIDE_DIR missing", file=sys.stderr)
            return 2
        pem = STATE / "bridge-cert.pem"
        print(pem.read_text() if pem.exists() else "")
        return 0
    if "Bridge" in args and "run" in args:
        # the bridge's own name is its first argument, as app_process --nice-name sets it
        proc = subprocess.Popen(["pocketside-bridge", "-I", "-c", "import time; time.sleep(600)"],
                                executable=sys.executable, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        with (STATE / "started.txt").open("a") as f:      # who started it, for the box to end: pid and start time
            f.write(f"{proc.pid} {process_start(proc.pid)}\n")
        folder = STATE / "files"
        pd = os.environ.get("POCKETSIDE_DIR", "")
        base = str(folder)
        for prefix in (PHONE_DIR, base):
            if pd == prefix or pd.startswith(prefix + "/"):
                rel = [x for x in pd[len(prefix):].strip("/").split("/") if x]
                if ".." not in rel:
                    folder = folder.joinpath(*rel)
                break
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "pid").write_text(str(proc.pid))
        return 0
    if "Unpair" in args:
        cp = os.environ.get("CLASSPATH", "")
        if cp.startswith(PHONE_DIR + "/"):
            rel = [x for x in cp[len(PHONE_DIR) + 1:].strip("/").split("/") if x]
            if ".." in rel or not (STATE / "files").joinpath(*rel).is_file():
                return 1
        return unpair(st, args[args.index("Unpair") + 1:])
    return 1


def unpair(st, args):
    """The unpair steps of the phone bridge, on the list the stand keeps. This Android acts on the MD5 form only, so
    the form that is listed by its key does nothing and the MD5 form does the work."""
    key, md5 = args[0], args[1]
    go = len(args) > 2 and args[2] == "go"

    def hit(d):
        return d["key"].split()[0] == key or d["md5"].upper() == md5.upper()

    matching = [d for d in st["paired"] if hit(d)]
    print(f"listed {len(st['paired'])}, matching {len(matching)}")
    if len(matching) != 1 or not go:
        return 0
    if st.get("unpair_fails"):
        print('Exception in thread "main" java.lang.SecurityException: MANAGE_DEBUGGING')
        return 1
    listed_key = matching[0]["key"]
    for form, label in ((listed_key, "as listed: "), (md5, "as MD5: ")):
        st = load()
        if form == md5:
            st["paired"] = [d for d in st["paired"] if d["md5"].upper() != md5.upper()]
            save(st)
        left = [d for d in st["paired"] if hit(d)]
        print(f"{label}listed {len(st['paired'])}, matching {len(left)}")
        if not left:
            return 0
    return 0


def main():
    """Only adb reads standard input, and only for a shell script or a pairing code. A phone program never does:
    its standard input is the rest of the script that the phone's shell is reading."""
    name = Path(sys.argv[0]).name
    if name == "adb":
        takes_input = "shell" in sys.argv or "pair" in sys.argv
        stdin_text = sys.stdin.read() if takes_input and not sys.stdin.isatty() else None
        log_call(sys.argv, stdin_text)
        return host(sys.argv, stdin_text)
    if name == "avahi-browse":
        return avahi(load())
    return phone(name, sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
