# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the update and uninstall tests share: a box whose systemctl, omarchy, xdg-user-dir and tailscale are the
stand-ins (the real ones are never reached), the heavy lock, an installed copy made through placed.py, and the phone
stand's files. Not a test itself (its name starts with _)."""
import base64
import fcntl
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

PKG = S.PKG
# this computer's adb public line in adb's form: base64 then user@host; made up, not a key
TEST_PUB = base64.b64encode(b"w8 test adb key, not a real key").decode() + " pocketside@test"
PHONE_DIR = S.PHONE_DIR
UNIT = "pocketside.service"
STAND_BIN = {"systemctl": "_stand_systemctl.py", "omarchy": "_stand_omarchy.py",
             "xdg-user-dir": "_stand_xdg.py", "tailscale": "_fake/tailscale", "hyprctl": "_stand_hyprctl.py"}
_heavy = None


def heavy():
    """Takes the heavy lock, so one heavy test runs at a time on this machine (kept until the process ends)."""
    global _heavy
    if _heavy is None:
        _heavy = open("/tmp/pk-heavy.lock", "a")
        fcntl.flock(_heavy, fcntl.LOCK_EX)


def world():
    """A box for one test, with the stand-ins first on PATH. Ends the test at once if one of them is not the one run."""
    box = S.Box()
    for name, target in STAND_BIN.items():
        os.symlink(HERE / target, box.bin / name)
        if shutil.which(name) != str(box.bin / name):
            sys.exit(f"stand-in {name} is not the one that runs: stopping before any real program is reached")
    os.environ.update({"FAKE_DIR": str(box.stand), "FAKE_TS_IP": "127.0.0.1"})
    (box.stand / "files").mkdir(exist_ok=True)
    return box


def home():
    return Path(os.environ["HOME"])


def config():
    return home() / ".config/pocketside"


def data():
    return home() / ".local/share/pocketside"


def state():
    return home() / ".local/state/pocketside"


def plugin_dir():
    return home() / ".config/omarchy/plugins/harbor-initiative.pocketside"


def unit_path():
    return home() / ".config/systemd/user/pocketside.service"


def command_path():
    return home() / ".local/bin/pocketside"


def copy_files(src):
    """Every file of a copy that runs: service/ and setup/, as {relative name: bytes}. The command is placed apart."""
    out = {}
    for top in ("service", "setup"):
        for p in sorted((Path(src) / top).rglob("*")):
            rel = p.relative_to(src).as_posix()
            if not p.is_file() or "__pycache__" in p.parts or p.suffix == ".pyc" or rel == "service/pocketside":
                continue
            out[rel] = p.read_bytes()
    return out


def make_copy(dst, version=None, proto=None, desktop=False):
    """A copy of this repository's service/ and setup/ at `dst`; `version` and `proto` replace the VERSION and PROTO of
    service/version.py when given. `desktop` adds the desktop package, which the uninstall reaches for Hyprland."""
    dst = Path(dst)
    tops = ("service", "setup", "desktop") if desktop else ("service", "setup")
    for top in tops:
        shutil.copytree(REPO / top, dst / top, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if version is not None or proto is not None:
        vf = dst / "service" / "version.py"
        text = vf.read_text()
        if version is not None:
            text = text.replace('VERSION = "' + _current_version() + '"', f'VERSION = "{version}"')
        if proto is not None:
            text = text.replace("PROTO = 1", f"PROTO = {proto}")
        vf.write_text(text)
    return dst


def _current_version():
    for line in (REPO / "service" / "version.py").read_text().splitlines():
        if line.startswith("VERSION = "):
            return line.split('"')[1]
    raise SystemExit("no VERSION in the repository's service/version.py")


def install_copy(src, version):
    """Places the copy at `src` as the installed one, through placed.py: its folder, `current`, the unit, the command,
    the plugin folder, and the record marked done. Starts the service through the systemctl stand-in."""
    import common
    import placed
    vf = Path(src) / "service" / "version.py"
    if vf.is_file():
        vt = vf.read_text()
        if f'VERSION = "{version}"' not in vt:
            import re as _re
            vf.write_text(_re.sub(r'VERSION = "[^"]*"', f'VERSION = "{version}"', vt))
    for root in (".config", ".local/share", ".local/state", ".cache", ".local/bin"):
        (home() / root).mkdir(parents=True, exist_ok=True)     # a real home has these before Pocketside comes
    rec = placed.Record()
    folder = common.DATA / "versions" / version
    rec.place_tree(folder, copy_files(src))
    rec.place_file(folder / "service" / "pocketside", (src / "service" / "pocketside").read_bytes(),
                   mode=0o755, kind="file")
    rec.place_link(common.DATA / "current", str(folder))
    unit = (src / "service" / "pocketside.service.in").read_text().replace("@DATA@", str(common.DATA))
    rec.place_file(unit_path(), unit.encode(), mode=0o644, kind="unit")
    wants = home() / ".config/systemd/user/graphical-session.target.wants" / "pocketside.service"
    rec.place_link(wants, str(unit_path()))                  # the link that enabling makes, as setup lists it (and its folders)
    rec.place_link(command_path(), str(common.DATA / "current" / "service" / "pocketside"))
    rec.place_file(common.CONFIG / "settings.json", (json.dumps({"v": 1, "port": port()}) + "\n").encode(), mode=0o600)
    k = keys()
    for name, mode in (("computer.key", 0o600), ("computer.crt", 0o600), ("bridge.crt", 0o600)):
        rec.place_file(common.CONFIG / "link" / name, (k / name).read_bytes(), mode=mode)
    plugin_dir().mkdir(parents=True, exist_ok=True)
    rec.set_plugin(plugin_dir())
    # the key that signs the app, placed the way setup places it: each file listed before it is written
    import sign
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        sign.make_key(Path(tmp))
        rec.place_file(common.CONFIG / "sign" / sign.KEY_NAME, (Path(tmp) / sign.KEY_NAME).read_bytes(), mode=0o600)
        rec.place_file(common.CONFIG / "sign" / sign.CERT_NAME, (Path(tmp) / sign.CERT_NAME).read_bytes(), mode=0o600)
    # what setup records on the phone, so that uninstall has something to take back there
    rec.add("phone-folder", PHONE_DIR, side="phone", had=False)
    rec.add("phone-app", PKG, side="phone", had=False)
    rec.add("phone-right", "listener", side="phone", had=False)
    rec.add("phone-right", "battery", side="phone", had=False)
    rec.add("phone-pairing", "this computer", side="phone", had=False)
    rec.set_done(True)
    return rec


def root():
    """The sealed box's root folder: the home folder's parent, where keys and the port live."""
    return home().parent


def port():
    """This box's link port: one number for the test, written to settings.json and dialled by the stand helper."""
    p = root() / "port"
    if not p.exists():
        p.write_text(str(free_port()) + "\n")
    return int(p.read_text())


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def keys():
    """The link's keys, made once per box with openssl: the computer's own, and the phone helper's. The helper's key
    and certificate stay on the phone; the computer keeps its own and the helper's certificate, as setup places them."""
    folder = root() / "keys"
    folder.mkdir(exist_ok=True)
    for name in ("computer", "bridge"):
        if not (folder / (name + ".crt")).exists():
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                            "-days", "1", "-subj", f"/CN={name}", "-keyout", str(folder / (name + ".key")),
                            "-out", str(folder / (name + ".crt"))], check=True, capture_output=True)
    return folder


def shim(box, name, body):
    """A program of the phone's shell (the phone's own commands are on PATH there): `body` runs in its place, with the
    stand's folder in STAND. Only this test's phone shell sees it."""
    path = box.phonebin / name
    path.write_text("#!/bin/sh\nSTAND=" + str(box.stand) + "\n" + body)
    path.chmod(0o755)
    return path


def start_helper(box, version, proto=1):
    """The phone's helper, running and dialling this box's service: the stand helper started the way the phone starts
    it, with its pid and start time in the phone's folder. Returns its pid."""
    import _stand_helper as H
    return H.start(box.stand / "files", port(), version, proto)


def stop_helper(box):
    """End the helper that start_helper started, by the pid in the phone's folder, if it still has the start time."""
    pid_file = box.stand / "files" / "pid"
    try:
        pid = int(pid_file.read_text())
        started = (box.stand / "files" / "started").read_text().strip()
        fields = Path(f"/proc/{pid}/stat").read_text().split()
        if fields[21] == started and Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0] == b"pocketside-bridge":
            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError, IndexError):
        pass


def systemctl(box, *args):
    return subprocess.run([str(box.bin / "systemctl"), "--user", *args], capture_output=True, text=True,
                          timeout=60).returncode


def service_state():
    """The service's state file as it stands, or {} when there is none."""
    try:
        return json.loads((Path(os.environ["XDG_RUNTIME_DIR"]) / "pocketside" / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def code_of(version):
    """The app's version code for a version, as setup computes it: major * 10000 + minor * 100 + patch."""
    major, minor, patch = (int(x) for x in version.split(".")[:3])
    return major * 10000 + minor * 100 + patch


def signed_app(box, version="0.1.0"):
    """The app as setup makes it: an apk signed with this computer's own key (CONFIG/sign), so the phone's app can be
    checked against it. Its version code is in a member named w8/version-code-N (the stand-in reads it)."""
    import zipfile
    import sign
    key = config() / "sign"
    unsigned = box.root / f"app-unsigned-{version}.apk"
    with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("AndroidManifest.xml", b"<manifest package='" + PKG.encode() + b"'/>")
        z.writestr(f"w8/version-code-{code_of(version)}", b"")
    signed = box.root / f"app-signed-{version}.apk"
    sign.cmd_sign(key, unsigned, signed)
    return signed


def fake_phone(box, bridge_bytes=b"old helper\n", phone_json=True, pub_line=None, link=True, **fields):
    """The phone stand: this computer's phone.json (when `phone_json`), the helper's file in the phone's folder, and the
    phone's state as `fields` name it. The app is installed unless a field says otherwise. A `pub_line` is this
    computer's adb key, listed as paired on the phone, as adb's pairing would list it."""
    import _stand_adb as A
    config().mkdir(parents=True, exist_ok=True)
    if phone_json:
        (config() / "phone.json").write_text(json.dumps({"serial": S.SERIAL}))
    (box.stand / "files").mkdir(parents=True, exist_ok=True)
    (box.stand / "files" / "bridge.dex").write_bytes(bridge_bytes)
    if link:                                    # the helper's own key and certificate, and the computer's certificate
        k = keys()
        for name in ("bridge.key", "bridge.crt", "computer.crt"):
            shutil.copy(k / name, box.stand / "files" / name)
    fields.setdefault("installed", PKG)
    if fields.get("installed") == PKG:
        app_apk = signed_app(box)
        (box.stand / "apps" / PKG).mkdir(parents=True, exist_ok=True)
        shutil.copy(app_apk, box.stand / "apps" / PKG / "base.apk")
    if pub_line is not None:
        fields.setdefault("paired", [{"key": pub_line, "md5": A.md5_form(pub_line)}])
    return box.stand_phone(**fields)


OLD_HELPER = b"old helper\n"
NEW_HELPER = b"new helper\n"


def wait_for(pred, limit=20):
    """Polls `pred` until it is true or `limit` seconds pass. Returns its last value."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.2)
    return pred()


def running(version):
    """True when the service runs `version` with its phone's helper connected."""
    st = service_state()
    return st.get("version") == version and bool((st.get("phone") or {}).get("connected"))


def old_world(box, version="0.1.0"):
    """The installed `version` running on this computer, with its phone's helper and app of that version, the helper
    dialling the service. Returns the copy's folder."""
    old = make_copy(box.root / ("copy-" + version), version=version)
    install_copy(old, version)
    (config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (config() / "adb/.android/adbkey.pub").write_text(TEST_PUB + "\n")
    systemctl(box, "start", UNIT)
    fake_phone(box, bridge_bytes=OLD_HELPER, pub_line=TEST_PUB)
    start_helper(box, version)
    if not wait_for(lambda: running(version)):
        raise SystemExit(f"the {version} service and its helper did not come up")
    return old


def new_part(box, version="0.1.1", proto=1, helper=NEW_HELPER):
    """The new copy (made beside the old one) and the phone part that goes with it: the helper and the signed app."""
    new = make_copy(box.root / ("copy-" + version), version=version, proto=proto)
    target = box.root / ("phone-part-" + version)
    target.mkdir(exist_ok=True)
    (target / "bridge.dex").write_bytes(helper)
    (target / "app.apk").write_bytes(signed_app(box, version).read_bytes())
    return new, target


def run_cmd(command, copy, target, patch=None):
    """Runs `command` (update or uninstall) of `copy` through the runner, as a child process. Returns (code, stdout,
    stderr); the step lines are in stdout."""
    args = [sys.executable, "-I", str(HERE / "_w8_run.py"), command, str(copy), str(target or "-"),
            json.dumps(patch or {})]
    run = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=240)
    return run.returncode, run.stdout, run.stderr


def sentences(stdout):
    """The lines a person sees: step lines taken out."""
    return [x for x in stdout.splitlines() if x.strip() and not x.startswith("STEP ")]


def phone_files_now(box):
    """The phone's folder as {name: bytes}, for the files that the stand keeps there."""
    folder = box.stand / "files"
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}



def finish(box):
    """Ends what this test started: the service (through the systemctl stand-in), the phone's helper if it is ours, and
    the box. Nothing else is stopped."""
    systemctl(box, "stop", UNIT)
    stop_helper(box)
    box.cleanup()
