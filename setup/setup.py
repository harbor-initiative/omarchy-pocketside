# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Setup: the steps that put Pocketside on this computer and on the phone. Each step looks first and does only what
is missing, so running it again changes nothing that is right already.

`setup` runs them in order, `setup STEP` runs one, `setup --auto` is the service's own repair (the helper and the
connection only: it asks no question and never pairs). Everything placed here is listed in placed.json before it is
placed, and what goes onto the phone is listed there as a phone-* item. Questions are asked one at a time, and only
on a terminal: the service's own repair gets none.
"""
import base64
import contextlib
import hashlib
import importlib
import io
import json
import os
import re
import secrets
import shutil
import signal
import ssl
import stat
import subprocess
import sys
import time
from pathlib import Path

import common
import fetch
import pair as pairing
import phone
import placed
import qr
import settings
import sign
import version
from placed import Refused
from phone import sh_quote

SRC = Path(__file__).resolve().parent.parent     # the copy this runs from: the plugin folder, or a version
HOME = Path(placed._home())
DATA = common.DATA
WORK = common.CACHE / "setup-work"              # the work of one step; emptied when it starts and ends
PLUGIN = HOME / ".config" / "omarchy" / "plugins" / "harbor-initiative.pocketside"
UNIT = HOME / ".config" / "systemd" / "user" / "pocketside.service"
WANTS = HOME / ".config" / "systemd" / "user" / "graphical-session.target.wants" / "pocketside.service"
COMMAND = HOME / ".local" / "bin" / "pocketside"
COPIED = ("service", "setup", "options", "desktop", "system", "phone")
TOOLS = common.TOOLS
SCRCPY_TESTED = "5.0.1"
RIGHTS = ("sensitive", "listener", "battery", "notifications")
LAN_RIGHT = "local_network"
LINK_ASK = "How should your phone reach this computer? Enter for Tailscale, or type lan for this local network:"
LINK_LAN = "Using this local network (LAN) without Tailscale."
LINK_FIREWALL = "Firewall: if UFW is on, run: sudo pocketside system link"
OPENING = (
    "Pocketside connects this computer with your Android phone. This takes about ten minutes.\n\n"
    "You need:\n"
    "  - your phone beside you, unlocked, on the same Wi-Fi as this computer\n"
    "  - for Tailscale: Tailscale on both, signed in with the same account (on the phone: from the Play Store)\n"
    "  - for a local network: both on the same Wi-Fi or local network\n\n"
    "It puts a command, a background service and window rules on this computer, and a helper and a\n"
    "small app on your phone. pocketside uninstall takes everything back.")
OPEN_ASK = "Press Enter to begin, or Ctrl+C to leave:"
INTERRUPTED = ("Setup stopped. What is done stays. Run pocketside setup to go on, or pocketside uninstall to take it "
               "back.")


class _Stopped(BaseException):
    """A termination signal stopped setup; unwinds through the cleanup paths."""


PAIR_FRAME = (
    "Pairing: Your phone lets this computer in with a six-digit code. On the phone:\n"
    "  1. Settings > About phone > Software information: tap Build number seven times.\n"
    "     This shows Developer options. Skip it if you have them already.\n"
    "  2. Settings > Developer options: turn on Wireless debugging.\n"
    "  3. Tap the words Wireless debugging, then Pair device with pairing code. Leave that page open.\n"
    "The names differ a little from phone to phone.\n"
    "Good to know: a paired computer has full control of the phone. Do this on a network you trust.\n"
    "Waiting for your phone to show its code (Ctrl+C stops) ...")
PAIR_ALREADY = "Your phone is paired already."
APP_FRAME = (
    "App on your phone: To show your phone's alerts here, a small app goes on your phone. It is signed on\n"
    "this computer. It gets these rights:\n"
    "  - Notifications: it reads all of your phone's notifications and sends them to this computer only.\n"
    "  - Battery: it may run in the background, so alerts still arrive while the screen is off.\n"
    "  - Its own notices: it may show a note while it shares a file.\n"
    "{codes}"
    "Without the app the phone's screen still works here, but no alerts and no sharing from the phone.")
CODES_LINE = "  - Login codes: Android lets it read them too.\n"
APP_ASK = "Press Enter to install it, or type n to leave it out:"
LEFT_OUT = "Left out. Put it in later with: pocketside setup app"
APP_UPDATE = "Updating the alerts app on your phone to this version."
TS_CHECKING = "Checking that Tailscale is on your phone."
TS_NOT_INSTALLED = ("Tailscale isn't on your phone. Install it from the Play Store, sign in with the same account as on "
                    "this computer, then press Enter:")
TS_STILL_MISSING = ("Tailscale isn't on your phone yet. Install it from the Play Store, sign in with the same account as "
                    "on this computer, then run setup again.")
LOCKED_NOW = "This computer is locked. Setup waits until you unlock it."
LOCKED_STOP = "This computer is still locked. Unlock it, then run setup again."
MISSING = "These programs are missing here: {names}. The command that installs them is: {command}"
WAIT_ENTER = "Run that command in a terminal, then press Enter here and setup looks again."
MISSING_STOP = "These programs are missing here: {names}. Run the command shown above, then run setup again."
MISSING_AGAIN = "These programs are still missing here: {names}. Run the command shown above, then run setup again."
NO_SYSTEMD = "This computer has no systemctl, which comes with systemd. Pocketside needs systemd to run here."
SIGN_IN = "Tailscale on this computer isn't signed in yet. Sign in with: tailscale up. Then run setup again."
TS_OFF_HERE = "Tailscale is off on this computer. Turn it on with: tailscale up. Then run setup again."
SCRCPY_OTHER = "scrcpy {} is not the tested version ({}). Pocketside works with it, but it may not work well."
RELOAD = "Couldn't reload this computer's user services. Run setup again."
SERVICE_DOWN = "Pocketside couldn't start on this computer. Run setup again."
NO_SERVER = "The scrcpy program here is missing a file it needs. Reinstall scrcpy, then run setup again."
KEYS_FAILED = "Couldn't make this computer's keys. Run setup again."
NO_PHONE = "Your phone is not paired with Pocketside yet. Run setup again and type the six digits it shows."
TS_PHONE = "Tailscale is off on your phone. Open the Tailscale app on the phone and turn it on, then run setup again."
PHONE_LOCKED = "Your phone is locked. Unlock it, then run setup again: its app needs the screen to give its rights."
HELPER_DOWN = "Pocketside's helper didn't stay running on your phone. Run setup again."
NO_LINK = ("Pocketside started on this computer, but your phone didn't reach it. Check that both are on Tailscale with "
           "the same account, then run setup again.")
NO_LINK_LAN = ("Pocketside started on this computer, but your phone didn't reach it. Check that both are on the same "
               "local network and that the firewall allows this computer's port, then run setup again.")
APP_NO_FILE = "The app file for your phone is missing from this copy of Pocketside. Run setup again."
APP_OTHER_KEY = ("The alerts app on your phone was set up with another key, so it cannot be updated in place. The "
                 "0.2.0 download is publisher-signed: uninstall Pocketside on the phone (Settings > Apps > Pocketside "
                 "> Uninstall), which erases its app data; install the 0.2.0 app from https://pocketside.porb.dev/, "
                 "then run setup again to pair the phone again.")
APP_UNKNOWN = ("The key of the alerts app on your phone could not be read, so it was left as it is. Uninstall it on "
               "the phone, then run setup again.")
APP_MIGRATE_PUBLISHER = phone.APP_MIGRATE_PUBLISHER
APP_PUBLISHER_KEY = phone.APP_PUBLISHER_KEY
APP_OTHER_COMPUTER = ("The alerts app on your phone is set up for another computer, so nothing was changed. Run setup "
                      "again and type y to take it over.")
APP_KEY_GONE = ("The alerts app on your phone has lost its key. Uninstall it on the phone (Settings > Apps > "
                "Pocketside > Uninstall), then run setup again.")
APP_BAD = "The alerts app on your phone didn't take the settings. Run setup again."
APP_NO_ANSWER = "The alerts app on your phone didn't answer. Run setup again."
APP_NO_LINK = ("The alerts app is set up on your phone, but it didn't reach this computer. Check that both are on "
               "Tailscale with the same account, then run setup again.")
APP_NO_LINK_LAN = ("The alerts app is set up on your phone, but it didn't reach this computer. Check that both are on "
                   "the same local network, then run setup again.")
LAN_NO_ADDRESS = ("LAN is chosen, but this computer has no local network address. Connect it to Wi-Fi or a cable "
                  "network, then run setup again.")
LAN_TAILSCALE_SKIP = "LAN is chosen, so Tailscale is not needed."
LAN_PAIR_FRAME = ("Pairing code: Open Pocketside on your phone and scan this code, or open the link below on your "
                  "phone. It works once and expires in 10 minutes (Ctrl+C stops) ...")
LAN_PAIR_TIMEOUT = ("The pairing code ran out before your phone paired. Run setup again to show a new code.")
PAIR_TTL = 600                         # s the pairing token lives
PAIR_WAIT = 300                        # s setup waits for the phone's certificate after showing the code
PAIR_CONNECT_WAIT = 30                 # s setup waits for the app to connect after the pairing certificate is placed
TAKE_OVER = ("The alerts app on your phone is set up for another computer. Type y to set it up for this computer "
             "instead, which forgets the other one. Press Enter to leave it:")
NO_RIGHT = "This Android has no such right, so nothing is needed for it."
DESKTOP_MISSING = "Window rules and keys aren't in this copy yet. The phone's window works anyway."
CHOICE_ASK = "Type the numbers of the switches to turn on, for example 1 4, or press Enter to leave them all off:"
STEPS_TEXT = "Steps are: {}."
READY = (
    "Pocketside is ready. Click the phone in the bar to see your phone's alerts and to open its screen.\n"
    "What it may do: pocketside option        If something doesn't work: pocketside check\n"
    "Remove everything: pocketside uninstall, then omarchy plugin remove harbor-initiative.pocketside")


class Ctx:
    """What one run of setup holds: the record, the phone once it is connected, and how it talks to the person."""

    def __init__(self, auto, out, build, frontend=None):
        self.auto, self.out, self.build = auto, out, build
        self.frontend = frontend
        self.label = ""
        self.rec = None
        self.phone = None
        self.refused_rights = []
        self.only = None

    def say(self, text):
        """A sentence about the step that runs: its label, then the sentence."""
        self.out(f"{self.label}: {text}")

    def line(self, text):
        self.out(text)

    def ask(self, question):
        """The typed answer, or None when no one can type one (the service's own repair, or no input)."""
        if self.frontend is not None:
            return self.frontend.ask(question)
        if self.auto:
            return None
        print(question, flush=True)
        text = sys.stdin.readline()
        return text.strip("\r\n") if text else None

    def emit(self, event, **fields):
        """A structured event for a frontend; nothing in a terminal."""
        if self.frontend is not None:
            self.frontend.emit(event, **fields)

    def qr(self, kind, payload, expires=0):
        """A QR event with the module matrix; the payload stays in memory, never argv or a file."""
        rows = qr.encode(payload, "M")
        self.emit("qr", kind=kind, text=payload, rows=rows, size=len(rows), expires=expires)


def wait_for(check, limit, pause=0.5):
    end = time.monotonic() + limit
    while not check():
        if time.monotonic() >= end:
            return False
        time.sleep(pause)
    return True


def listed(rec, kind, what):
    return any(it["kind"] == kind and it["what"] == what for it in rec.items())


def state():
    return common.read_state() or {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ---------- this computer

def locked_now():
    try:
        return (common.RUN / "locked").read_text().strip() == "yes"
    except OSError:
        return False


def wait_unlocked(c):
    """A locked computer: setup waits and says so. The service's own repair waits less."""
    if not locked_now():
        return
    c.say(LOCKED_NOW)
    if not wait_for(lambda: not locked_now(), 100 if c.auto else 600, 2):
        raise Refused(LOCKED_STOP, "locked")


def tailscale_here():
    return common.tailscale_ip()


def link_mode():
    """The chosen transport: "lan" or the default "tailscale"."""
    return "lan" if settings.load().get("link") == "lan" else "tailscale"


def _saved_link():
    """The transport choice written in settings.json, or None when it was not chosen yet."""
    try:
        raw = json.loads(settings.FILE.read_text())
    except (OSError, ValueError, AttributeError):
        return None
    value = raw.get("link") if isinstance(raw, dict) else None
    return value if value in ("lan", "tailscale") else None


def choose_link(c):
    """Ask for the transport once on a terminal; Enter keeps Tailscale. Never asks under --auto or without a terminal."""
    if c.auto or _saved_link() is not None or (c.frontend is None and not sys.stdin.isatty()):
        return link_mode()
    answer = (c.ask(LINK_ASK) or "").strip().lower()
    choice = "lan" if answer in ("lan", "2", "local") else "tailscale"
    settings.update(lambda d: d.__setitem__("link", choice))
    if choice == "lan":
        c.say(LINK_LAN)
    return choice


def link_host():
    """This computer's first address for the chosen transport; one plain sentence when there is none."""
    link = link_mode()
    addresses = common.link_addresses(link) or []
    if not addresses:
        if link == "lan":
            raise Refused(LAN_NO_ADDRESS, "lan_no_address")
        raise Refused(TS_OFF_HERE, "tailscale_off_here")
    return addresses[0]


def copied_files():
    """Every file of this copy, in the folders that run: {name: bytes}. The command itself is placed apart."""
    out = {}
    for top in COPIED:
        base = SRC / top
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix == ".pyc":
                continue
            rel = p.relative_to(SRC).as_posix()
            if rel != "service/pocketside":
                out[rel] = p.read_bytes()
    return out


def place_program(rec):
    """The copy under the data folder, the command, the user's service: each listed before it is placed."""
    folder = DATA / "versions" / version.VERSION
    rec.place_tree(folder, copied_files())
    command = (SRC / "service" / "pocketside").read_bytes()
    rec.place_file(folder / "service" / "pocketside", command, mode=0o755, kind="file")
    rec.place_link(DATA / "current", str(folder))
    rec.place_link(COMMAND, str(DATA / "current" / "service" / "pocketside"))
    unit = (SRC / "service" / "pocketside.service.in").read_text().replace("@DATA@", str(DATA))
    rec.place_file(UNIT, unit.encode(), mode=0o644, kind="unit")
    rec.place_link(WANTS, str(UNIT))        # the link that enabling makes: listed, so that it is taken back too
    if common.out("systemctl", "--user", "daemon-reload", t=15)[0] is False:
        raise Refused(RELOAD, "reload")
    common.out("systemctl", "--user", "enable", "pocketside.service", t=15)


def missing_programs():
    """The programs setup needs that this computer does not have, with the package each one comes from."""
    lan = link_mode() == "lan"
    return [(name, pkg) for name, pkg in TOOLS
            if pkg and not shutil.which(name) and not (lan and name == "tailscale")]


def install_command(missing):
    """The one command that installs every missing program. Setup shows it and never runs it."""
    return common.install_line(missing)


def computer(c):
    link = choose_link(c)
    if link == "lan":
        c.say("Checking the programs. Nothing is asked.")
    else:
        c.say("Checking the programs and Tailscale. Nothing is asked.")
    if not shutil.which("systemctl"):
        raise Refused(NO_SYSTEMD, "systemd")
    missing = missing_programs()
    if missing:
        names = ", ".join(name for name, _ in missing)
        c.say(MISSING.format(names=names, command=install_command(missing)))
        if c.ask(WAIT_ENTER) is None:
            raise Refused(MISSING_STOP.format(names=names), "missing")
        missing = missing_programs()
        if missing:
            raise Refused(MISSING_AGAIN.format(names=", ".join(name for name, _ in missing)), "missing")
        c.say("The programs are there now.")
    ok, text = common.out("scrcpy", "--version", t=5)
    found = re.search(r"\d+\.\d+\.\d+", text) if ok else None
    if found and found.group(0) != SCRCPY_TESTED:
        c.say(SCRCPY_OTHER.format(found.group(0), SCRCPY_TESTED))
    if link == "lan":
        if not (common.lan_addresses() or []):
            raise Refused(LAN_NO_ADDRESS, "lan_no_address")
    elif not tailscale_here():
        _, status = common.out("tailscale", "status", "--json", "--peers=false", t=8)
        raise Refused(SIGN_IN if '"NeedsLogin"' in status else TS_OFF_HERE, "tailscale_off_here")
    place_program(c.rec)
    c.say("Done.")
    if link == "lan" and not c.auto:
        c.say(LINK_FIREWALL)


# ---------- keys

def make_pair(subject, days):
    """A new EC key and its self-signed certificate, as bytes. Written only in the work folder, for a moment."""
    common.private_dir(WORK)
    try:
        key = _openssl(["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"])
        path = WORK / f"key-{os.getpid()}.pem"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)      # private from the first byte
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        try:
            cert = _openssl(["req", "-new", "-x509", "-key", str(path), "-subj", subject, "-days", str(days), "-sha256"])
        finally:
            path.unlink(missing_ok=True)
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return key, cert


def _openssl(args):
    try:
        done = subprocess.run(["openssl", *args], capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Refused(KEYS_FAILED, "keys") from None
    if done.returncode != 0:
        raise Refused(KEYS_FAILED, "keys")
    return done.stdout


def _harden_key(path):
    """Make an existing private key readable by this user only; a key that cannot be made private stops setup."""
    if path.exists():
        try:
            os.chmod(path, 0o600)
        except OSError:
            raise Refused(KEYS_FAILED, "keys") from None


def ensure_pair(rec, key_path, cert_path, subject, days):
    """A key and its certificate, each listed before it is written. A key left without its certificate by an
    interrupted run gets a certificate made from that key, so the key is never replaced."""
    _harden_key(key_path)
    if not key_path.exists():
        key, cert = make_pair(subject, days)
        rec.place_file(key_path, key, mode=0o600)
        rec.place_file(cert_path, cert, mode=0o600)
    elif not cert_path.exists():
        cert = _openssl(["req", "-new", "-x509", "-key", str(key_path), "-subj", subject, "-days", str(days),
                         "-sha256"])
        rec.place_file(cert_path, cert, mode=0o600)


def prepare_keys(rec):
    """This computer's own keys: the TLS pair the phone trusts, and the key that signs the app. Each made once."""
    ensure_pair(rec, common.LINK / "computer.key", common.LINK / "computer.crt", "/CN=pocketside", 3650)
    sign_dir = common.CONFIG / "sign"
    ensure_pair(rec, sign_dir / sign.KEY_NAME, sign_dir / sign.CERT_NAME, sign.SUBJECT, sign.CERT_DAYS)


def keys_ok():
    return all((common.LINK / n).exists() for n in ("computer.key", "computer.crt", "bridge.crt")) and \
        (common.CONFIG / "sign" / sign.KEY_NAME).exists()


def keys(c):
    c.say("Making this computer's keys and getting Pocketside's part. Nothing is asked.")
    c.line("  The first time, Pocketside's part comes from the internet.")
    shutil.rmtree(WORK, ignore_errors=True)          # a key that a killed run left behind goes first
    _harden_key(common.LINK / "computer.key")
    if keys_ok():
        c.say("Done. They were made before.")
        return
    prepare_keys(c.rec)
    part = phone_part(c)
    phone_certificate(c, part)
    c.say("Done.")


def phone_certificate(c, part):
    """The phone's own certificate, made on the phone, and kept here; the phone gets this computer's certificate."""
    p = connect(c)
    ensure_phone_folder(c, p)
    send_if_changed(p, part / "bridge.dex", "bridge.dex")
    if not (common.LINK / "bridge.crt").exists():
        pem = p.bridge_keys()
        c.rec.place_file(common.LINK / "bridge.crt", pem.encode(), mode=0o600)


# ---------- the phone part: download (or build) it, sign the app, place it in the data folder

def _kept_app(target):
    """The app kept with this version, as bytes, when it is signed with this computer's key; else None."""
    path = target / "app.apk"
    if not path.is_file():
        return None
    try:
        ours = phone.apk_cert_sha(path) == phone.own_cert_sha()
    except (OSError, ValueError, sign.Refusal):
        ours = False
    return path.read_bytes() if ours else None


def phone_part(c):
    """The checked phone part for this version, with the app signed here: Pocketside's data folder, listed. The service's
    own repair (auto) only uses a part that is there and good: it never downloads or builds one."""
    try:
        rel = fetch.release(SRC)
    except Refused:
        if c.auto:
            raise Refused(PART_AGAIN, "setup") from None
        raise
    target = DATA / "phone" / rel["version"]
    if fetch.verified(target, rel) and _kept_app(target) is not None:
        return target
    if c.auto:
        raise Refused(PART_AGAIN, "setup")
    shutil.rmtree(WORK, ignore_errors=True)
    common.private_dir(WORK)
    try:
        if c.build:
            folder = fetch.build("setup", SRC, WORK, WORK)
        else:
            folder = fetch.fetch("setup", SRC, WORK, WORK)
        files = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
        kept = _kept_app(target)
        files["app.apk"] = kept if kept is not None else sign_app(folder / "app-unsigned.apk")
        c.rec.place_tree(target, files)
    except sign.Refusal as e:
        raise Refused(str(e), "sign") from None
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return target


def sign_app(unsigned):
    """The app signed with this computer's key, as bytes. It is made in the work folder and read back."""
    common.private_dir(WORK)
    out = WORK / "app-signed.apk"
    with contextlib.redirect_stdout(io.StringIO()):
        sign.cmd_sign(common.CONFIG / "sign", unsigned, out)
    return out.read_bytes()


# ---------- the phone

def connect(c):
    """The phone, connected by the serial in phone.json; once while a step uses it."""
    if c.phone is None:
        serial = pairing.paired_serial()
        if serial is None:
            raise Refused(NO_PHONE, "unpaired")
        p = phone.Phone(serial)
        try:
            p.__enter__()
            p.connect()
        except BaseException:           # any failure: Pocketside's adb server is closed, not left running
            p.close()
            raise
        c.phone = p
    return c.phone


def close_phone(c):
    """End Pocketside's adb server and forget the phone until a step needs it again."""
    if c.phone is not None:
        p, c.phone = c.phone, None
        with contextlib.suppress(Exception):
            p.close()


def ensure_phone_folder(c, p):
    """Pocketside's folder on the phone, listed before it is made."""
    if not listed(c.rec, "phone-folder", phone.PDIR):
        existed = p.sh([f"[ -d {sh_quote(phone.PDIR)} ] && echo yes || echo no"])[1].strip().endswith("yes")
        c.rec.add("phone-folder", phone.PDIR, side="phone", had=existed)
    p.make_folder()


def send_if_changed(p, local, name):
    """Copy a file to the phone unless it is there already with the same hash. True when it was copied."""
    want = sha(Path(local).read_bytes())
    have = p.sh([f"sha256sum {sh_quote(phone.PDIR + '/' + name)} 2>/dev/null"])[1].split()[:1]
    if have == [want]:
        return False
    p.send(Path(local), name)
    return True


def scrcpy_server():
    """The server file of the installed scrcpy: beside its program, in the share folder."""
    binary = shutil.which("scrcpy")
    path = Path(binary).parent.parent / "share" / "scrcpy" / "scrcpy-server" if binary else None
    if path is None or not path.is_file():
        raise Refused(NO_SERVER, "scrcpy")
    return path


def tailscale_on_phone(p):
    code, text = p.sh(["ip -4 -o addr show 2>/dev/null | grep -qE 'inet 100\\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])"
                              "\\.' && echo on"])
    return code == 0 and text.strip() == "on"


def tailscale_installed(p):
    """True when Tailscale's app is on the phone: pm path names its package when it is."""
    return re.search(r"^package:", p.sh(["pm path com.tailscale.ipn"])[1], re.M) is not None


def tailscale(c):
    """Tailscale on the phone is checked, never turned on from here: the sentence says what to do."""
    if link_mode() == "lan":
        c.say(LAN_TAILSCALE_SKIP)
        return
    c.say(TS_CHECKING)
    p = connect(c)
    if not tailscale_installed(p):
        close_phone(c)
        if c.ask(TS_NOT_INSTALLED) is None:
            raise Refused(TS_STILL_MISSING, "tailscale_missing")
        p = connect(c)
        if not tailscale_installed(p):
            raise Refused(TS_STILL_MISSING, "tailscale_missing")
    if not tailscale_on_phone(p):
        raise Refused(TS_PHONE, "tailscale_off_phone")
    c.say("Done.")


def pair(c):
    if pairing.paired_serial() is not None:
        pairing.check_stored_android()
        c.say(PAIR_ALREADY)
        return
    if not c.auto:
        c.line(PAIR_FRAME)
    wait_unlocked(c)
    pairing.run(c.rec, c.say, c.ask, wait=not c.auto)
    c.say("Done.")


def bridge(c):
    c.say("Copying Pocketside's helper to your phone and starting it. Nothing is asked.")
    if c.auto and not keys_ok():
        raise Refused("Set up Pocketside again: run pocketside setup in a terminal.", "setup")
    wait_unlocked(c)
    prepare_keys(c.rec)
    p = connect(c)
    part = phone_part(c)
    ensure_phone_folder(c, p)
    changed = send_if_changed(p, part / "bridge.dex", "bridge.dex")
    if not (common.LINK / "bridge.crt").exists():
        phone_certificate(c, part)
    changed = send_if_changed(p, scrcpy_server(), "scrcpy-server.jar") or changed
    changed = send_if_changed(p, common.LINK / "computer.crt", "computer.crt") or changed
    host = link_host()
    want = f"host={host}\nport={settings.load()['port']}\nlost=60\nbuild={part.name}\n"
    have = p.sh([f"cat {sh_quote(phone.PDIR + '/config')} 2>/dev/null"])[1].strip()
    if p.bridge_running() and have == want.strip() and not changed:
        c.say("Done. It was running already.")
        return
    if p.bridge_running():
        p.stop_bridge()
    p.send_text("config", want)
    try:
        p.start_bridge()
    except Refused:
        raise Refused(HELPER_DOWN, "bridge_down") from None
    c.say("Done.")


def connected(c):
    c.say("Starting Pocketside on this computer and waiting for your phone. Nothing is asked.")
    if state().get("phone", {}).get("bridge"):
        c.say("Done.")
        return
    if common.out("systemctl", "--user", "start", "pocketside.service", t=15)[0] is False:
        raise Refused(SERVICE_DOWN, "service")
    if not wait_for(lambda: bool(state().get("phone", {}).get("bridge")), 40):
        raise Refused(NO_LINK_LAN if link_mode() == "lan" else NO_LINK, "no_link")
    c.say("Done.")


def _choices_made():
    """Whether the switches step ran before: an older settings file without `link`, or one marked `choices`."""
    try:
        raw = json.loads(settings.FILE.read_text())
    except OSError:
        return False
    except (ValueError, UnicodeDecodeError):
        return True
    if not isinstance(raw, dict):
        return True
    return raw.get("choices") is True or "link" not in raw


def choices(c):
    if _choices_made():
        c.say("Done. Your choices were made before.")
        return
    c.say("Eight switches. All are off now. Each one says what it means for your privacy.")
    if c.auto:
        settings.update(lambda d: d.__setitem__("choices", True))
        c.say("All are off. Change them on the panel's page What may it do?, or with: pocketside option NAME on")
        return
    names = list(settings.CORE_SAYS)
    for number, name in enumerate(names, 1):
        c.line(f"  {number}. {name}: {settings.CORE_SAYS[name]}")
    picked = {names[int(x) - 1] for x in (c.ask(CHOICE_ASK) or "").split()
              if x.isdigit() and 1 <= int(x) <= len(names)}

    def change(d):
        for name in picked:
            d["on"][name] = True
        d["choices"] = True
    settings.update(change)
    c.say(f"Switches on: {', '.join(sorted(picked)) or 'none'}.")
    c.say("Change any of them with: pocketside option NAME on|off")


def app_kind(p, root=SRC):
    """Classify the app on the phone: this computer's key, the publisher key, unknown, or another key."""
    try:
        mine = phone.own_cert_sha()
    except Exception:
        mine = None
    return phone.app_cert_kind(p.app_cert(), mine, phone.publisher_cert_sha(root))


def app_migration(kind, target="local"):
    """(code, sentence) when switching between a per-computer-signed and a publisher-signed app needs an explicit
    uninstall, reinstall and re-pair; None when the install can go ahead."""
    if target == "publisher":
        if kind == phone.CERT_LOCAL:
            return "app_migrate", APP_MIGRATE_PUBLISHER
        if kind == phone.CERT_OTHER:
            return "other_key", APP_OTHER_KEY
    if target == "local" and kind == phone.CERT_PUBLISHER:
        return "app_publisher", APP_PUBLISHER_KEY
    return None


def app(c):
    """The alerts app: one question for it and its rights together. Only Enter or a yes installs it; no answer, or any
    other text, leaves it out, and the setting `alerts` says so until `setup app` puts it in. An app of ours that is older than this version is replaced; a newer one stays."""
    if c.only != "app" and not settings.load()["alerts"]:
        c.say(LEFT_OUT)
        return
    wait_unlocked(c)
    prepare_keys(c.rec)
    p = connect(c)
    locked_code, locked_text = p.sh(["dumpsys window 2>/dev/null | grep -q 'mShowingLockscreen=true' && echo locked"])
    if locked_code == 0 and locked_text.strip() == "locked":
        raise Refused(PHONE_LOCKED, "phone_locked")
    if p.installed_path():
        kind = app_kind(p)
        if kind == phone.CERT_UNKNOWN:
            raise Refused(APP_UNKNOWN, "app_unknown")
        if kind == phone.CERT_OTHER:
            raise Refused(APP_OTHER_KEY, "other_key")
        if app_plan(installed_code(p), app_code(fetch.release(SRC)["version"])) == "replace":
            migration = app_migration(kind, "local")
            if migration is not None:
                raise Refused(migration[1], migration[0])
            c.say(APP_UPDATE)
            put_app(c, p)
    else:
        codes = settings.load()["on"].get("codes") is True
        close_phone(c)
        c.line(APP_FRAME.format(codes=CODES_LINE if codes else ""))
        answer = c.ask(APP_ASK)
        if answer is None or answer.strip().lower() not in ("", "y", "yes"):
            settings.update(lambda d: d.update(alerts=False))
            c.say(LEFT_OUT)
            return
        p = connect(c)
        put_app(c, p)
    if not settings.load()["alerts"]:
        settings.update(lambda d: d.update(alerts=True))
    app_rights(c, p)
    exchange(c, p)
    c.say("Done.")


def put_app(c, p):
    """The app goes onto the phone, signed with this computer's key; it is listed before it is put there."""
    apk = phone_part(c) / "app.apk"
    if not apk.is_file():
        raise Refused(APP_NO_FILE, "app_file")
    if not listed(c.rec, "phone-app", phone.PKG):
        c.rec.add("phone-app", phone.PKG, side="phone", had=False)
    p.install(apk)


def app_code(version_text):
    """The version code the app is built with: major * 10000 + minor * 100 + patch, as phone/build.sh writes it."""
    major, minor, patch = (int(x) for x in version_text.split(".")[:3])
    return major * 10000 + minor * 100 + patch


def installed_code(p):
    """The version code of the app on the phone; None when the phone does not say."""
    found = re.search(r"versionCode=(\d+)", p.sh([f"dumpsys package {sh_quote(phone.PKG)} 2>/dev/null"])[1])
    return int(found.group(1)) if found else None


def app_plan(installed, wanted):
    """What to do with an app of ours that is on the phone already, by version: "replace" when it is older than this
    version; "keep" when it is the same or newer (Android refuses a downgrade) or its version cannot be read."""
    return "replace" if installed is not None and installed < wanted else "keep"


def app_rights(c, p):
    """Each right the app needs is given. A right the phone refuses is named with its taps. The frame before the
    question has already said what each right is for."""
    codes_on = settings.load()["on"].get("codes") is True
    rights = RIGHTS + ((LAN_RIGHT,) if link_mode() == "lan" else ())
    for right in rights:
        if right == "sensitive" and not codes_on:
            if p.has("sensitive"):
                p.take("sensitive")
            continue
        if p.has(right):
            continue
        if not listed(c.rec, "phone-right", right):
            c.rec.add("phone-right", right, side="phone", had=False)
        got = p.give(right)
        if got is None:
            c.say(NO_RIGHT)
        elif got is False:
            c.refused_rights.append(right)
            c.say(phone.TAPS[right])


def _clear_pair_files():
    for name in ("pair.json", "pair-phone.crt"):
        with contextlib.suppress(OSError):
            (common.LINK / name).unlink()


def _fresh_app(mark):
    """Whether a newly arrived app connection has been published since `mark` (a wall-clock nanosecond mark)."""
    s = state()
    if not (s and (s.get("phone") or {}).get("app")):
        return False
    try:
        return common.STATE_FILE.stat().st_mtime_ns >= mark
    except OSError:
        return False


def _refresh_bridge(c, p):
    """After replacing the pinned phone, pin its helper's certificate and make sure the helper is running."""
    pem = p.bridge_keys()
    c.rec.place_file(common.LINK / "bridge.crt", pem.encode(), mode=0o600)
    bridge(c)


def _host_id(rec):
    """This computer's opaque host id, made once and listed in the record before it is placed."""
    current = common.host_id()
    path = common.LINK / "host.id"
    if current:
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
        return current
    host_id = secrets.token_hex(8)
    data = host_id.encode()
    if path.exists():
        common.write_file(path, data.decode())
    else:
        rec.place_file(path, data, mode=0o600)
    return host_id


def _terminal_qr(uri):
    """The pairing URI as a terminal QR code, encoded in-process. The URI stays in memory, never argv or a file.
    Returns an empty string when the URI cannot be encoded, so setup still prints the link and waits."""
    try:
        return qr.ansi(qr.encode(uri, "M"))
    except Exception:
        return ""


def exchange_lan(c, p):
    """LAN pairing: show a one-time QR/link, wait for the phone to enroll over the running service, then pin its
    certificate as app.crt and wait for the app to connect. The token stays in the URI and its hash in pair.json."""
    host = link_host()
    host_id = _host_id(c.rec)
    _clear_pair_files()
    replace = False
    if (common.LINK / "app.crt").exists():
        if (c.ask(TAKE_OVER) or "").strip().lower() not in ("y", "yes"):
            raise Refused(APP_OTHER_COMPUTER, "other_computer")
        replace = True
    try:
        token = secrets.token_hex(16)
        exp = int(time.time()) + PAIR_TTL
        record = {"hash": hashlib.sha256(token.encode()).hexdigest(), "exp": exp, "replace": replace}
        mark = time.time_ns()
        common.write_file(common.LINK / "pair.json", json.dumps(record) + "\n")
        der = ssl.PEM_cert_to_DER_cert((common.LINK / "computer.crt").read_text().strip())
        fp = hashlib.sha256(der).hexdigest()
        port = settings.load()["port"]
        ep = f"{host}:{port}"
        uri = f"pocketside://pair?v=1&id={host_id}&fp={fp}&ep={ep}&token={token}&exp={exp}"
        common.log("pairing_issued")
        if c.frontend is not None:
            c.qr("pair", uri, expires=exp)
        else:
            c.line(LAN_PAIR_FRAME)
            c.line(uri)
            picture = _terminal_qr(uri)
            if picture:
                c.line(picture)
        app_file = common.LINK / "app.crt"
        if not wait_for(lambda: not (common.LINK / "pair.json").exists() and app_file.exists(), PAIR_WAIT):
            common.log("pairing_expired")
            raise Refused(LAN_PAIR_TIMEOUT, "pair_timeout")
        try:
            data = app_file.read_bytes()
            pem = data.decode("ascii").strip()
            pinned_der = ssl.PEM_cert_to_DER_cert(pem)
            ssl.create_default_context().load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(pinned_der))
        except (OSError, ValueError, ssl.SSLError):
            raise Refused(APP_NO_ANSWER, "app_answer") from None
        c.rec.place_file(app_file, data, mode=0o600)
    finally:
        _clear_pair_files()
    if replace:
        _refresh_bridge(c, p)
    if not wait_for(lambda: _fresh_app(mark), PAIR_CONNECT_WAIT):
        raise Refused(APP_NO_LINK_LAN, "app_no_link")


def exchange(c, p):
    """The app learns this computer's address and certificate and says its own. Its answer decides what comes next."""
    if link_mode() == "lan":
        return exchange_lan(c, p)
    der = ssl.PEM_cert_to_DER_cert((common.LINK / "computer.crt").read_text().strip())
    cert = base64.b64encode(der).decode()
    host = link_host()
    replace = False
    while True:
        extra = " --ez replace true" if replace else ""
        said = p.sh([f"am broadcast --include-stopped-packages -n {sh_quote(phone.PKG + '/.Setup')} --es host "
                     f"{sh_quote(host)} --ei port {settings.load()['port']} --es cert {sh_quote(cert)}{extra}"],
                    timeout=30)[1]
        found = re.search(r'data="([^"]*)"', said)
        answer = found.group(1) if found else ""
        if answer != "other_computer" or replace:
            break
        close_phone(c)
        if (c.ask(TAKE_OVER) or "").strip().lower() not in ("y", "yes"):
            raise Refused(APP_OTHER_COMPUTER, "other_computer")
        p = connect(c)
        replace = True
    if answer == "other_computer":
        raise Refused(APP_OTHER_COMPUTER, "other_computer")
    if answer == "key_gone":
        raise Refused(APP_KEY_GONE, "key_gone")
    if answer == "bad_argument":
        raise Refused(APP_BAD, "bad_argument")
    try:
        if not answer or answer.startswith("failed"):
            raise ValueError("no certificate")
        pem = ssl.DER_cert_to_PEM_cert(base64.b64decode(answer, validate=True))
        ssl.create_default_context().load_verify_locations(cadata=pem)
    except (ValueError, ssl.SSLError):
        raise Refused(APP_NO_ANSWER, "app_answer") from None
    old_pin = (common.LINK / "app.crt").read_bytes() if (common.LINK / "app.crt").exists() else None
    data = pem.encode()
    changed = old_pin != data
    mark = time.time_ns() if changed or replace else None
    c.rec.place_file(common.LINK / "app.crt", data, mode=0o600)
    if changed or replace:
        _refresh_bridge(c, p)
    check = (lambda: _fresh_app(mark)) if (changed or replace) else \
        (lambda: bool(state().get("phone", {}).get("app")))
    if not wait_for(check, 30):
        raise Refused(APP_NO_LINK_LAN if link_mode() == "lan" else APP_NO_LINK, "app_no_link")


def rights(c):
    """Give or take the sensitive-notifications right after the `codes` switch. Nothing to do without a paired phone,
    without the app, or on an Android older than 15."""
    if pairing.paired_serial() is None:
        return
    p = connect(c)
    if not p.installed_path():
        return
    if (p.facts().get("sdk") or 0) < 35:
        return
    codes_on = settings.load()["on"].get("codes") is True
    if codes_on:
        if p.has("sensitive"):
            return
        got = p.give("sensitive")
    else:
        if not p.has("sensitive"):
            return
        got = p.take("sensitive")
    if not got:
        sentence = phone.TAPS["sensitive"] if codes_on else phone.TAPS_TAKE["sensitive"]
        raise Refused(sentence, "right_refused")


# ---------- the calls and internet options' own things

HFP_UUID = "0000111f-0000-1000-8000-00805f9b34fb"
BT_ADDRESS = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
CALLS_NONE = "Bluetooth shows no paired phone with hands-free calls; nothing was changed."
CALLS_MANY = "Bluetooth shows more than one paired phone with hands-free calls; nothing was changed."
CALLS_SAVED = "Saved the phone's Bluetooth address for calls."
INTERNET_NONE = "Bluetooth shows no paired phone with hands-free calls, so internet was not prepared."
INTERNET_MANY = "More than one paired phone offers hands-free calls, so internet was not prepared."
INTERNET_SAVED = "Saved the phone's Bluetooth address for internet."
HOTSPOT_NAME = "Hotspot name on your phone:"
HOTSPOT_KEY = "Hotspot password on your phone:"
HOTSPOT_NONE = "No hotspot name and password were given; run setup internet in a terminal."
HOTSPOT_READY = "The hotspot name and password are ready. Run: sudo pocketside system internet"
HOTSPOT_BAD = "Couldn't write the hotspot details; run setup internet again."


def _busctl_string(text):
    """The string value in a busctl property answer, or ""."""
    m = re.search(r'"((?:\\.|[^"\\])*)"', text)
    if not m:
        return ""
    try:
        return json.loads('"' + m.group(1) + '"')
    except ValueError:
        return m.group(1)


def _bluez_match():
    """("one", ADDRESS), ("none", "") or ("many", ""): paired HFP phones matching this phone's model and name in
    state, as BlueZ sees them. Device names are never printed."""
    ok, tree = common.out("busctl", "--system", "--timeout=3", "--list", "tree", "org.bluez", t=10)
    if not ok or not tree:
        return "none", ""
    found = {}
    for line in tree.splitlines():
        path = line.strip()
        if "/dev_" not in path:
            continue
        okp, paired = common.out("busctl", "--system", "--timeout=3", "get-property", "org.bluez", path,
                                 "org.bluez.Device1", "Paired", t=10)
        if not okp or not re.search(r"\btrue\b", paired):
            continue
        oku, uuids = common.out("busctl", "--system", "--timeout=3", "get-property", "org.bluez", path,
                                "org.bluez.Device1", "UUIDs", t=10)
        if not oku or HFP_UUID not in uuids.lower():
            continue
        oka, answer = common.out("busctl", "--system", "--timeout=3", "get-property", "org.bluez", path,
                                 "org.bluez.Device1", "Address", t=10)
        address = _busctl_string(answer) if oka else ""
        if not BT_ADDRESS.fullmatch(address):
            continue
        names = set()
        for prop in ("Alias", "Name"):
            okn, answer = common.out("busctl", "--system", "--timeout=3", "get-property", "org.bluez", path,
                                     "org.bluez.Device1", prop, t=10)
            value = _busctl_string(answer).strip() if okn else ""
            if value:
                names.add(value)
        phone_data = common.phone_json() or {}
        model = phone_data.get("model") if isinstance(phone_data, dict) else None
        if not isinstance(model, str) or not model.strip() or model.strip() not in names:
            continue
        shown = (state().get("phone") or {}).get("name")
        if isinstance(shown, str) and shown.strip() and shown.strip() not in names:
            continue
        found[address.upper()] = True
    if not found:
        return "none", ""
    if len(found) > 1:
        return "many", ""
    return "one", next(iter(found))


def _private_json(path, data):
    """Write one JSON memory, 0600, without touching it when the same content is there already."""
    text = json.dumps(data, indent=1) + "\n"
    try:
        st = os.lstat(path)
        if stat.S_ISREG(st.st_mode) and path.read_text() == text:
            os.chmod(path, 0o600)
            return
    except OSError:
        pass
    common.private_dir(path.parent)
    common.write_file(path, text)


def _calls_address_from_file():
    try:
        raw = json.loads((common.STATE / "calls.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict) or set(raw) != {"address"}:
        return None
    address = raw.get("address")
    if isinstance(address, str) and BT_ADDRESS.fullmatch(address.strip()):
        return address.strip().upper()
    return None


def _hotspot_pair(value):
    if isinstance(value, (tuple, list)) and len(value) == 2:
        ssid, key = value
    elif isinstance(value, dict) and "ssid" in value and "key" in value:
        ssid, key = value["ssid"], value["key"]
    else:
        return None
    if not (isinstance(ssid, str) and isinstance(key, str)):
        return None
    if not ssid or not key or len(ssid.encode("utf-8")) > 32 or len(key.encode("utf-8")) > 200:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid + key):
        return None
    return ssid, key


def _conf_ok(path):
    """True when path is our own regular 0600 file with a hotspot pair."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
            return False
        raw = os.read(fd, 8193)
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(data, dict) and set(data) == {"ssid", "key"} and _hotspot_pair(data) is not None


def _write_conf(path, pair):
    """Write the hotspot name and password, 0600, regular, never through a symlink."""
    common.private_dir(path.parent)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise Refused(HOTSPOT_BAD, "internet_conf") from None
    with os.fdopen(fd, "w") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(json.dumps({"ssid": pair[0], "key": pair[1]}) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _hotspot_from_phone(c):
    """The hotspot name and password read over adb, only while the phone is known to be connected."""
    if pairing.paired_serial() is None or not (state().get("phone") or {}).get("connected"):
        return None
    fn = getattr(phone, "hotspot_credentials", None)
    if fn is None:
        return None
    try:
        p = connect(c)
        return _hotspot_pair(fn(p))
    except Refused:
        return None
    finally:
        close_phone(c)


def calls_step(c):
    """Prepare the user's memory for the calls option: one paired HFP phone matching this phone's model."""
    if not settings.load()["on"].get("calls"):
        return
    kind, address = _bluez_match()
    if kind == "one":
        _private_json(common.STATE / "calls.json", {"address": address})
        c.say(CALLS_SAVED)
    elif kind == "none":
        c.say(CALLS_NONE)
    else:
        c.say(CALLS_MANY)


def internet_step(c):
    """Prepare the user's memory and the hotspot details for the internet option."""
    if not settings.load()["on"].get("internet"):
        return
    address = _calls_address_from_file()
    if address is None:
        kind, address = _bluez_match()
        if kind != "one":
            raise Refused(INTERNET_NONE if kind == "none" else INTERNET_MANY, "internet_address")
    path = common.STATE / "internet.json"
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        raw = None
    if isinstance(raw, dict):
        data = dict(raw)
        data["bt"] = address
    else:
        data = {"month": time.strftime("%Y-%m"), "bytes": 0, "key": None, "bt": address}
    _private_json(path, data)
    c.say(INTERNET_SAVED)
    conf = common.RUN / "internet-install.conf"
    pair = _hotspot_from_phone(c)
    if pair is None:
        if _conf_ok(conf):
            c.say(HOTSPOT_READY)
            return
        if c.auto:
            c.say(HOTSPOT_NONE)
            return
        ssid = c.ask(HOTSPOT_NAME)
        key = c.ask(HOTSPOT_KEY)
        pair = _hotspot_pair((ssid or "", key or "")) if ssid and key else None
        if pair is None:
            c.say(HOTSPOT_NONE)
            return
    _write_conf(conf, pair)
    c.say(HOTSPOT_READY)


def desktop(c):
    """The window rules and keys. Under the repair, what the person must know is collected and printed as one line; the
    progress sentences are left out there."""
    folder = SRC / "desktop"
    told = []
    say = told.append if c.auto else c.say
    progress = (lambda text: None) if c.auto else c.say
    try:
        if not (folder / "__init__.py").is_file():
            say(DESKTOP_MISSING)
            return
        progress("Setting up the window rules and keys.")
        sys.path.insert(0, str(SRC))
        importlib.import_module("desktop").place(c.rec, say)
        progress("Done.")
    finally:
        if c.auto and told:
            c.line(" ".join(told))


def check_rows(c):
    """Each link of the chain as (name, ok, what to do when it is not)."""
    st = state()
    ph = st.get("phone") or {}
    absent = missing_programs()
    lan = link_mode() == "lan"
    rows = [
        ("Programs here", not absent, f"Install what is missing with: {install_command(absent)}."),
        ("Local network here", bool(common.lan_addresses() or []), LAN_NO_ADDRESS) if lan
        else ("Tailscale here", bool(tailscale_here()), TS_OFF_HERE),
        ("Keys", keys_ok(), "The keys are missing. Run setup again."),
        ("Phone paired", pairing.paired_serial() is not None, NO_PHONE),
        ("Pocketside running", bool(st), "Pocketside isn't running. Run: pocketside start"),
        ("Phone connected", bool(ph.get("connected")),
         "The phone isn't connected. Turn it on, and check that it and this computer are on the same local network."
         if lan else
         "The phone isn't connected. Turn it on, and check that it and this computer are on Tailscale with the same "
         "account."),
        ("Helper on the phone", bool(ph.get("bridge")), "The helper isn't running on the phone. Run: pocketside reconnect"),
        ("App on the phone", bool(ph.get("app")), "The alerts app isn't connected. Open Pocketside on the phone."),
        ("Rights on the phone", rights_ok(c), "A right is missing on your phone. Run setup again to see the taps."),
        ("Screen", not (st.get("screen") or {}).get("error"), "The phone's window had a fault. Run setup again."),
    ]
    return rows


def rights_ok(c):
    """Every right the app needs is on the phone, or was refused on the phone in this run and is named in the summary."""
    try:
        p = connect(c)
        need = ["listener", "battery", "notifications"] + (["sensitive"] if settings.load()["on"].get("codes") else [])
        if link_mode() == "lan":
            need.append(LAN_RIGHT)
        return all(p.has(right) or right in c.refused_rights for right in need)
    except Refused:
        return False


def check(c):
    """One line for each link. The first wrong one is what setup stops on, and its sentence says what to do. The alerts
    app and its rights read "left out" while the setting `alerts` is off."""
    c.say("Looking at each link, from the programs to the screen.")
    left = not settings.load()["alerts"]
    first = None
    for name, good, what in check_rows(c):
        if left and name in ("App on the phone", "Rights on the phone"):
            c.line(f"{name}: left out")
            continue
        c.line(f"{name}: {'ok' if good else 'wrong'}")
        if not good and first is None:
            first = what
    if first is not None:
        raise Refused(first, "check")


STEPS = (
    ("computer", "This computer", computer),
    ("pair", "Pairing", pair),
    ("tailscale", "Tailscale on your phone", tailscale),
    ("keys", "Keys", keys),
    ("bridge", "Helper on your phone", bridge),
    ("connected", "Connection", connected),
    ("choices", "What may it do", choices),
    ("app", "App on your phone", app),
    ("rights", "Rights on your phone", rights),
    ("calls", "Calls", calls_step),
    ("internet", "Internet", internet_step),
    ("desktop", "Window and keys", desktop),
    ("check", "Check", check),
)
AUTO_STEPS = ("bridge", "connected")
# the steps `--auto STEP` may name: the service runs desktop when keys or dock change and rights when codes changes
AUTO_ONLY_STEPS = ("desktop", "rights")
PART_AGAIN = "Set up Pocketside again."
STEP_BROKE = "Something on this computer stopped this step. Run setup again."
TERM_WAIT = 5                           # s a terminal setup waits for a setup, update or uninstall that holds the lock


@contextlib.contextmanager
def _lock(auto):
    """The one lock of setup, update and uninstall. The service's own repair takes it at once or leaves; a terminal
    waits a few seconds for it, then gives up with one sentence."""
    end = time.monotonic() + (0 if auto else TERM_WAIT)
    with contextlib.ExitStack() as stack:
        while True:
            try:
                stack.enter_context(placed.setup_lock())
                break
            except placed.Busy:
                if time.monotonic() >= end:
                    raise
                time.sleep(0.2)
        yield


def run(step=None, build=False, auto=False, say=print, frontend=None):
    """Run all steps, or one. `auto` is the service's repair: the helper and the connection only, or one of the steps
    AUTO_ONLY_STEPS. Returns "" when all went well, "interrupted" when Ctrl+C stopped it, else the code of the step that
    stopped (one sentence is said before it)."""
    names = [name for name, _, _ in STEPS]
    if step is not None and step not in names:
        say(STEPS_TEXT.format(", ".join(names)))
        return "usage"
    if auto and step is not None and step not in AUTO_STEPS + AUTO_ONLY_STEPS:
        say(f"Pocketside's own repair only runs: {', '.join(AUTO_STEPS + AUTO_ONLY_STEPS)}.")
        return "usage"
    if auto:
        wanted = [s for s in STEPS if (s[0] in AUTO_STEPS if step is None else s[0] == step)]
    else:
        wanted = [s for s in STEPS if step in (None, s[0])]
    def stop(signum, frame):
        for s in handled:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(s, signal.SIG_IGN)
        raise _Stopped()

    handled = (signal.SIGTERM, signal.SIGHUP)
    old = {}
    for s in handled:
        with contextlib.suppress(OSError, ValueError):
            old[s] = signal.getsignal(s)
            signal.signal(s, stop)
    c = Ctx(auto, say, build, frontend)
    c.only = step
    try:
        with _lock(auto):
            c.rec = placed.Record()
            if not auto and c.rec.plugin() != placed.display(PLUGIN):
                c.rec.set_plugin(PLUGIN)
            if not auto and frontend is None and sys.stdin.isatty() and not c.rec.items() and not c.rec.done():
                say(OPENING)
                print(OPEN_ASK, flush=True)
                sys.stdin.readline()
            for name, label, fn in wanted:
                c.label = label
                try:
                    fn(c)
                except Refused as e:
                    if frontend is None:
                        c.say(e.text)
                    else:
                        frontend.refused(e.code or "failed", e.text)
                    return e.code or "failed"
                except (OSError, ValueError):     # whatever the disk or a damaged certificate did: one sentence
                    if frontend is None:
                        c.say(STEP_BROKE)
                    else:
                        frontend.refused("failed", STEP_BROKE)
                    return "failed"
                finally:
                    close_phone(c)
            if step is None and not auto:
                if not c.rec.done():
                    c.rec.set_done(True)
                say(finish_text(c))
    except placed.Busy as e:
        if frontend is not None:
            frontend.refused("busy", e.text)
        elif not auto:                  # the service's own repair leaves quietly and is tried again later
            say(e.text)
        return "busy"
    except Refused as e:
        if frontend is not None:
            frontend.refused(e.code or "failed", e.text)
        else:
            say(e.text)
        return e.code or "failed"
    except (OSError, ValueError):
        if frontend is not None:
            frontend.refused("failed", STEP_BROKE)
        else:
            say(STEP_BROKE)
        return "failed"
    except (KeyboardInterrupt, _Stopped):
        if frontend is not None:
            frontend.interrupted()
        else:
            say(INTERRUPTED)
        return "interrupted"
    finally:
        for s in handled:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(s, signal.SIG_IGN)
        close_phone(c)
        for s, handler in old.items():
            with contextlib.suppress(OSError, ValueError):
                signal.signal(s, handler)
    return ""


def finish_text(c):
    lines = []
    if c.refused_rights:
        lines.append("Refused on your phone: " + ", ".join(c.refused_rights) + ". The taps are named above.")
    lines.append(READY)
    return "\n".join(lines)
