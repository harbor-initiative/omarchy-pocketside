# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone, as setup sees it. This is the only file of Pocketside that runs adb.

A Phone is one phone, by its exact serial, over Pocketside's own adb server: port 5041, its own HOME (the key is in
the config folder's adb folder) and no automatic mDNS connection. The person's own adb server on 5037 is never
started, stopped or used. Every call has a time limit and gets its arguments as a list; nothing here runs a shell
on this computer. What goes into the phone's shell is quoted by sh_quote. The phone's answers are data: they are
bounded, never run, and their control characters are removed before they are shown.

Each failure that the person must act on raises Refused, with one plain sentence in `text`.
"""
import base64
import contextlib
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections import namedtuple
from pathlib import Path

import own
import placed
from placed import Refused

PORT = 5041                                   # Pocketside's own adb server
PDIR = "/data/local/tmp/pocketside"           # the phone's folder for Pocketside
PKG = "io.github.harbor_initiative.pocketside"
LISTENER = f"{PKG}/{PKG}.Listener"
SENSITIVE = "RECEIVE_SENSITIVE_NOTIFICATIONS"
POST = "android.permission.POST_NOTIFICATIONS"
LOCAL = "android.permission.ACCESS_LOCAL_NETWORK"
RIGHTS = ("listener", "battery", "notifications", "sensitive", "local_network")
OUTPUT_LIMIT = 1 << 20                        # bytes of one answer from adb; more ends the call
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
SEND_MODES = ("400", "600")                     # option files are read-only; the rest is private
MODEL_JSON = Path(__file__).resolve().parent.parent / "phone" / "model.json"
DOWNLOAD_JSON = Path(__file__).resolve().parent.parent / "phone" / "download.json"
MODEL_DIR = PDIR + "/model"
INTERNET_DIR = PDIR + "/internet"
SUMS = "model.sums"
NOTICE = "NOTICE.txt"
INTERNET_SCRIPTS = ("svc.sh", "h.sh", "hs.sh")
MODEL_TIME = 30 * 60                           # s for the weights and everything with them
FILE_TIME = 10 * 60                            # s for each other file
SPARE = 1 << 30                                # bytes kept free on the phone
BIG = 100 << 20                                # bytes: a file this big is the weights
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
MODEL_DAMAGE = ("The model on this computer is missing or damaged. Run the setup in docs/options.md for the "
                "model first.")
MODEL_FOLDER_FAILED = "Couldn't make the model's folder on your phone."
MODEL_ROOM_UNKNOWN = "Couldn't tell how much room there is on your phone."
MODEL_REMOVE_FAILED = "Couldn't take the model off your phone."
MODEL_LEFT = ("Your phone's model folder still holds {names}, which Pocketside did not make. Remove them on the "
              "phone yourself if you do not want them.")
INTERNET_ARM_READ = "Couldn't read the internet helper files."
INTERNET_ARM_FAILED = "Couldn't write the internet helper to your phone."
INTERNET_ARMED = "The internet helper is armed on your phone."
INTERNET_ALREADY = "The internet helper is already on your phone."
NOTICE_HEAD = ('Notice for the model that "What needs me?" puts on the phone.\n\n'
               "Gemma 4 E2B (e2b.gguf) is made by Google and is under the Apache License, Version 2.0.\n"
               "This copy is not made or endorsed by Google. The licence text follows, as downloaded.\n\n")
NOTICE_MID = ("\n\nllama.cpp and ggml (llama-server and the libraries beside it) are under the MIT licence.\n"
              "The licence text follows, as downloaded.\n\n")
HOTSPOT_PAIR = re.compile(r'\b(ssid|passphrase|preSharedKey|password)\b\s*[=:]\s*'
                          r'(?:"([^"\n]*)"|\'([^\'\n]*)\'|([^\s,;}]+))', re.I)
OCTAL = re.compile(r"[0-7]{3}")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
ADB_ERROR = re.compile(r"^(adb: )?error:|^adb: |device (offline|unauthorized)|protocol fault|failed to (connect|copy)"
                       r"|No space left", re.M)
Res = namedtuple("Res", "status code text")   # status: ok, timeout, long or missing

NOT_ANNOUNCED = ("Your phone is not announcing itself here. Turn on Wireless debugging on the phone, on the same "
                 "Wi-Fi as this computer.")
NOT_REACHED = "Can't reach your phone to start Pocketside there. Join the same Wi-Fi as the phone, with Wireless debugging allowed."
OFFLINE = "Your phone went offline. Keep it on the same Wi-Fi, unlock it, and try again."
UNAUTHORIZED = "Your phone doesn't allow this computer any more. Pair it again from setup."
WRONG_PHONE = "This phone is not the one Pocketside was set up for. Pocketside works only with the phone it was set up with."
NOT_CONNECTED = "This computer is not connected to your phone. Run setup again."
PHONE_GONE = "Lost the connection to your phone. Check that it is on, on the same Wi-Fi, then run this again."
NO_FOLDER = "Couldn't make Pocketside's folder on your phone. Check that the phone is unlocked, then run this again."
COPY_FAILED = "Couldn't copy Pocketside to your phone. Run this again."
NO_SPACE = "Your phone has no room left for Pocketside. Free some space, then run this again."
COPY_CHECK = "The copy on your phone is not the one this computer sent. Run this again."
BRIDGE_DOWN = "Pocketside didn't stay running on your phone. Run setup again."
CODE_WRONG = "That code was not right. Type the six digits the phone shows now."
PAIR_FAILED = "Couldn't pair with your phone. Open the pairing page on the phone again and try once more."
KEYS_FAILED = "Your phone couldn't make its key. Run setup again."
LISTENER_BACK = ("Your phone would not turn Pocketside's notification listener back on after the change. "
                  "Turn it on under Settings > Notifications, then run this again.")
UNPAIR_BY_HAND = ("Pocketside couldn't remove this computer from your phone's paired devices. On the phone, open "
                  "Developer options > Wireless debugging > Paired devices, and remove this computer yourself.")
UNPAIR_MANY = ("More than one entry on your phone's paired devices matches this computer, so none was removed. "
               "On the phone, remove the one for this computer by hand.")
APP_OTHER_KEY = ("Pocketside's app on your phone is signed with another key, so it was left. If it was signed on a "
                 "computer for 0.1.x, the 0.2.0 download is publisher-signed and cannot update it in place: uninstall "
                 "Pocketside on the phone (Settings > Apps > Pocketside > Uninstall), install the 0.2.0 app from "
                 "https://pocketside.porb.dev/, then pair the phone again with setup.")
APP_UNKNOWN = ("The key of Pocketside's app on your phone could not be read, so the app was left. Uninstall it on the "
               "phone yourself if you do not want it.")
APP_MIGRATE_PUBLISHER = ("Pocketside's app on your phone was signed on this computer, as 0.1.x was. The 0.2.0 app "
                         "from the download page is signed with Pocketside's publisher key, so Android cannot update "
                         "the old app in place. Uninstall Pocketside on the phone (Settings > Apps > Pocketside > "
                         "Uninstall), which erases its app data; install the 0.2.0 app from "
                         "https://pocketside.porb.dev/, then pair the phone again with setup.")
APP_PUBLISHER_KEY = ("Pocketside's app on your phone is signed with Pocketside's publisher key, so the copy setup "
                     "signs on this computer cannot update it in place. Uninstall Pocketside on the phone "
                     "(Settings > Apps > Pocketside > Uninstall), which erases its app data; install the app again, "
                     "then pair the phone again with setup.")
DOWNLOAD_BAD = "The download file phone/download.json is damaged. Get the release again, then run this again."
CERT_LOCAL = "local"
CERT_PUBLISHER = "publisher"
CERT_UNKNOWN = "unknown"
CERT_OTHER = "other"
APP_STILL = "Pocketside's app is still on your phone. Uninstall it on the phone yourself, then run this again."
INSTALL_TEXT = {
    "INSTALL_FAILED_UPDATE_INCOMPATIBLE": "other_key",
    "INSTALL_FAILED_VERSION_DOWNGRADE": "older",
    "INSTALL_FAILED_INSUFFICIENT_STORAGE": "no_space",
    "INSTALL_FAILED_USER_RESTRICTED": "user",
    "INSTALL_FAILED_VERIFICATION_FAILURE": "blocked",
}
INSTALL_SENTENCE = {
    "other_key": ("Another copy of Pocketside's app is on your phone, signed with another key. The 0.2.0 download is "
                  "publisher-signed and cannot update a per-computer-signed app in place. Uninstall Pocketside on the "
                  "phone (Settings > Apps > Pocketside > Uninstall), which erases its app data; install the 0.2.0 app "
                  "from https://pocketside.porb.dev/, then pair the phone again with setup."),
    "older": "Your phone has a newer copy of Pocketside's app than this computer. Run update on this computer.",
    "no_space": NO_SPACE,
    "user": ("Your phone doesn't let this user install apps. Use the phone's main user, not a work profile or a "
             "second user, then run setup again."),
    "blocked": ("Your phone blocked the install (Play Protect or Auto Blocker). Allow it on the phone, then run "
                "setup again."),
    "install": "Couldn't install Pocketside's app on your phone. Run setup again.",
}
TAPS = {
    "listener": "On the phone: Settings > Notifications > Notification access, and turn on Pocketside.",
    "battery": "On the phone: Settings > Apps > Pocketside > Battery, and choose Unrestricted.",
    "notifications": "On the phone: Settings > Apps > Pocketside > Notifications, and allow them.",
    "sensitive": "On the phone: Settings > Apps > Pocketside > Sensitive notifications, and allow them.",
    "local_network": ("On the phone: Settings > Apps > Pocketside > Permissions > Nearby devices, and allow them."),
}
TAPS_TAKE = {
    "sensitive": "On the phone: Settings > Apps > Pocketside > Sensitive notifications, and turn them off.",
    "local_network": "On the phone: Settings > Apps > Pocketside > Permissions > Nearby devices, and turn it off.",
}
FACTS = {"serial": "ro.serialno", "android": "ro.build.version.release", "sdk": "ro.build.version.sdk",
         "model": "ro.product.model", "maker": "ro.product.manufacturer",
         "patch": "ro.build.version.security_patch"}


def sh_quote(word):
    """One word for the phone's sh, in single quotes; a single quote inside becomes '"'"'. The one function that
    writes values into the phone's shell."""
    if not isinstance(word, str) or "\x00" in word:
        raise ValueError("a word for the phone's shell is text without NUL")
    try:
        word.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("a word for the phone's shell is valid UTF-8 text") from None
    return "'" + word.replace("'", "'\"'\"'") + "'"


def sh_assign(name, value):
    """NAME='value' for the phone's shell, the name checked to be a plain name."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("a shell variable name is plain letters, digits and _")
    return f"{name}={sh_quote(value)}"


def clean(text, limit=300):
    """The phone's text as it may be shown: no carriage returns, no control characters, at most `limit` characters."""
    return CONTROL.sub("", text.replace("\r", ""))[:limit]


def md5_colon(pub_line):
    """The MD5 of a public key in the form the phone lists it: upper case, colons."""
    digest = hashlib.md5(base64.b64decode(pub_line.split()[0])).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, 32, 2))


def _kill(p):
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(p.pid, signal.SIGKILL)
    p.wait()


def _run(args, timeout, data=None, limit=OUTPUT_LIMIT, env=None):
    """Run one program with arguments as a list, under a time limit and an output limit. Returns a Res. The whole
    process group is ended at the limit, or when the answer gets longer than `limit` bytes."""
    try:
        p = subprocess.Popen(args, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    except OSError:
        return Res("missing", None, "")
    out, flags = bytearray(), {"long": False}

    def read():
        while True:
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                return
            out.extend(chunk)
            if len(out) > limit:
                flags["long"] = True
                _kill(p)
                return

    def feed():
        with contextlib.suppress(BrokenPipeError, OSError):
            p.stdin.write(data.encode())
            p.stdin.close()

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    if data is not None:
        threading.Thread(target=feed, daemon=True).start()
    status, code = "ok", None
    try:
        code = p.wait(timeout)
    except subprocess.TimeoutExpired:
        status = "timeout"
        _kill(p)
    except BaseException:
        _kill(p)
        raise
    reader.join(5)
    if flags["long"]:
        status, code = "long", None
    return Res(status, code, bytes(out[:limit]).decode("utf-8", "replace"))


def _start_line():
    """The bridge, detached: its own session, no terminal, its output nowhere."""
    return (f"{sh_assign('CLASSPATH', PDIR + '/bridge.dex')} {sh_assign('POCKETSIDE_DIR', PDIR)} setsid "
            "app_process -Xmx32m / --nice-name=pocketside-bridge Bridge run </dev/null >/dev/null 2>&1 &")


TXT_RECORD = re.compile(r'"((?:[^"\\]|\\.)*)"')      # one quoted text record, its escapes still in it
# the instance name as adbd makes it: adb-, the serial, -, six letters or digits; " (2)" when the name was taken
SERVICE_NAME = re.compile(r"adb-(.+)-[A-Za-z0-9]{6}(?: \([0-9]+\))?")


def _avahi_unescape(raw):
    """avahi writes a character it does not print as a backslash and three decimal digits, and writes a backslash
    or another escaped character as itself after one backslash."""
    return re.sub(r"\\(\d{3}|.)", lambda m: chr(int(m.group(1))) if len(m.group(1)) == 3 else m.group(1), raw,
                  flags=re.S)


def _serial_of(name, txt):
    """The phone's serial from one announcement: the text record whose key is exactly `serial`; without one, the
    serial in the service name. None when neither says it."""
    for quoted in TXT_RECORD.findall(txt):
        key, sep, value = _avahi_unescape(quoted).partition("=")
        if sep and key == "serial" and value:
            return value
    m = SERVICE_NAME.fullmatch(_avahi_unescape(name))
    return m.group(1) if m else None


def apk_cert_sha(path):
    """The SHA-256 of the signing certificate of an APK (its v2 signature), or None when it has none this tool reads.
    Only an APK signing block holding the v2 pair alone is read; v3 or unknown pairs are refused."""
    import sign
    try:
        data = Path(path).read_bytes()
        _, cd_off, _ = sign.end_record(data)
        pairs = sign.signing_pairs(data, cd_off)
        if set(pairs) != {sign.V2_BLOCK_ID}:
            return None
        return hashlib.sha256(sign.first_cert(pairs[sign.V2_BLOCK_ID])).hexdigest()
    except Exception:
        return None


def own_cert_sha():
    """The SHA-256 of this computer's app certificate, from the key folder sign.py made (CONFIG/sign)."""
    import sign
    return hashlib.sha256(sign.cert_der(own.adb_home().parent / "sign" / sign.CERT_NAME)).hexdigest()


def load_download(root=None):
    """phone/download.json, checked: metadata for the publisher-signed download, or None when the file is absent.
    A placeholder (signed false with null values) is valid metadata with no publisher fingerprint yet.
    The version must be this copy's phone/VERSION, the URLs must name the public host, and a signed download's
    signer_sha256 must equal the pinned fingerprint in phone/publisher.sha256."""
    import publisher
    import sign
    base = Path(root) if root is not None else DOWNLOAD_JSON.parent.parent
    path = base / "phone" / "download.json"
    try:
        text = path.read_text()
    except FileNotFoundError:
        return None
    except OSError:
        raise Refused(DOWNLOAD_BAD) from None
    try:
        data = json.loads(text)
        publisher.validate_meta(data)
        expected_version = (base / "phone" / "VERSION").read_text(encoding="ascii").strip()
        if not expected_version or data["version"] != expected_version:
            raise ValueError(DOWNLOAD_BAD)
        if data["signed"]:
            pinned = publisher.pinned_fingerprint(base / "phone" / publisher.PINNED_NAME)
            if data["signer_sha256"] != pinned:
                raise ValueError(DOWNLOAD_BAD)
    except (ValueError, OSError, UnicodeDecodeError, sign.Refusal):
        raise Refused(DOWNLOAD_BAD) from None
    return data


def publisher_cert_sha(root=None):
    """The publisher certificate's SHA-256 fingerprint from phone/download.json, or None while unsigned or unreadable."""
    try:
        data = load_download(root)
    except Exception:
        return None
    return data["signer_sha256"] if data and data.get("signed") else None


def app_cert_kind(theirs, mine=None, publisher=None):
    """Classify the installed app's signing certificate: this computer's key, the publisher key, unknown, or other."""
    if theirs is None:
        return CERT_UNKNOWN
    if mine is not None and theirs == mine:
        return CERT_LOCAL
    if publisher is not None and theirs == publisher:
        return CERT_PUBLISHER
    return CERT_OTHER


TWO_ADDRESSES = "Two devices answer to your phone's name. Do this on a network you trust."


def model_entries():
    """The 12 pinned model files from phone/model.json, checked for their names, sizes, sums and kinds."""
    data = json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != 12:
        raise ValueError("model.json")
    for e in data:
        if (not isinstance(e, dict) or not isinstance(e.get("name"), str) or not MODEL_NAME.fullmatch(e["name"])
                or not isinstance(e.get("bytes"), int) or e["bytes"] < 0
                or not isinstance(e.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", e["sha256"])
                or e.get("kind") not in ("weights", "program", "licence")):
            raise ValueError("model.json")
    return tuple(data)


def model_payload_names():
    """The names of the weights and programs: the ten files the phone's model folder holds. Empty when the pinned
    list is not in this copy."""
    try:
        return tuple(e["name"] for e in model_entries() if e["kind"] in ("weights", "program"))
    except (OSError, ValueError):
        return ()


def model_local_problem(folder):
    """(entries, names) where `names` are the local files missing or different from the pin; empty when all fit."""
    entries = model_entries()
    folder = Path(folder)
    bad = []
    for e in entries:
        path = folder / e["name"]
        try:
            if not path.is_file() or path.stat().st_size != e["bytes"]:
                bad.append(e["name"])
                continue
            digest = hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
            if digest.hexdigest() != e["sha256"]:
                bad.append(e["name"])
        except OSError:
            bad.append(e["name"])
    return entries, bad


def local_model_size(here):
    """Bytes of the pinned local files present in `here`, or None when that folder holds none of them."""
    folder = Path(here)
    try:
        names = [e["name"] for e in model_entries()]
    except (OSError, ValueError):
        names = []
    names += [NOTICE, SUMS]
    total, found = 0, False
    for name in names:
        path = folder / name
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
                found = True
        except OSError:
            pass
    return total if found else None


def leaf_paths(names):
    """Drop a folder name when a path inside it is also listed, so the sentence names the file that stayed."""
    out = []
    for name in names:
        if any(other.startswith(name + "/") for other in names):
            continue
        if name not in out:
            out.append(name)
    return out


def model_clear_lines():
    """Shell lines for the model folder's closed list inside the phone folder: no recursive delete, folders only when
    empty. Licence entries of phone/model.json are not looked for."""
    qnames = " ".join(sh_quote(n) for n in model_payload_names())
    files = f"{qnames} {sh_quote(SUMS)} {sh_quote(NOTICE)}" if qnames else f"{sh_quote(SUMS)} {sh_quote(NOTICE)}"
    return [
        "if [ -d model ] && [ ! -L model ]; then",
        "  ( if cd model 2>/dev/null; then",
        f'    for f in {files}; do if [ -f "$f" ] && [ ! -L "$f" ]; then rm -f -- "$f"; fi; done',
        '    for f in *.new; do if [ -f "$f" ] && [ ! -L "$f" ]; then rm -f -- "$f"; fi; done',
        "    if [ -d run ] && [ ! -L run ]; then",
        '      for f in run/*; do if [ -f "$f" ] && [ ! -L "$f" ]; then rm -f -- "$f"; fi; done',
        "      rmdir run 2>/dev/null || true",
        "    fi",
        "  fi )",
        "  rmdir model 2>/dev/null || true",
        "fi",
    ]


def _internet_scripts(scripts):
    """The three helper scripts from a folder path or a {name: text} mapping, all three required."""
    if isinstance(scripts, dict):
        if set(scripts) != set(INTERNET_SCRIPTS):
            raise ValueError("three scripts")
        out = {}
        for name in INTERNET_SCRIPTS:
            text = scripts[name]
            if not isinstance(text, str):
                raise ValueError("scripts are text")
            out[name] = text
        return out
    folder = Path(scripts)
    return {name: (folder / name).read_text(encoding="utf-8") for name in INTERNET_SCRIPTS}


def _work_dir():
    """Setup's private work folder in the cache; a file left there by a killed run is swept by uninstall or the next
    setup step. Old folders in the system temporary folder are removed the same way."""
    for prefix in ("pocketside-send-", "pocketside-cert-"):
        for old in Path(tempfile.gettempdir()).glob(prefix + "*"):
            if old.is_dir() and not old.is_symlink() and old.stat().st_uid == os.getuid():
                shutil.rmtree(old, ignore_errors=True)
    common = own._common()
    folder = Path(common.CACHE) / "setup-work"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    return folder


class Phone:
    """One phone, by its exact serial. Use it as a context manager: leaving it ends Pocketside's own adb server."""

    def __init__(self, serial, home=None):
        if not isinstance(serial, str) or not serial:
            raise ValueError("a phone is named by its serial")
        adb = own.adb_home()
        if home is not None and os.path.realpath(home) != os.path.realpath(adb):
            raise ValueError("the phone's adb folder is the adb folder of the config folder, and no other")
        self.serial = serial
        self.home = adb                 # the folder where adb keeps its key: HOME for adb
        self.address = None             # the address of this phone while it is connected

    def __enter__(self):
        self._adb(["kill-server"], timeout=6)     # a server of ours left by a crash is ended first
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        """Disconnect and end Pocketside's own adb server. Nothing else is stopped."""
        if self.address is not None:
            self._adb(["disconnect", self.address], timeout=4)
            self.address = None
        self._adb(["kill-server"], timeout=6)

    # ---------- adb itself

    def _adb(self, args, timeout=15, data=None, limit=OUTPUT_LIMIT):
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.home), "LANG": "C.UTF-8",
               "ANDROID_ADB_SERVER_PORT": str(PORT), "ADB_MDNS_AUTO_CONNECT": "0"}
        key = self.home / ".android" / "adbkey"
        with contextlib.suppress(OSError):
            if key.exists():
                os.chmod(key, 0o600)
        res = _run(["adb", *args], timeout, data, limit, env)
        with contextlib.suppress(OSError):
            if key.exists():
                os.chmod(key, 0o600)
        self.last = res
        return res

    def _failed(self, res):
        return res.status != "ok" or res.code != 0 or bool(ADB_ERROR.search(res.text))

    def _target(self):
        if self.address is None:
            raise Refused(NOT_CONNECTED, "not_connected")
        return self.address

    def sh(self, lines, timeout=15, limit=OUTPUT_LIMIT):
        """Run lines in the phone's sh. Returns (exit code, text) when the phone said how the script ended, else
        (None, text): the answer was cut short. The end is a random marker, so the phone's own text cannot end it."""
        token = secrets.token_hex(8)
        script = "\n".join([f"echo PKBEGIN{token}", *lines, "PKRC=$?", "printf '\\n'", f"echo PKEND{token} $PKRC"]) + "\n"
        script.encode("utf-8")
        res = self._adb(["-s", self._target(), "shell", "sh"], timeout, script, limit)
        m = re.search(rf"^PKEND{token} (\d+)\r?$", res.text, re.M)
        begin = re.search(rf"^PKBEGIN{token}\r?\n", res.text, re.M)
        if res.status != "ok" or not m or not begin:
            return None, res.text
        body = res.text[begin.end():m.start()]          # only the phone's own text: adb's messages stay out
        return int(m.group(1)), body[:-1] if body.endswith("\n") else body

    def _must(self, lines, timeout=15):
        """As sh, but a cut answer is an error for the person."""
        code, text = self.sh(lines, timeout)
        if code is None:
            raise Refused(PHONE_GONE, "phone_gone")
        return code, text

    # ---------- finding and connecting

    def announced(self):
        """(address, serial) of every phone that announces adb over Wi-Fi here, from its service record."""
        res = _run(["avahi-browse", "-rtp", "_adb-tls-connect._tcp"], timeout=10)
        found = []
        for line in res.text.splitlines():
            f = line.split(";")
            if len(f) < 9 or f[0] != "=" or f[2] != "IPv4" or not f[8].isdigit():
                continue
            try:
                ipaddress.IPv4Address(f[7])
            except ValueError:
                continue
            serial = _serial_of(f[3], ";".join(f[9:]))
            if serial:
                found.append((f"{f[7]}:{f[8]}", serial))
        return found

    def connect(self, address=None):
        """Connect to this phone. Without an address, only a phone announcing this exact serial is tried. The phone's
        own serial is then read and must equal ours, or the connection is dropped and refused."""
        if address is None:
            addresses = sorted({a for a, s in self.announced() if s == self.serial})
            if not addresses:
                raise Refused(NOT_ANNOUNCED, "not_announced")
            if len(addresses) > 1:          # one address only: none of them is tried, since any could be another device
                raise Refused(TWO_ADDRESSES, "two_addresses")
        else:
            addresses = [address]
        for addr in addresses:
            res = self._adb(["connect", addr], timeout=8)
            if res.status != "ok" or res.code != 0 or not re.search(r"^(already )?connected to ", res.text, re.M):
                continue
            self.address = addr
            code, text = self.sh(["getprop ro.serialno"], timeout=10)
            if code is None:
                reason = self.last.text
                self._adb(["disconnect", addr], timeout=4)
                self.address = None
                if "unauthorized" in reason:
                    raise Refused(UNAUTHORIZED, "unauthorized")
                if "offline" in reason:
                    raise Refused(OFFLINE, "offline")
                raise Refused(NOT_REACHED, "not_reached")
            if clean(text).strip().splitlines()[:1] != [self.serial]:
                self._adb(["disconnect", addr], timeout=4)
                self.address = None
                raise Refused(WRONG_PHONE, "wrong_phone")
            return addr
        raise Refused(NOT_REACHED, "not_reached")

    def reconnect(self):
        """Connect again, from the announcements: the address may have changed."""
        if self.address is not None:
            self._adb(["disconnect", self.address], timeout=4)
            self.address = None
        return self.connect()

    def pair(self, address, code):
        """Pair with the phone's pairing address and the six digits it shows. The code goes in on standard input."""
        if not re.fullmatch(r"\d{6}", code or ""):
            raise Refused(CODE_WRONG, "code")
        res = self._adb(["pair", address], timeout=30, data=code + "\n")
        if res.status == "ok" and res.code == 0 and "Successfully paired" in res.text:
            return
        if "protocol fault" in res.text:
            raise Refused(CODE_WRONG, "code")
        raise Refused(PAIR_FAILED, "pair")

    # ---------- the phone

    def facts(self):
        """Android version, SDK level, model, maker and security patch, from the phone itself."""
        _, text = self._must([f"getprop {sh_quote(k)}" for k in FACTS.values()], timeout=25)
        values = clean(text, 4096).split("\n")
        out = {}
        for i, key in enumerate(FACTS):
            out[key] = values[i].strip()[:40] if i < len(values) else ""
        out["sdk"] = int(out["sdk"]) if out["sdk"].isdigit() else None
        return out

    def make_folder(self):
        """Pocketside's folder on the phone, private to the shell user."""
        code, _ = self.sh(["umask 077", f"mkdir -p {sh_quote(PDIR)}", f"chmod 700 {sh_quote(PDIR)}"])
        if code is None:
            raise Refused(PHONE_GONE, "phone_gone")
        if code != 0:
            raise Refused(NO_FOLDER, "phone_folder")

    def send(self, local, name, mode="600"):
        """Copy a local file into the phone's folder as `name`, check it by hash, set its mode. Returns the hash."""
        if not NAME.fullmatch(name) or mode not in SEND_MODES:
            raise ValueError("a phone file has a plain name and mode 400 or 600")
        want = hashlib.sha256(Path(local).read_bytes()).hexdigest()
        self.make_folder()
        tmp, dest = f"{PDIR}/{name}.new", f"{PDIR}/{name}"
        res = self._adb(["-s", self._target(), "push", str(local), tmp], timeout=90)
        if self._failed(res):
            raise Refused(NO_SPACE if "No space" in res.text else COPY_FAILED, "copy")
        code, text = self._must([f"sha256sum {sh_quote(tmp)}"])
        if code != 0 or text.split()[:1] != [want]:
            raise Refused(COPY_CHECK, "copy_check")
        self._must([f"chmod {mode} {sh_quote(tmp)}", f"mv -f {sh_quote(tmp)} {sh_quote(dest)}"])
        code, text = self._must([f"sha256sum {sh_quote(dest)}"])
        if code != 0 or text.split()[:1] != [want]:
            raise Refused(COPY_CHECK, "copy_check")
        return want

    def send_text(self, name, text, mode="600"):
        """A small text file (the bridge's settings), sent as `send` sends a file."""
        if not NAME.fullmatch(name):
            raise ValueError("a phone file has a plain name")
        folder = _work_dir()
        local = folder / f"send-{secrets.token_hex(8)}.tmp"
        try:
            fd = os.open(local, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(text)
            return self.send(local, name, mode)
        finally:
            with contextlib.suppress(OSError):
                local.unlink()
            with contextlib.suppress(OSError):
                folder.rmdir()

    # ---------- the model and the internet helper

    def _temp_text(self, text, prefix="send"):
        """A private local file of `text` in setup's work folder, for one push; the caller removes it."""
        folder = _work_dir()
        local = folder / f"{prefix}-{secrets.token_hex(8)}.tmp"
        try:
            fd = os.open(local, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(text)
        except BaseException:
            with contextlib.suppress(OSError):
                local.unlink()
            with contextlib.suppress(OSError):
                folder.rmdir()
            raise
        return local, folder

    def _drop_temp(self, local, folder):
        with contextlib.suppress(OSError):
            local.unlink()
        with contextlib.suppress(OSError):
            folder.rmdir()

    def _push_model(self, src, name, mode, sha, size, limit):
        """Push one file as <name>.new, check its size and sha256 on the phone, set its mode, rename it."""
        new = f"{MODEL_DIR}/{name}.new"
        res = self._adb(["-s", self._target(), "push", str(src), new], timeout=max(1, limit))
        if self._failed(res):
            self.sh([f"rm -f -- {sh_quote(new)}"])
            return False
        qnew, qdest = sh_quote(new), sh_quote(f"{MODEL_DIR}/{name}")
        cmd = (f"chmod {mode} {qnew} && "
               f'[ "$(wc -c < {qnew} | tr -d \' \')" = "{size}" ] && '
               f'[ "$(sha256sum {qnew} | cut -c1-64)" = "{sha}" ] && '
               f"mv -f -- {qnew} {qdest} && echo ok")
        code, text = self.sh([cmd], timeout=max(1, limit))
        if code != 0 or text.strip().splitlines()[-1:] != ["ok"]:
            self.sh([f"rm -f -- {sh_quote(new)}"])
            return False
        return True

    def _push_model_text(self, text, name, mode, limit):
        data = text.encode("utf-8")
        sha = hashlib.sha256(data).hexdigest()
        local, folder = self._temp_text(text, "model")
        try:
            return self._push_model(local, name, mode, sha, len(data), limit)
        finally:
            self._drop_temp(local, folder)

    def _holds(self, path, size, sha, limit):
        """Whether the phone holds this file with this size and sha256."""
        q = sh_quote(path)
        cmd = (f'[ -f {q} ] && [ "$(wc -c < {q} 2>/dev/null | tr -d \' \')" = "{size}" ] && '
               f'[ "$(sha256sum {q} 2>/dev/null | cut -c1-64)" = "{sha}" ] && echo yes')
        code, text = self.sh([cmd], timeout=max(1, limit))
        return code == 0 and text.strip().splitlines()[-1:] == ["yes"]

    def _model_room(self):
        code, text = self.sh([f"df -k {sh_quote(MODEL_DIR)} 2>/dev/null | tail -n 1"])
        if code is None:
            return None
        line = next((x for x in reversed(text.splitlines()) if x.strip()), "")
        fields = line.split()
        return int(fields[3]) * 1024 if len(fields) >= 4 and fields[3].isdigit() else None

    def model_put(self, folder, say=print):
        """Put the pinned model files and NOTICE.txt on the phone, checking each file and writing model.sums last."""
        folder = Path(folder)
        try:
            entries, bad = model_local_problem(folder)
        except (OSError, ValueError):
            say(MODEL_DAMAGE)
            return False
        if bad:
            say(MODEL_DAMAGE)
            say(f"Missing or changed: {', '.join(bad)}.")
            return False
        payload = [e for e in entries if e["kind"] in ("weights", "program")]
        licences = {e["name"]: (folder / e["name"]).read_text(encoding="utf-8")
                    for e in entries if e["kind"] == "licence"}
        try:
            notice_text = NOTICE_HEAD + licences["Apache-2.0.txt"] + NOTICE_MID + licences["LICENSE"]
        except (OSError, UnicodeError):
            say(MODEL_DAMAGE)
            return False
        notice = notice_text.encode("utf-8")
        notice_sha = hashlib.sha256(notice).hexdigest()
        qdir = sh_quote(MODEL_DIR)
        cmd = (f"umask 077 && mkdir -p {qdir} && chmod 700 {qdir} && cd {qdir} && "
               f"rm -f -- {sh_quote(SUMS)} && "
               'for f in *.new; do if [ -f "$f" ] && [ ! -L "$f" ]; then rm -f -- "$f"; fi; done && echo ok')
        code, text = self.sh([cmd])
        if code is None:
            say(PHONE_GONE)
            return False
        if code != 0 or text.strip().splitlines()[-1:] != ["ok"]:
            say(MODEL_FOLDER_FAILED)
            return False
        todo = []
        for e in payload:
            name = e["name"]
            limit = MODEL_TIME if e["bytes"] > BIG else FILE_TIME
            if self._holds(f"{MODEL_DIR}/{name}", e["bytes"], e["sha256"], limit):
                say(f"{name}: already on your phone")
            else:
                todo.append((name, folder / name, "700" if e["kind"] == "program" else "600",
                             e["bytes"], e["sha256"], limit))
        notice_here = self._holds(f"{MODEL_DIR}/{NOTICE}", len(notice), notice_sha, FILE_TIME)
        if notice_here:
            say(f"{NOTICE}: already on your phone")
        need = sum(x[3] for x in todo) + SPARE
        free = self._model_room()
        if free is None:
            say(MODEL_ROOM_UNKNOWN)
            return False
        if free < need:
            short = -(-(need - free) * 10 // 2**30) / 10
            say(f"Not enough room on your phone: {short:.1f} GB more are needed, 1 GB kept free.")
            return False
        began = time.monotonic()
        for name, src, mode, size, sha, limit in todo:
            if size > BIG:
                limit = max(1, MODEL_TIME - (time.monotonic() - began))
            say(f"{name}: copying, up to {limit / 60:.0f} minutes")
            if not self._push_model(src, name, mode, sha, size, limit):
                say(f"Couldn't copy {name} to your phone. Nothing of it was kept there.")
                return False
        if not notice_here:
            say(f"{NOTICE}: copying, up to {FILE_TIME / 60:.0f} minutes")
            if not self._push_model_text(notice_text, NOTICE, "644", FILE_TIME):
                say(f"Couldn't copy {NOTICE} to your phone. Nothing of it was kept there.")
                return False
        sums = "".join(f"{e['name']} {e['bytes']} {e['sha256']}\n" for e in payload)
        sums += f"{NOTICE} {len(notice)} {notice_sha}\n"
        say(f"{SUMS}: copying, up to {FILE_TIME / 60:.0f} minutes")
        if not self._push_model_text(sums, SUMS, "600", FILE_TIME):
            say(f"Couldn't copy {SUMS} to your phone. Nothing of it was kept there.")
            return False
        say("The model is on your phone.")
        return True

    def model_remove(self, here, say=print):
        """Take the model folder's closed list off the phone, never the folder whole; name any unknown file left."""
        qdir = sh_quote(PDIR)
        lines = [f"if [ ! -d {qdir} ]; then echo gone;",
                 f"elif cd {qdir}; then",
                 *model_clear_lines(),
                 "if [ -e model ] || [ -L model ]; then",
                 "  if [ -d model ] && [ ! -L model ]; then",
                 "    ls -A model | sed 's|^|model/|'",
                 "    if [ -d model/run ] && [ ! -L model/run ]; then ls -A model/run | sed 's|^|model/run/|'; fi",
                 "  else echo model; fi",
                 "fi",
                 "else echo fail; fi"]
        code, text = self.sh(lines)
        if code is None or text.strip() == "fail":
            say(MODEL_REMOVE_FAILED)
            return False
        left = [x.strip() for x in text.splitlines() if x.strip() and x.strip() != "gone"]
        left = leaf_paths(left)
        if left:
            say(MODEL_LEFT.format(names=", ".join(left)))
        size = local_model_size(here)
        if size is None:
            say(f"Taken off your phone. There is no copy in {here}.")
        else:
            say(f"Taken off your phone. The copy here is in {here}: {size / 2**30:.1f} GB.")
        return True

    def internet_arm(self, scripts, say=print):
        """Write the internet helper and a new key on the phone; start it only when the version or running state
        differs. Returns (ok, text, key): the key is for the Python caller only and is never printed."""
        try:
            texts = _internet_scripts(scripts)
        except (OSError, ValueError, TypeError):
            return False, INTERNET_ARM_READ, None
        key = secrets.token_hex(32)
        files = dict(texts)
        files["key"] = key + "\n"
        version = hashlib.sha256("".join(n + files[n] for n in sorted(files)).encode("utf-8")).hexdigest()
        qver, qpid = sh_quote(f"{INTERNET_DIR}/version"), sh_quote(f"{INTERNET_DIR}/svc.pid")
        code, text = self.sh([f"V=$(cat {qver} 2>/dev/null); echo V:$V",
                              f'P=$(cat {qpid} 2>/dev/null); if [ -n "$P" ] && '
                              'grep -qa svc.sh "/proc/$P/cmdline" 2>/dev/null; then echo R:running; '
                              "else echo R:no; fi"])
        if code is None:
            return False, PHONE_GONE, None
        have_v, running = "", False
        for line in text.splitlines():
            if line.startswith("V:"):
                have_v = line[2:].strip()
            elif line.strip() == "R:running":
                running = True
        if have_v == version and running:
            say(INTERNET_ALREADY)
            return True, INTERNET_ALREADY, key
        qdir = sh_quote(INTERNET_DIR)
        lines = ["umask 077; S=ok",
                 f"mkdir -p {qdir} && chmod 700 {qdir} && cd {qdir} || S=bad",
                 'if [ "$S" = ok ]; then rm -f -- key version; fi',
                 'if [ "$S" = ok ]; then P=$(cat svc.pid 2>/dev/null); '
                 'if [ -n "$P" ] && grep -qa svc.sh "/proc/$P/cmdline" 2>/dev/null; then '
                 "kill \"$P\" 2>/dev/null || true; fi; fi"]
        for name in (*INTERNET_SCRIPTS, "key"):
            lines.append(f'if [ "$S" = ok ]; then printf \'%s\' {sh_quote(files[name])} > {name} || S=bad; fi')
        lines += ['if [ "$S" = ok ]; then chmod 700 svc.sh h.sh hs.sh && chmod 600 key || S=bad; fi']
        for name in (*INTERNET_SCRIPTS, "key"):
            sha = hashlib.sha256(files[name].encode("utf-8")).hexdigest()
            lines.append(f'if [ "$S" = ok ]; then [ "$(sha256sum {name} | cut -c1-64)" = "{sha}" ] || S=bad; fi')
        lines += [f'if [ "$S" = ok ]; then printf \'%s\' {sh_quote(version + chr(10))} > version || S=bad; fi',
                  'if [ "$S" = ok ]; then',
                  f"  setsid sh {sh_quote(INTERNET_DIR + '/svc.sh')} </dev/null >/dev/null 2>&1 &",
                  "fi",
                  "echo $S"]
        code, text = self.sh(lines, timeout=20)
        if code != 0 or text.strip().splitlines()[-1:] != ["ok"]:
            self.sh([f"rm -f -- {sh_quote(INTERNET_DIR + '/key')} {sh_quote(INTERNET_DIR + '/version')}"])
            say(INTERNET_ARM_FAILED)
            return False, INTERNET_ARM_FAILED, None
        say(INTERNET_ARMED)
        return True, INTERNET_ARMED, key

    def hotspot_credentials(self):
        """(ssid, key) when the phone's own Wi-Fi service prints its hotspot credentials, else None. Never logged."""
        lines = ["echo PKSOFT", "dumpsys wifi 2>/dev/null | head -c 800000",
                 "echo PKCFG", "cmd wifi get-softap-configuration 2>/dev/null | head -c 40000"]
        code, text = self.sh(lines, timeout=20)
        if code is None:
            return None
        soft, _, cfg = text.partition("PKCFG")
        soft = soft.rsplit("PKSOFT", 1)[-1]
        windows = []
        low = soft.lower()
        start = 0
        while True:
            at = low.find("softap", start)
            if at < 0:
                break
            windows.append(soft[max(0, at - 200):at + 2000])
            start = at + 6
        windows.append(cfg)
        for blob in windows:
            found = {}
            for m in HOTSPOT_PAIR.finditer(blob):
                kind = "ssid" if m.group(1).lower() == "ssid" else "key"
                value = next((g for g in m.groups()[1:] if g is not None), "")
                found.setdefault(kind, value)
            if "ssid" in found and "key" in found:
                ssid, secret = found["ssid"], found["key"]
                if (ssid and secret and ssid.lower() != "null" and secret.lower() != "null"
                        and not CONTROL.search(ssid) and not CONTROL.search(secret)
                        and len(ssid) <= 128 and len(secret) <= 128):
                    return ssid, secret
        return None

    def mode_of(self, name):
        """The mode of a file in the phone's folder, like 400, or None when it is not there."""
        code, text = self._must([f"stat -c %a {sh_quote(PDIR + '/' + name)} 2>/dev/null || echo none"])
        value = clean(text).strip().split("\n")[-1]
        return value if OCTAL.fullmatch(value) else None

    def _bridge_lines(self):
        """Shell lines that print `running` only when the pid file names a process whose first argument is exactly
        pocketside-bridge and whose start time is the one recorded when it was started."""
        pid_file, started = sh_quote(PDIR + "/pid"), sh_quote(PDIR + "/started")
        awk_start = sh_quote("{print $22}")
        return [f"P=$(cat {pid_file} 2>/dev/null)", "R=no",
                'case "$P" in ""|*[!0-9]*) ;; *) A=$(tr "\\000" "\\n" < "/proc/$P/cmdline" 2>/dev/null | head -n 1); '
                f'T=$(awk {awk_start} "/proc/$P/stat" 2>/dev/null); '
                f'if [ "$A" = pocketside-bridge ] && [ "$T" = "$(cat {started} 2>/dev/null)" ]; then R=running; fi ;; esac',
                'echo "$R"']

    def bridge_running(self):
        code, text = self.sh(self._bridge_lines())
        return code == 0 and text.strip().split("\n")[-1:] == ["running"]

    def start_bridge(self):
        """Start the bridge detached, give it a moment, and say it failed when it is not running."""
        self._must([_start_line(), "sleep 0.3"])
        time.sleep(0.7)
        pid_file, started = sh_quote(PDIR + "/pid"), sh_quote(PDIR + "/started")
        self._must([f"P=$(cat {pid_file} 2>/dev/null); awk {sh_quote('{print $22}')} \"/proc/$P/stat\" "
                    f"> {started} 2>/dev/null"])
        if not self.bridge_running():
            raise Refused(BRIDGE_DOWN, "bridge_down")

    def stop_bridge(self):
        """End the bridge if it is running as recorded. True when it is not running afterwards."""
        if self.bridge_running():
            self._must([f"kill \"$(cat {sh_quote(PDIR + '/pid')})\""])
        for _ in range(6):
            if not self.bridge_running():
                return True
            time.sleep(0.5)
        return False

    def bridge_keys(self):
        """The bridge's own certificate, made on the phone: PEM text. Only the certificate crosses."""
        code, text = self.sh([f"{sh_assign('CLASSPATH', PDIR + '/bridge.dex')} "
                              f"{sh_assign('POCKETSIDE_DIR', PDIR)} app_process / Bridge keys"], timeout=30)
        word = "CERT" + "IFICATE"
        m = re.search(rf"-----BEGIN {word}-----[A-Za-z0-9+/=\s]+-----END {word}-----", text or "")
        if code != 0 or not m:
            raise Refused(KEYS_FAILED, "keys")
        return m.group(0) + "\n"

    def unpair_this_computer(self, pub_line):
        """Take this computer out of the phone's list of paired devices: list first, act only on exactly one match,
        act with the key's MD5 form, look again. Returns "removed" or "not_listed"."""
        key = pub_line.split()[0]
        md5 = md5_colon(pub_line)
        dex = sh_assign("CLASSPATH", PDIR + "/bridge.dex")
        listing = f"{dex} app_process / Unpair {sh_quote(key)} {sh_quote(md5)}"
        _, text = self.sh([listing], timeout=30)
        m = re.search(r"listed (\d+), matching (\d+)", text or "")
        if not m:
            raise Refused(UNPAIR_BY_HAND, "unpair")
        matching = int(m.group(2))
        if matching == 0:
            return "not_listed"
        if matching > 1:
            raise Refused(UNPAIR_MANY, "unpair_many")
        code, text = self.sh([f"{listing} go"], timeout=30)
        left = re.findall(r"matching (\d+)", text or "")
        if left and int(left[-1]) == 0:
            return "removed"
        # Removing this computer's own key can drop our adb connection before the phone prints its last count;
        # the phone's listing above already found exactly one match and the removal command was sent.
        if code is None:
            return "removed"
        raise Refused(UNPAIR_BY_HAND, "unpair")

    # ---------- the app

    def installed_path(self):
        """The phone's path of Pocketside's app, or "" when it is not installed."""
        _, text = self._must([f"pm path {sh_quote(PKG)}"], timeout=20)
        m = re.search(r"^package:(\S+)", text, re.M)
        return m.group(1) if m else ""

    def install(self, apk):
        """Install the signed app over one there with the same key. Each refusal has its own sentence."""
        res = self._adb(["-s", self._target(), "install", "-r", str(apk)], timeout=180)
        if not self._failed(res) and "Success" in res.text and "Failure" not in res.text:
            return
        token = re.search(r"INSTALL_[A-Z_]+", res.text)
        if token and token.group(0) in INSTALL_TEXT:
            key = INSTALL_TEXT[token.group(0)]
        elif re.search(r"Auto Blocker|Play Protect", res.text):
            key = "blocked"
        elif "No space left" in res.text:
            key = "no_space"
        else:
            key = "install"
        raise Refused(INSTALL_SENTENCE[key], f"install_{key}")

    def app_cert(self):
        """The SHA-256 of the certificate the installed app is signed with, read from its apk. None when the phone
        does not answer, or the apk has no signature this tool can read."""
        path = self.installed_path()
        if not path:
            return None
        folder = _work_dir()
        local = folder / f"cert-{secrets.token_hex(8)}.apk"
        try:
            res = self._adb(["-s", self._target(), "pull", path, str(local)], timeout=180)
            if self._failed(res) or not local.is_file():
                return None
            return apk_cert_sha(local)
        finally:
            with contextlib.suppress(OSError):
                local.unlink()
            with contextlib.suppress(OSError):
                folder.rmdir()

    def app_kind(self, root=None):
        """Whether the installed app is signed with this computer's key, the publisher key, another key, or cannot be read."""
        try:
            mine = own_cert_sha()
        except Exception:
            mine = None
        return app_cert_kind(self.app_cert(), mine, publisher_cert_sha(root))

    def uninstall_app(self):
        """Take the app away when it is signed with this computer's key; the app is told to end its quiet mode first.
        Returns ("absent", ""), ("removed", "") or ("left", sentence) when the key does not match or is not known."""
        if not self.installed_path():
            return "absent", ""
        try:
            mine = own_cert_sha()
        except Exception:
            mine = None
        theirs = self.app_cert()
        if mine is None or theirs is None:
            return "left", APP_UNKNOWN
        if theirs != mine:
            return "left", APP_OTHER_KEY
        self.sh([f"am broadcast --include-stopped-packages -n {sh_quote(PKG + '/.Setup')} "
                 f"-a {sh_quote(PKG + '.END')} >/dev/null 2>&1"], timeout=20)
        self.sh([f"cmd notification disallow_listener {sh_quote(LISTENER)}",
                 f"cmd deviceidle whitelist {sh_quote('-' + PKG)}"], timeout=20)
        self._adb(["-s", self._target(), "uninstall", PKG], timeout=60)
        if self.installed_path():
            return "left", APP_STILL
        return "removed", ""

    # ---------- rights

    def has(self, right):
        """Whether the phone gives this right now."""
        if right == "listener":
            _, text = self._must(["settings get secure enabled_notification_listeners"])
            return LISTENER in clean(text, 4096).strip().split(":")
        if right == "battery":
            _, text = self._must(["cmd deviceidle whitelist"], timeout=20)
            return PKG in [w for line in text.splitlines() for w in re.split(r"[,\s]+", line.strip())]
        if right == "notifications":
            _, text = self._must([f"dumpsys package {sh_quote(PKG)}"], timeout=30)
            return f"{POST}: granted=true" in text
        if right == "sensitive":
            return self._appop(SENSITIVE) == "allow"
        if right == "local_network":
            _, text = self._must([f"dumpsys package {sh_quote(PKG)}"], timeout=30)
            return f"{LOCAL}: granted=true" in text
        raise ValueError(f"not a right: {right}")

    def _appop(self, op):
        _, text = self._must([f"cmd appops get {sh_quote(PKG)} {sh_quote(op)}"])
        m = re.search(rf"{op}: (\w+)", text)
        return m.group(1) if m else None

    def _listener(self, on):
        verb = "allow_listener" if on else "disallow_listener"
        self._must([f"cmd notification {verb} {sh_quote(LISTENER)}"])
        for _ in range(10 if on else 1):
            if self.has("listener") == on:
                return True
            time.sleep(0.3)
        return self.has("listener") == on

    def give(self, right):
        """Give one right; True when the phone has it afterwards, False when it refused, None when this Android has no
        such right (sensitive notifications exist from SDK 35 only). The listener is given again around the
        sensitive-notifications right, which the phone reads when the listener connects."""
        if right == "listener":
            self._listener(True)
        elif right == "battery":
            self._must([f"cmd deviceidle whitelist {sh_quote('+' + PKG)}"])
        elif right == "notifications":
            self._must([f"pm grant {sh_quote(PKG)} {sh_quote(POST)}"])
        elif right == "local_network":
            code, _ = self.sh([f"pm grant {sh_quote(PKG)} {sh_quote(LOCAL)}"])
            return code == 0 and self.has(right)
        elif right == "sensitive":
            if (self.facts().get("sdk") or 0) < 35:
                return None
            was = self.has("listener")
            if was:
                self._listener(False)
            self._must([f"cmd appops set {sh_quote(PKG)} {sh_quote(SENSITIVE)} allow"])
            if was and not self._listener(True):
                raise Refused(LISTENER_BACK, "listener_back")
        else:
            raise ValueError(f"not a right: {right}")
        return self.has(right)

    def take(self, right):
        """Take one right back; True when the phone no longer has it, None when this Android has no such right.
        Sensitive notifications take the listener off and give it again around the change."""
        if right == "listener":
            self._listener(False)
        elif right == "battery":
            self._must([f"cmd deviceidle whitelist {sh_quote('-' + PKG)}"])
        elif right == "notifications":
            self._must([f"pm revoke {sh_quote(PKG)} {sh_quote(POST)}"])
        elif right == "local_network":
            self.sh([f"pm revoke {sh_quote(PKG)} {sh_quote(LOCAL)}"])
            return not self.has(right)
        elif right == "sensitive":
            if (self.facts().get("sdk") or 0) < 35:
                return None
            was = self.has("listener")
            if was:
                self._listener(False)
            self._must([f"cmd appops set {sh_quote(PKG)} {sh_quote(SENSITIVE)} default"])
            if was and not self._listener(True):
                raise Refused(LISTENER_BACK, "listener_back")
        else:
            raise ValueError(f"not a right: {right}")
        return not self.has(right)


def model_put(p, folder, say=print):
    """Put the pinned model files and NOTICE.txt on `p`, checking each file and writing model.sums last."""
    return Phone.model_put(p, folder, say)


def model_remove(p, here, say=print):
    """Take the model folder's closed list off `p`; an unknown file is left and named; say where `here` is."""
    return Phone.model_remove(p, here, say)


def internet_arm(p, scripts, say=print):
    """Write the internet helper and a new key on `p`; returns (ok, text, key), the key for the Python caller only."""
    return Phone.internet_arm(p, scripts, say)


def hotspot_credentials(p):
    """(ssid, key) when the phone's Wi-Fi service prints its hotspot credentials, else None; never logged."""
    return Phone.hotspot_credentials(p)
